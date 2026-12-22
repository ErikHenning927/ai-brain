"""BYODB (Bring Your Own Database), Auto-Introspection, AI Semantic Mapper & SQL Guardrail."""

import asyncio
import json
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from urllib.parse import unquote, urlparse
from uuid import UUID

import psycopg
import pymysql
import sqlglot
from sqlglot import exp
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_tenant_secrets
from app.memory.service import get_openai_client
from app.models.entities import SemanticTableMapping, TenantDataSource

HENNING_INTERNAL_TABLES = {
    "tenants",
    "skills",
    "agents",
    "mcp_connections",
    "memory_nodes",
    "memory_edges",
    "conversations",
    "messages",
    "pending_approvals",
    "tenant_data_sources",
    "semantic_table_mappings",
}

CANONICAL_ENTITIES = {
    "orders",
    "order_items",
    "products",
    "inventory",
    "customers",
    "shipping",
    "payments",
    "marketing",
    "other",
}


class SQLGuardrailError(ValueError):
    """Raised when a query violates read-only, whitelist, or syntax constraints."""


def parse_connection_secrets(
    raw_secrets: dict[str, Any],
    dialect: str,
    schema_name: str = "public",
) -> tuple[dict[str, Any], str]:
    """Normalizes URI or discrete host/port/db/user/password fields and builds a password-free display label."""
    uri = (raw_secrets.get("connection_uri") or "").strip()
    if uri:
        # Normalize SQLAlchemy style scheme prefixes
        clean_uri = re.sub(r"^(postgresql|postgres)\+\w+://", r"\1://", uri)
        clean_uri = re.sub(r"^mysql\+\w+://", "mysql://", clean_uri)
        parsed = urlparse(clean_uri)
        host = parsed.hostname or "localhost"
        default_port = 5432 if dialect == "postgresql" else 3306
        port = parsed.port or default_port
        database = (parsed.path or "").lstrip("/")
        username = unquote(parsed.username or "")
        password = unquote(parsed.password or "")
        sslmode = raw_secrets.get("sslmode") or ""
        normalized = {
            "host": host,
            "port": int(port),
            "database": database,
            "username": username,
            "password": password,
            "sslmode": sslmode,
        }
    else:
        default_port = 5432 if dialect == "postgresql" else 3306
        host = (raw_secrets.get("host") or "localhost").strip()
        port = int(raw_secrets.get("port") or default_port)
        database = (raw_secrets.get("database") or "").strip()
        username = (raw_secrets.get("username") or "").strip()
        password = raw_secrets.get("password") or ""
        sslmode = (raw_secrets.get("sslmode") or "").strip()
        normalized = {
            "host": host,
            "port": port,
            "database": database,
            "username": username,
            "password": password,
            "sslmode": sslmode,
        }

    if not normalized["database"] or not normalized["username"]:
        raise ValueError("Informe o nome do banco (database) e usuário (username) ou uma connection_uri válida.")

    suffix = f" ({schema_name})" if dialect == "postgresql" and schema_name else ""
    host_display = f"{normalized['host']}:{normalized['port']}/{normalized['database']}{suffix}"
    return normalized, host_display


def _open_readonly_conn(dialect: str, secrets: dict[str, Any]):
    """Opens a strictly read-only connection with short connect/query timeouts."""
    if dialect == "postgresql":
        conn_kwargs: dict[str, Any] = {
            "host": secrets["host"],
            "port": int(secrets.get("port", 5432)),
            "dbname": secrets["database"],
            "user": secrets["username"],
            "password": secrets.get("password", ""),
            "connect_timeout": 8,
            "autocommit": True,
        }
        if secrets.get("sslmode"):
            conn_kwargs["sslmode"] = secrets["sslmode"]
        conn = psycopg.connect(**conn_kwargs)
        with conn.cursor() as cur:
            cur.execute("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY")
            cur.execute("SET statement_timeout = '10000'")
        return conn

    if dialect == "mysql":
        conn = pymysql.connect(
            host=secrets["host"],
            port=int(secrets.get("port", 3306)),
            database=secrets["database"],
            user=secrets["username"],
            password=secrets.get("password", ""),
            connect_timeout=8,
            read_timeout=10,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
        )
        with conn.cursor() as cur:
            cur.execute("SET SESSION TRANSACTION READ ONLY")
        return conn

    raise ValueError(f"Dialeto não suportado: {dialect}")


def _introspect_sync(
    dialect: str,
    secrets: dict[str, Any],
    schema_name: str,
) -> list[dict[str, Any]]:
    """Reads INFORMATION_SCHEMA tables and columns without reading row data."""
    conn = _open_readonly_conn(dialect, secrets)
    try:
        target_schema = schema_name if dialect == "postgresql" else secrets["database"]
        tables_dict: dict[str, dict[str, Any]] = {}

        if dialect == "postgresql":
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name, table_type
                    FROM information_schema.tables
                    WHERE table_schema = %s AND table_type IN ('BASE TABLE', 'VIEW')
                    ORDER BY table_name
                    """,
                    (target_schema,),
                )
                for tbl_name, _tbl_type in cur.fetchall():
                    if target_schema == "public" and tbl_name.lower() in HENNING_INTERNAL_TABLES:
                        continue
                    tables_dict[tbl_name] = {
                        "schema_name": target_schema,
                        "table_name": tbl_name,
                        "columns": [],
                    }

                cur.execute(
                    """
                    SELECT table_name, column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    ORDER BY table_name, ordinal_position
                    """,
                    (target_schema,),
                )
                for tbl_name, col_name, data_type, is_nullable in cur.fetchall():
                    if tbl_name in tables_dict:
                        tables_dict[tbl_name]["columns"].append(
                            {
                                "name": col_name,
                                "data_type": data_type,
                                "nullable": is_nullable == "YES",
                            }
                        )
        else:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name, table_type
                    FROM information_schema.tables
                    WHERE table_schema = %s AND table_type IN ('BASE TABLE', 'VIEW')
                    ORDER BY table_name
                    """,
                    (target_schema,),
                )
                for row in cur.fetchall():
                    tbl_name = row.get("table_name") or row.get("TABLE_NAME")
                    if tbl_name:
                        tables_dict[tbl_name] = {
                            "schema_name": target_schema,
                            "table_name": tbl_name,
                            "columns": [],
                        }

                cur.execute(
                    """
                    SELECT table_name, column_name, data_type, is_nullable
                    FROM information_schema.columns
                    WHERE table_schema = %s
                    ORDER BY table_name, ordinal_position
                    """,
                    (target_schema,),
                )
                for row in cur.fetchall():
                    tbl_name = row.get("table_name") or row.get("TABLE_NAME")
                    col_name = row.get("column_name") or row.get("COLUMN_NAME")
                    data_type = row.get("data_type") or row.get("DATA_TYPE")
                    is_null = row.get("is_nullable") or row.get("IS_NULLABLE")
                    if tbl_name in tables_dict and col_name:
                        tables_dict[tbl_name]["columns"].append(
                            {
                                "name": col_name,
                                "data_type": data_type,
                                "nullable": is_null == "YES",
                            }
                        )

        return list(tables_dict.values())
    finally:
        conn.close()


def _guess_pii(col_name: str) -> bool:
    c = col_name.lower()
    return any(
        tok in c
        for tok in ("cpf", "cnpj", "rg", "password", "senha", "secret", "token", "telefone", "celular", "phone", "email")
    )


async def test_and_introspect(
    db: AsyncSession,
    tenant_id: str,
    ds: TenantDataSource,
) -> list[SemanticTableMapping]:
    """Tests connection and syncs INFORMATION_SCHEMA into SemanticTableMapping preserving manual curation."""
    secrets = decrypt_tenant_secrets(tenant_id, ds.encrypted_credentials)
    try:
        discovered = await asyncio.to_thread(_introspect_sync, ds.dialect, secrets, ds.schema_name)
    except Exception as exc:
        ds.status = "error"
        ds.last_error = str(exc)[:600]
        await db.flush()
        raise

    existing_rows = (
        await db.execute(
            select(SemanticTableMapping).where(SemanticTableMapping.data_source_id == ds.id)
        )
    ).scalars().all()
    existing_by_name = {m.table_name: m for m in existing_rows}
    seen_names: set[str] = set()

    for tbl in discovered:
        tname = tbl["table_name"]
        seen_names.add(tname)
        prev = existing_by_name.get(tname)

        prev_cols_map = {c.get("name"): c for c in (prev.columns_meta or [])} if prev else {}
        merged_cols = []
        for c in tbl["columns"]:
            cname = c["name"]
            old_c = prev_cols_map.get(cname, {})
            merged_cols.append(
                {
                    "name": cname,
                    "data_type": c["data_type"],
                    "nullable": c["nullable"],
                    "semantic_role": old_c.get("semantic_role", ""),
                    "pii_masked": old_c.get("pii_masked", _guess_pii(cname)),
                    "description": old_c.get("description", ""),
                }
            )

        if prev:
            prev.schema_name = tbl["schema_name"]
            prev.columns_meta = merged_cols
        else:
            mapping = SemanticTableMapping(
                tenant_id=tenant_id,
                data_source_id=ds.id,
                schema_name=tbl["schema_name"],
                table_name=tname,
                is_allowed=False,
                canonical_entity="other",
                display_name=tname,
                description="",
                columns_meta=merged_cols,
            )
            db.add(mapping)

    # Remove dropped tables that no longer exist in source
    for tname, old_map in existing_by_name.items():
        if tname not in seen_names:
            await db.delete(old_map)

    ds.status = "connected"
    ds.last_error = ""
    ds.last_introspected_at = datetime.now().astimezone()
    await db.flush()

    return (
        await db.execute(
            select(SemanticTableMapping)
            .where(SemanticTableMapping.data_source_id == ds.id)
            .order_by(SemanticTableMapping.table_name)
        )
    ).scalars().all()


async def auto_map_with_ai(
    db: AsyncSession,
    tenant_id: str,
    ds: TenantDataSource,
) -> list[SemanticTableMapping]:
    """Uses OpenAI on schema-only metadata to classify canonical e-commerce entities, PII masks, and rules."""
    mappings = (
        await db.execute(
            select(SemanticTableMapping)
            .where(SemanticTableMapping.data_source_id == ds.id)
            .order_by(SemanticTableMapping.table_name)
        )
    ).scalars().all()

    if not mappings:
        mappings = await test_and_introspect(db, tenant_id, ds)

    schema_summary = [
        {
            "table_name": m.table_name,
            "columns": [{"name": c["name"], "data_type": c["data_type"]} for c in (m.columns_meta or [])],
        }
        for m in mappings
    ]

    prompt = f"""Analise APENAS os metadados deste banco SQL de um seller de e-commerce ({ds.dialect}, schema `{ds.schema_name}`) e devolva um JSON estrito seguindo exatamente este formato:
{{
  "suggested_business_rules": "Regras sugeridas em português (ex: considerar apenas pedidos não cancelados)",
  "tables": [
    {{
      "table_name": "nome_exato",
      "is_allowed": true,
      "canonical_entity": "orders | order_items | products | inventory | customers | shipping | payments | marketing | other",
      "display_name": "Nome amigável em português",
      "description": "Descrição clara do que a tabela armazena e chaves principais",
      "columns": [
        {{
          "name": "nome_coluna",
          "semantic_role": "id | order_date | status | total_amount | net_amount | sku | quantity | stock_qty | cost | shipping_fee | customer_id | pii | other",
          "pii_masked": false,
          "description": "Significado curto"
        }}
      ]
    }}
  ]
}}

Regras de segurança:
- Marque `is_allowed: false` para tabelas de autenticação, senhas, sessões, tokens, auditoria interna ou logs sem valor analítico.
- Marque `is_allowed: true` para tabelas comerciais de e-commerce (pedidos, itens, produtos/SKUs, estoque, clientes, frete, pagamentos).
- Marque `pii_masked: true` em colunas como cpf, cnpj, rg, senha, password, token, telefone, celular, email.

Schema bruto:
{json.dumps(schema_summary, ensure_ascii=False)}"""

    client = get_openai_client()
    resp = await client.responses.create(
        model="gpt-5.4-mini",
        instructions="Você é um arquiteto de dados de e-commerce. Responda exclusivamente com JSON válido, sem markdown.",
        input=prompt,
    )
    raw_text = (getattr(resp, "output_text", "") or "").strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.DOTALL).strip()

    parsed = json.loads(raw_text)
    ai_tables = {t["table_name"]: t for t in parsed.get("tables", []) if "table_name" in t}

    for m in mappings:
        ai_tbl = ai_tables.get(m.table_name)
        if not ai_tbl:
            continue
        m.is_allowed = bool(ai_tbl.get("is_allowed", m.is_allowed))
        ent = ai_tbl.get("canonical_entity", "other")
        m.canonical_entity = ent if ent in CANONICAL_ENTITIES else "other"
        m.display_name = (ai_tbl.get("display_name") or m.table_name)[:140]
        m.description = ai_tbl.get("description") or ""

        ai_cols = {c["name"]: c for c in ai_tbl.get("columns", []) if "name" in c}
        updated_cols = []
        for col in m.columns_meta or []:
            ai_c = ai_cols.get(col["name"], {})
            updated_cols.append(
                {
                    **col,
                    "semantic_role": ai_c.get("semantic_role", col.get("semantic_role", "")),
                    "pii_masked": bool(ai_c.get("pii_masked", col.get("pii_masked", False))),
                    "description": ai_c.get("description", col.get("description", "")),
                }
            )
        m.columns_meta = updated_cols

    if not (ds.business_rules or "").strip() and parsed.get("suggested_business_rules"):
        ds.business_rules = parsed["suggested_business_rules"]

    await db.flush()
    return mappings


def validate_and_guard_sql(
    sql: str,
    dialect: str,
    allowed_tables: set[str],
    expected_schema: str | None = None,
    max_rows: int = 500,
) -> str:
    """Strict AST guardrail: single SELECT/WITH/UNION only, strict table whitelist, auto LIMIT."""
    if not sql or not sql.strip():
        raise SQLGuardrailError("A consulta SQL não pode estar vazia.")

    sg_dialect = "postgres" if dialect == "postgresql" else "mysql"
    try:
        statements = sqlglot.parse(sql, read=sg_dialect)
    except Exception as exc:
        raise SQLGuardrailError(f"SQL inválido: {exc}") from exc

    statements = [s for s in statements if s is not None]
    if len(statements) != 1:
        raise SQLGuardrailError("Apenas uma única instrução SELECT é permitida por execução.")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SQLGuardrailError(
            f"Operação bloqueada pelo Guardrail ({type(tree).__name__}). Apenas consultas SELECT são permitidas."
        )

    forbidden_nodes = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Alter,
        exp.Create,
        exp.Command,
    )
    for node in tree.walk():
        if isinstance(node, forbidden_nodes):
            raise SQLGuardrailError(f"Expressão proibida detectada: {type(node).__name__}")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE) if cte.alias_or_name}
    allowed_lower = {t.lower() for t in allowed_tables}

    for tbl in tree.find_all(exp.Table):
        tname = (tbl.name or "").lower()
        tschema = (tbl.db or "").lower()
        if tname in cte_names:
            continue
        if not tname or tname not in allowed_lower:
            raise SQLGuardrailError(
                f"Tabela '{tbl.name}' não está na whitelist liberada pelo seller."
            )
        if tschema and expected_schema and tschema != expected_schema.lower():
            raise SQLGuardrailError(
                f"Schema '{tbl.db}' não autorizado. Utilize apenas '{expected_schema}'."
            )

    if isinstance(tree, exp.Select) and tree.args.get("limit") is None:
        tree = tree.limit(max_rows)
    elif isinstance(tree, exp.Union) and tree.args.get("limit") is None:
        tree = tree.limit(max_rows)

    return tree.sql(dialect=sg_dialect)


def _json_safe_val(val: Any) -> Any:
    if val is None or isinstance(val, (str, int, float, bool)):
        return val
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, UUID):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return val.decode("utf-8", errors="replace")
    return str(val)


def _execute_query_sync(
    dialect: str,
    secrets: dict[str, Any],
    schema_name: str,
    guarded_sql: str,
) -> tuple[list[str], list[dict[str, Any]]]:
    conn = _open_readonly_conn(dialect, secrets)
    try:
        with conn.cursor() as cur:
            if dialect == "postgresql" and schema_name:
                # Restrict search_path strictly to the seller's target schema
                safe_schema = re.sub(r"[^a-zA-Z0-9_]", "", schema_name)
                if safe_schema:
                    cur.execute(f'SET search_path TO "{safe_schema}"')
            cur.execute(guarded_sql)
            raw_rows = cur.fetchall()

            if dialect == "postgresql":
                col_names = [desc.name for desc in (cur.description or [])]
                rows = [
                    {col_names[i]: _json_safe_val(val) for i, val in enumerate(row)}
                    for row in raw_rows
                ]
            else:
                col_names = list(raw_rows[0].keys()) if raw_rows else [d[0] for d in (cur.description or [])]
                rows = [
                    {k: _json_safe_val(v) for k, v in r.items()}
                    for r in raw_rows
                ]
            return col_names, rows
    finally:
        conn.close()


async def execute_guarded_query(
    db: AsyncSession,
    tenant_id: str,
    data_source_id: str,
    sql: str,
) -> dict[str, Any]:
    """Validates SQL against tenant's semantic whitelist, runs read-only, and masks PII columns."""
    ds = (
        await db.execute(select(TenantDataSource).where(TenantDataSource.id == data_source_id))
    ).scalar_one_or_none()
    if not ds:
        raise ValueError(f"Fonte de dados '{data_source_id}' não encontrada para este workspace.")

    allowed_mappings = (
        await db.execute(
            select(SemanticTableMapping).where(
                SemanticTableMapping.data_source_id == ds.id,
                SemanticTableMapping.is_allowed.is_(True),
            )
        )
    ).scalars().all()

    if not allowed_mappings:
        raise SQLGuardrailError(
            f"A fonte '{ds.name}' ainda não possui tabelas liberadas na whitelist. "
            "Acesse 'Fontes de Dados (SQL)' e libere as tabelas desejadas no Mapeador Semântico."
        )

    allowed_tables = {m.table_name for m in allowed_mappings}
    pii_cols: set[str] = set()
    for m in allowed_mappings:
        for col in m.columns_meta or []:
            if col.get("pii_masked"):
                pii_cols.add(col["name"].lower())

    expected_schema = ds.schema_name if ds.dialect == "postgresql" else None
    guarded_sql = validate_and_guard_sql(
        sql=sql,
        dialect=ds.dialect,
        allowed_tables=allowed_tables,
        expected_schema=expected_schema,
    )

    secrets = decrypt_tenant_secrets(tenant_id, ds.encrypted_credentials)
    cols, rows = await asyncio.to_thread(
        _execute_query_sync,
        ds.dialect,
        secrets,
        ds.schema_name,
        guarded_sql,
    )

    if pii_cols and rows:
        for r in rows:
            for k in list(r.keys()):
                if k.lower() in pii_cols and r[k] is not None:
                    r[k] = "***MASKED***"

    return {
        "data_source_id": ds.id,
        "data_source_name": ds.name,
        "dialect": ds.dialect,
        "executed_sql": guarded_sql,
        "columns": cols,
        "rows": rows,
        "row_count": len(rows),
    }


async def get_tenant_semantic_catalog(db: AsyncSession) -> list[dict[str, Any]]:
    """Returns compact semantic catalog of connected external databases and allowed tables for the Brain."""
    sources = (
        await db.execute(select(TenantDataSource).order_by(TenantDataSource.created_at))
    ).scalars().all()
    if not sources:
        return []

    mappings = (
        await db.execute(
            select(SemanticTableMapping).where(SemanticTableMapping.is_allowed.is_(True))
        )
    ).scalars().all()

    maps_by_ds: dict[str, list[SemanticTableMapping]] = {}
    for m in mappings:
        maps_by_ds.setdefault(m.data_source_id, []).append(m)

    catalog = []
    for ds in sources:
        ds_maps = maps_by_ds.get(ds.id, [])
        catalog.append(
            {
                "data_source_id": ds.id,
                "name": ds.name,
                "dialect": ds.dialect,
                "status": ds.status,
                "schema_name": ds.schema_name,
                "business_rules": ds.business_rules or "",
                "allowed_tables": [
                    {
                        "table_name": m.table_name,
                        "canonical_entity": m.canonical_entity,
                        "display_name": m.display_name,
                        "description": m.description,
                        "columns": [
                            {
                                "name": c["name"],
                                "type": c.get("data_type", ""),
                                "role": c.get("semantic_role", ""),
                                "pii_masked": bool(c.get("pii_masked", False)),
                                "description": c.get("description", ""),
                            }
                            for c in (m.columns_meta or [])
                        ],
                    }
                    for m in ds_maps
                ],
            }
        )
    return catalog
