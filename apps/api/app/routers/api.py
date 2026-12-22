"""REST & SSE API Routers for Henning Multi-Tenant Ecosystem."""

import asyncio
import io
import json
import re
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from pypdf import PdfReader
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.brain.harness import stream_brain_chat
from app.core.config import settings
from app.core.database import get_db, get_tenant_id, tenant_session
from app.core.security import encrypt_tenant_secrets
from app.datasources.service import (
    SQLGuardrailError,
    auto_map_with_ai,
    execute_guarded_query,
    parse_connection_secrets,
    test_and_introspect,
)
from app.mcp_hub.connectors import execute_outbound_mcp_action, read_mcp_data
from app.memory.service import build_organic_brain_graph, store_shared_memory
from app.memory.telemetry import neural_bus
from app.models.entities import (
    Agent,
    Conversation,
    MCPConnection,
    MemoryNode,
    Message,
    PendingApproval,
    SemanticTableMapping,
    Skill,
    Tenant,
    TenantDataSource,
)

router = APIRouter(prefix="/api")


# --- Schemas ---

class TenantCreate(BaseModel):
    name: str
    workspace_type: str = "ecommerce"  # ecommerce | personal_career | custom
    commerce_segment: str = "Omnichannel E-commerce"


class ChatStreamRequest(BaseModel):
    message: str
    conversation_id: str | None = None
    model: str | None = None
    reasoning_effort: str = "medium"
    pinned_agent_id: str | None = None
    web_search_enabled: bool = True


class AgentPayload(BaseModel):
    name: str
    role: str
    color: str = "#06b6d4"
    icon: str = "bot"
    system_prompt: str
    model_override: str | None = None
    reasoning_effort: str = "medium"
    autonomy_mode: str = "require_approval"
    skill_ids: list[str] = Field(default_factory=list)
    mcp_providers: list[str] = Field(default_factory=list)
    is_active: bool = True


class SkillPayload(BaseModel):
    name: str
    category: str = "ecommerce"
    description: str
    instructions_md: str
    output_format: str = "rich_chat"
    is_active: bool = True


class MCPUpdatePayload(BaseModel):
    status: str | None = None
    config_public: dict[str, Any] | None = None
    secrets: dict[str, Any] | None = None


class MemoryCreatePayload(BaseModel):
    label: str
    content: str
    node_type: str = "preference"
    importance: float = 0.9


class ApprovalDecisionPayload(BaseModel):
    decision: str  # approve | reject
    edited_payload: dict[str, Any] | None = None


class DataSourceCreatePayload(BaseModel):
    name: str
    dialect: str = "postgresql"  # postgresql | mysql
    schema_name: str = "public"
    connection_uri: str | None = None
    host: str | None = None
    port: int | None = None
    database: str | None = None
    username: str | None = None
    password: str | None = None
    sslmode: str | None = None
    business_rules: str = ""


class MappingUpdatePayload(BaseModel):
    is_allowed: bool | None = None
    canonical_entity: str | None = None
    display_name: str | None = None
    description: str | None = None
    columns_meta: list[dict[str, Any]] | None = None


class RulesUpdatePayload(BaseModel):
    business_rules: str


class QueryPreviewPayload(BaseModel):
    sql: str


# --- System & Multi-Tenant ---

@router.get("/system/bootstrap")
async def system_bootstrap(tenant_id: str = Depends(get_tenant_id)) -> dict[str, Any]:
    async with tenant_session("__system_seed__") as sys_db:
        tenants = (await sys_db.execute(select(Tenant).order_by(Tenant.created_at))).scalars().all()

    active = next((t for t in tenants if t.id == tenant_id), tenants[0] if tenants else None)
    return {
        "active_tenant": {
            "id": active.id,
            "name": active.name,
            "slug": active.slug,
            "plan": active.plan,
            "workspace_type": active.workspace_type,
            "commerce_segment": active.commerce_segment,
            "default_model": active.default_model,
        }
        if active
        else None,
        "tenants": [
            {
                "id": t.id,
                "name": t.name,
                "slug": t.slug,
                "plan": t.plan,
                "workspace_type": t.workspace_type,
                "commerce_segment": t.commerce_segment,
            }
            for t in tenants
        ],
        "models": {
            "default": settings.openai_default_model,
            "available": settings.available_models_list,
        },
    }


@router.post("/tenants")
async def create_tenant(body: TenantCreate) -> dict[str, Any]:
    wtype = body.workspace_type if body.workspace_type in ("ecommerce", "personal_career", "custom") else "ecommerce"
    slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-") or "workspace"
    async with tenant_session("__system_seed__") as db:
        t = Tenant(
            name=body.name,
            slug=f"{slug}-{len((await db.execute(select(Tenant))).scalars().all()) + 1}",
            workspace_type=wtype,
            plan="personal" if wtype == "personal_career" else "enterprise",
            commerce_segment=body.commerce_segment,
            default_model=settings.openai_default_model,
        )
        db.add(t)
        await db.flush()

        if wtype == "personal_career":
            sk = Skill(
                tenant_id=t.id,
                name="Auditoria LinkedIn × GitHub × CV",
                slug="auditoria-linkedin-github-cv",
                category="carreira",
                description="Cruza repositórios reais do GitHub com o perfil do LinkedIn/CV importado e sugere melhorias.",
                instructions_md="1. Leia MCP `github` e MCP `linkedin`.\n2. Liste gaps e reescreva Headline/Sobre com impacto.",
                output_format="rich_chat",
                is_builtin=True,
            )
            db.add(sk)
            await db.flush()
            db.add(
                Agent(
                    tenant_id=t.id,
                    name="Mentor de Carreira",
                    role="Estrategista de LinkedIn, GitHub e Portfólio Tech",
                    color="#0B3D2E",
                    icon="bot",
                    system_prompt="Você é um Mentor de Carreira Tech sênior focado em cruzar projetos reais do GitHub com LinkedIn e CV.",
                    reasoning_effort="high",
                    autonomy_mode="require_approval",
                    skill_ids=[sk.id],
                    mcp_providers=["github", "linkedin", "email", "telegram"],
                )
            )
            db.add_all(
                [
                    MCPConnection(
                        tenant_id=t.id,
                        provider="github",
                        name="GitHub API & Repositórios",
                        category="career_dev",
                        status="disconnected",
                        config_public={"username": ""},
                        capabilities=["list_repositories", "read_readme", "analyze_stack_and_activity"],
                    ),
                    MCPConnection(
                        tenant_id=t.id,
                        provider="linkedin",
                        name="LinkedIn Perfil (PDF / CV)",
                        category="career_dev",
                        status="disconnected",
                        config_public={"headline": "", "profile_url": ""},
                        capabilities=["read_profile_pdf", "audit_headline_about", "draft_linkedin_post"],
                    ),
                    MCPConnection(
                        tenant_id=t.id,
                        provider="email",
                        name="Email Pessoal",
                        category="communication",
                        status="simulated",
                        config_public={"account": f"contato@{slug}.com"},
                        capabilities=["search_emails", "draft_or_send_email"],
                    ),
                    MCPConnection(
                        tenant_id=t.id,
                        provider="telegram",
                        name="Telegram Pessoal",
                        category="communication",
                        status="simulated",
                        config_public={"bot_username": f"@{slug.replace('-', '')}Bot"},
                        capabilities=["read_recent_messages", "send_telegram_message"],
                    ),
                    MCPConnection(
                        tenant_id=t.id,
                        provider="custom_mcp",
                        name="Custom MCP Server (SSE / HTTP)",
                        category="custom",
                        status="disconnected",
                        config_public={"endpoint_url": "", "transport": "streamable_http"},
                        capabilities=["discover_tools", "invoke_remote_tool"],
                    ),
                ]
            )
        else:
            db.add_all(
                [
                    MCPConnection(
                        tenant_id=t.id,
                        provider="email",
                        name="Email Corporativo (Gmail / IMAP)",
                        category="communication",
                        status="simulated",
                        config_public={"account": f"ops@{slug}.com.br"},
                        capabilities=["search_emails", "draft_or_send_email"],
                    ),
                    MCPConnection(
                        tenant_id=t.id,
                        provider="telegram",
                        name="Telegram War-Room Bot",
                        category="communication",
                        status="simulated",
                        config_public={"bot_username": f"@{slug.replace('-', '')}Bot"},
                        capabilities=["read_recent_messages", "send_telegram_message"],
                    ),
                    MCPConnection(
                        tenant_id=t.id,
                        provider="vtex",
                        name="VTEX Commerce",
                        category="ecommerce",
                        status="roadmap",
                        capabilities=["orders_feed", "sku_inventory", "pricing_hub"],
                    ),
                    MCPConnection(
                        tenant_id=t.id,
                        provider="mercadolivre",
                        name="Mercado Livre",
                        category="marketplace",
                        status="roadmap",
                        capabilities=["orders_and_fees", "questions_sla", "reputation_monitor"],
                    ),
                    MCPConnection(
                        tenant_id=t.id,
                        provider="shopee",
                        name="Shopee Oficial",
                        category="marketplace",
                        status="roadmap",
                        capabilities=["orders_sync", "shopee_ads"],
                    ),
                ]
            )
        return {
            "id": t.id,
            "name": t.name,
            "slug": t.slug,
            "workspace_type": t.workspace_type,
            "commerce_segment": t.commerce_segment,
        }


# --- Conversations & Streaming Chat ---

@router.get("/conversations")
async def list_conversations(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    convs = (
        await db.execute(select(Conversation).order_by(desc(Conversation.updated_at), desc(Conversation.created_at)).limit(30))
    ).scalars().all()
    return [
        {"id": c.id, "title": c.title, "created_at": c.created_at.isoformat()}
        for c in convs
    ]


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    conv = (await db.execute(select(Conversation).where(Conversation.id == conversation_id))).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msgs = (
        await db.execute(
            select(Message).where(Message.conversation_id == conversation_id).order_by(Message.created_at.asc())
        )
    ).scalars().all()

    # Sync latest approval status into stored message UI blocks
    approvals = (
        await db.execute(select(PendingApproval).where(PendingApproval.conversation_id == conversation_id))
    ).scalars().all()
    apr_status = {a.id: a.status for a in approvals}

    formatted_msgs = []
    for m in msgs:
        blocks = []
        for b in (m.ui_blocks or []):
            if b.get("block_type") == "approval" and b.get("approval_id") in apr_status:
                b = {**b, "status": apr_status[b["approval_id"]]}
            blocks.append(b)
        formatted_msgs.append(
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "thinking_summary": m.thinking_summary,
                "model_used": m.model_used,
                "ui_blocks": blocks,
                "active_agents": m.active_agents or [],
                "created_at": m.created_at.isoformat(),
            }
        )

    return {"id": conv.id, "title": conv.title, "messages": formatted_msgs}


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    conv = (await db.execute(select(Conversation).where(Conversation.id == conversation_id))).scalar_one_or_none()
    if conv:
        await db.delete(conv)
    return {"deleted": True}


@router.post("/chat/stream")
async def chat_stream(
    body: ChatStreamRequest,
    tenant_id: str = Depends(get_tenant_id),
) -> StreamingResponse:
    async def event_generator():
        async with tenant_session(tenant_id) as db:
            async for chunk in stream_brain_chat(
                db=db,
                tenant_id=tenant_id,
                user_message=body.message,
                conversation_id=body.conversation_id,
                model_name=body.model,
                reasoning_effort=body.reasoning_effort,
                pinned_agent_id=body.pinned_agent_id,
                web_search_enabled=body.web_search_enabled,
            ):
                yield chunk

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/approvals/{approval_id}/decide")
async def decide_approval(
    approval_id: str,
    body: ApprovalDecisionPayload,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    apr = (await db.execute(select(PendingApproval).where(PendingApproval.id == approval_id))).scalar_one_or_none()
    if not apr:
        raise HTTPException(status_code=404, detail="Approval not found")

    if body.edited_payload:
        apr.payload = {**apr.payload, **body.edited_payload}

    if body.decision == "approve":
        res = await execute_outbound_mcp_action(
            db=db,
            tenant_id=tenant_id,
            provider=apr.mcp_provider,
            action_type=apr.action_type,
            payload=apr.payload,
        )
        apr.status = "approved"
        apr.executed_result = res
        conn = (await db.execute(select(MCPConnection).where(MCPConnection.provider == apr.mcp_provider))).scalars().first()
        await neural_bus.emit(
            tenant_id=tenant_id,
            event_type="mcp.call",
            source_id="brain_central",
            target_id=conn.id if conn else "brain_central",
            label=f"Ação Aprovada & Disparada ({apr.mcp_provider.upper()})",
            detail=apr.title,
        )
    else:
        apr.status = "rejected"
        apr.executed_result = {"rejected": True}

    return {"id": apr.id, "status": apr.status, "result": apr.executed_result}


# --- Agents Studio ---

@router.get("/agents")
async def list_agents(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    agents = (await db.execute(select(Agent).order_by(Agent.created_at))).scalars().all()
    return [
        {
            "id": a.id,
            "name": a.name,
            "role": a.role,
            "color": a.color,
            "icon": a.icon,
            "system_prompt": a.system_prompt,
            "model_override": a.model_override,
            "reasoning_effort": a.reasoning_effort,
            "autonomy_mode": a.autonomy_mode,
            "skill_ids": a.skill_ids or [],
            "mcp_providers": a.mcp_providers or [],
            "is_active": a.is_active,
        }
        for a in agents
    ]


@router.post("/agents")
async def create_agent(
    body: AgentPayload,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ag = Agent(tenant_id=tenant_id, **body.model_dump())
    db.add(ag)
    await db.flush()
    await neural_bus.emit(
        tenant_id=tenant_id,
        event_type="synapse.fire",
        source_id="brain_central",
        target_id=ag.id,
        label=f"Novo Agente Conectado: {ag.name}",
        detail=ag.role,
    )
    return {"id": ag.id, **body.model_dump()}


@router.put("/agents/{agent_id}")
async def update_agent(
    agent_id: str,
    body: AgentPayload,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ag = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if not ag:
        raise HTTPException(status_code=404, detail="Agent not found")
    for k, v in body.model_dump().items():
        setattr(ag, k, v)
    await db.flush()
    return {"id": ag.id, **body.model_dump()}


@router.delete("/agents/{agent_id}")
async def delete_agent(agent_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    ag = (await db.execute(select(Agent).where(Agent.id == agent_id))).scalar_one_or_none()
    if ag:
        await db.delete(ag)
    return {"deleted": True}


# --- Skills Engine ---

@router.get("/skills")
async def list_skills(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    skills = (await db.execute(select(Skill).order_by(Skill.created_at))).scalars().all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "slug": s.slug,
            "category": s.category,
            "description": s.description,
            "instructions_md": s.instructions_md,
            "output_format": s.output_format,
            "is_builtin": s.is_builtin,
            "is_active": s.is_active,
        }
        for s in skills
    ]


@router.post("/skills")
async def create_skill(
    body: SkillPayload,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-") or "skill"
    sk = Skill(tenant_id=tenant_id, slug=slug, is_builtin=False, **body.model_dump())
    db.add(sk)
    await db.flush()
    return {"id": sk.id, "slug": sk.slug, **body.model_dump()}


@router.put("/skills/{skill_id}")
async def update_skill(skill_id: str, body: SkillPayload, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    sk = (await db.execute(select(Skill).where(Skill.id == skill_id))).scalar_one_or_none()
    if not sk:
        raise HTTPException(status_code=404, detail="Skill not found")
    for k, v in body.model_dump().items():
        setattr(sk, k, v)
    await db.flush()
    return {"id": sk.id, "slug": sk.slug, **body.model_dump()}


@router.delete("/skills/{skill_id}")
async def delete_skill(skill_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    sk = (await db.execute(select(Skill).where(Skill.id == skill_id))).scalar_one_or_none()
    if sk:
        await db.delete(sk)
    return {"deleted": True}


# --- Dedicated MCP Hub ---

@router.get("/mcps")
async def list_mcps(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    mcps = (await db.execute(select(MCPConnection).order_by(MCPConnection.created_at))).scalars().all()
    return [
        {
            "id": m.id,
            "provider": m.provider,
            "name": m.name,
            "category": m.category,
            "status": m.status,
            "config_public": m.config_public or {},
            "has_credentials": bool(m.encrypted_credentials),
            "capabilities": m.capabilities or [],
            "last_activity_at": m.last_activity_at.isoformat() if m.last_activity_at else None,
        }
        for m in mcps
    ]


@router.put("/mcps/{mcp_id}")
async def update_mcp_connection(
    mcp_id: str,
    body: MCPUpdatePayload,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    conn = (await db.execute(select(MCPConnection).where(MCPConnection.id == mcp_id))).scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=404, detail="MCP Connection not found")

    if body.config_public is not None:
        conn.config_public = {**(conn.config_public or {}), **body.config_public}
    if body.secrets:
        conn.encrypted_credentials = encrypt_tenant_secrets(tenant_id, body.secrets)
        if conn.status in ("disconnected", "simulated"):
            conn.status = "connected"
    if body.status is not None:
        conn.status = body.status

    await db.flush()
    return {
        "id": conn.id,
        "provider": conn.provider,
        "status": conn.status,
        "config_public": conn.config_public,
        "has_credentials": bool(conn.encrypted_credentials),
    }


@router.post("/mcps/{mcp_id}/test")
async def test_mcp_connection(
    mcp_id: str,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    conn = (await db.execute(select(MCPConnection).where(MCPConnection.id == mcp_id))).scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=404, detail="MCP Connection not found")

    sample = await read_mcp_data(db, tenant_id, conn.provider)
    await neural_bus.emit(
        tenant_id=tenant_id,
        event_type="mcp.call",
        source_id=conn.id,
        target_id="brain_central",
        label=f"Pulso de Teste MCP ({conn.name})",
        detail="Sincronização validada com sucesso.",
    )
    return {"ok": True, "provider": conn.provider, "preview": sample}


@router.post("/mcps/linkedin/import")
async def import_linkedin_or_cv(
    file: UploadFile | None = File(default=None),
    pasted_text: str = Form(default=""),
    doc_kind: str = Form(default="linkedin_pdf"),
    profile_url: str = Form(default=""),
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Extracts text from an uploaded LinkedIn Profile PDF / Resume CV (or pasted text) into Shared Memory."""
    extracted_parts: list[str] = []
    filename = "texto_colado"

    if file is not None and file.filename:
        filename = file.filename
        raw_bytes = await file.read()
        if filename.lower().endswith(".pdf") or file.content_type == "application/pdf":
            try:
                reader = PdfReader(io.BytesIO(raw_bytes))
                pdf_text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
                if pdf_text:
                    extracted_parts.append(pdf_text)
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Falha ao ler PDF: {exc}") from exc
        else:
            extracted_parts.append(raw_bytes.decode("utf-8", errors="replace").strip())

    if pasted_text.strip():
        extracted_parts.append(pasted_text.strip())

    full_text = "\n\n".join(p for p in extracted_parts if p).strip()
    if len(full_text) < 20:
        raise HTTPException(
            status_code=400,
            detail="Não foi possível extrair texto suficiente do arquivo ou campo de texto.",
        )

    conn = (
        await db.execute(select(MCPConnection).where(MCPConnection.provider == "linkedin"))
    ).scalars().first()
    if conn is None:
        conn = MCPConnection(
            tenant_id=tenant_id,
            provider="linkedin",
            name="LinkedIn Perfil (PDF / CV)",
            category="career_dev",
            status="connected",
            capabilities=["read_profile_pdf", "audit_headline_about", "draft_linkedin_post"],
        )
        db.add(conn)
        await db.flush()

    conn.status = "connected"
    conn.last_activity_at = datetime.now(timezone.utc)
    conn.config_public = {
        **(conn.config_public or {}),
        "profile_url": profile_url.strip() or (conn.config_public or {}).get("profile_url", ""),
        "last_document": filename,
        "doc_kind": doc_kind,
        "chars_count": len(full_text),
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "profile_excerpt": full_text[:3500],
    }

    label = f"Perfil LinkedIn/CV ({filename})"
    node, edges = await store_shared_memory(
        db=db,
        tenant_id=tenant_id,
        label=label,
        content=full_text[:12000],
        node_type="fact",
        created_by_agent="LinkedIn / CV Importer",
        source_mcp="linkedin",
        importance=0.95,
    )
    await db.flush()

    await neural_bus.emit(
        tenant_id=tenant_id,
        event_type="memory.write",
        source_id=conn.id,
        target_id=node.id,
        label=f"Perfil Importado: {filename}",
        detail=f"{len(full_text)} caracteres indexados no Cérebro",
        metadata={"edges_wired": len(edges)},
    )

    return {
        "ok": True,
        "filename": filename,
        "chars_extracted": len(full_text),
        "memory_id": node.id,
    }


# --- BYODB (External Seller Data Sources & Semantic Mapping) ---

def _serialize_mapping(m: SemanticTableMapping) -> dict[str, Any]:
    return {
        "id": m.id,
        "data_source_id": m.data_source_id,
        "schema_name": m.schema_name,
        "table_name": m.table_name,
        "is_allowed": m.is_allowed,
        "canonical_entity": m.canonical_entity,
        "display_name": m.display_name,
        "description": m.description,
        "columns_meta": m.columns_meta or [],
    }


@router.get("/datasources")
async def list_data_sources(db: AsyncSession = Depends(get_db)) -> list[dict[str, Any]]:
    sources = (await db.execute(select(TenantDataSource).order_by(TenantDataSource.created_at))).scalars().all()
    mappings = (await db.execute(select(SemanticTableMapping))).scalars().all()
    counts: dict[str, dict[str, int]] = {}
    for m in mappings:
        entry = counts.setdefault(m.data_source_id, {"total": 0, "allowed": 0})
        entry["total"] += 1
        if m.is_allowed:
            entry["allowed"] += 1

    return [
        {
            "id": ds.id,
            "name": ds.name,
            "dialect": ds.dialect,
            "status": ds.status,
            "host_display": ds.host_display,
            "schema_name": ds.schema_name,
            "business_rules": ds.business_rules or "",
            "last_error": ds.last_error or "",
            "last_introspected_at": ds.last_introspected_at.isoformat() if ds.last_introspected_at else None,
            "tables_total": counts.get(ds.id, {}).get("total", 0),
            "tables_allowed": counts.get(ds.id, {}).get("allowed", 0),
        }
        for ds in sources
    ]


@router.post("/datasources")
async def create_data_source(
    body: DataSourceCreatePayload,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    dialect = body.dialect.lower().strip()
    if dialect not in ("postgresql", "mysql"):
        raise HTTPException(status_code=400, detail="Dialeto deve ser 'postgresql' ou 'mysql'.")

    raw_secrets = {
        "connection_uri": body.connection_uri,
        "host": body.host,
        "port": body.port,
        "database": body.database,
        "username": body.username,
        "password": body.password,
        "sslmode": body.sslmode,
    }
    try:
        normalized_secrets, host_display = parse_connection_secrets(raw_secrets, dialect, body.schema_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ds = TenantDataSource(
        tenant_id=tenant_id,
        name=body.name.strip(),
        dialect=dialect,
        status="draft",
        host_display=host_display,
        schema_name=(body.schema_name or "public").strip(),
        encrypted_credentials=encrypt_tenant_secrets(tenant_id, normalized_secrets),
        business_rules=body.business_rules or "",
    )
    db.add(ds)
    await db.flush()

    discovered: list[SemanticTableMapping] = []
    try:
        discovered = await test_and_introspect(db, tenant_id, ds)
        await neural_bus.emit(
            tenant_id=tenant_id,
            event_type="mcp.call",
            source_id=ds.id,
            target_id="brain_central",
            label=f"Banco Conectado: {ds.name}",
            detail=f"{len(discovered)} tabela(s) descoberta(s) no schema {ds.schema_name}",
        )
    except Exception:
        # Keeps data source saved with ds.status='error' and ds.last_error so the seller can adjust credentials
        pass

    return {
        "id": ds.id,
        "name": ds.name,
        "dialect": ds.dialect,
        "status": ds.status,
        "host_display": ds.host_display,
        "schema_name": ds.schema_name,
        "business_rules": ds.business_rules or "",
        "last_error": ds.last_error or "",
        "tables_total": len(discovered),
        "tables_allowed": sum(1 for m in discovered if m.is_allowed),
        "mappings": [_serialize_mapping(m) for m in discovered],
    }


@router.delete("/datasources/{ds_id}")
async def delete_data_source(ds_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    ds = (await db.execute(select(TenantDataSource).where(TenantDataSource.id == ds_id))).scalar_one_or_none()
    if ds:
        await db.delete(ds)
    return {"deleted": True}


@router.post("/datasources/{ds_id}/introspect")
async def introspect_data_source(
    ds_id: str,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ds = (await db.execute(select(TenantDataSource).where(TenantDataSource.id == ds_id))).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="Data source not found")
    try:
        mappings = await test_and_introspect(db, tenant_id, ds)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Falha ao conectar/ler schema: {exc}") from exc

    return {
        "status": ds.status,
        "tables_total": len(mappings),
        "mappings": [_serialize_mapping(m) for m in mappings],
    }


@router.post("/datasources/{ds_id}/auto-map")
async def automap_data_source(
    ds_id: str,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ds = (await db.execute(select(TenantDataSource).where(TenantDataSource.id == ds_id))).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="Data source not found")
    try:
        mappings = await auto_map_with_ai(db, tenant_id, ds)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Falha no mapeamento semântico IA: {exc}") from exc

    await neural_bus.emit(
        tenant_id=tenant_id,
        event_type="synapse.fire",
        source_id=ds.id,
        target_id="brain_central",
        label=f"Mapeamento IA Concluído: {ds.name}",
        detail=f"{sum(1 for m in mappings if m.is_allowed)} tabela(s) liberada(s)",
    )
    return {
        "business_rules": ds.business_rules or "",
        "mappings": [_serialize_mapping(m) for m in mappings],
    }


@router.get("/datasources/{ds_id}/mappings")
async def get_data_source_mappings(ds_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    ds = (await db.execute(select(TenantDataSource).where(TenantDataSource.id == ds_id))).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="Data source not found")
    mappings = (
        await db.execute(
            select(SemanticTableMapping)
            .where(SemanticTableMapping.data_source_id == ds_id)
            .order_by(SemanticTableMapping.table_name)
        )
    ).scalars().all()
    return {
        "data_source_id": ds.id,
        "business_rules": ds.business_rules or "",
        "mappings": [_serialize_mapping(m) for m in mappings],
    }


@router.put("/datasources/{ds_id}/mappings/{map_id}")
async def update_table_mapping(
    ds_id: str,
    map_id: str,
    body: MappingUpdatePayload,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    m = (
        await db.execute(
            select(SemanticTableMapping).where(
                SemanticTableMapping.id == map_id,
                SemanticTableMapping.data_source_id == ds_id,
            )
        )
    ).scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Table mapping not found")

    if body.is_allowed is not None:
        m.is_allowed = body.is_allowed
    if body.canonical_entity is not None:
        m.canonical_entity = body.canonical_entity
    if body.display_name is not None:
        m.display_name = body.display_name
    if body.description is not None:
        m.description = body.description
    if body.columns_meta is not None:
        m.columns_meta = body.columns_meta

    await db.flush()
    return _serialize_mapping(m)


@router.put("/datasources/{ds_id}/rules")
async def update_data_source_rules(
    ds_id: str,
    body: RulesUpdatePayload,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    ds = (await db.execute(select(TenantDataSource).where(TenantDataSource.id == ds_id))).scalar_one_or_none()
    if not ds:
        raise HTTPException(status_code=404, detail="Data source not found")
    ds.business_rules = body.business_rules
    await db.flush()
    return {"id": ds.id, "business_rules": ds.business_rules}


@router.post("/datasources/{ds_id}/query-preview")
async def preview_guarded_query(
    ds_id: str,
    body: QueryPreviewPayload,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        return await execute_guarded_query(db, tenant_id, ds_id, body.sql)
    except SQLGuardrailError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Organic Brain Map & Shared Memory ---

@router.get("/brain/graph")
async def get_brain_graph(
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    graph = await build_organic_brain_graph(db, tenant_id)
    recent = await neural_bus.recent_events(tenant_id, limit=25)
    return {**graph, "recent_events": recent}


@router.get("/brain/telemetry/stream")
async def stream_neural_telemetry(tenant_id: str = Query(default="tnt_aurora")) -> StreamingResponse:
    async def gen():
        q = neural_bus.subscribe(tenant_id)
        try:
            yield f"data: {json.dumps({'type': 'connected', 'tenant_id': tenant_id})}\n\n"
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"data: {json.dumps({'type': 'neural_event', 'event': ev}, ensure_ascii=False)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            neural_bus.unsubscribe(tenant_id, q)

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.post("/brain/memories")
async def add_manual_memory(
    body: MemoryCreatePayload,
    tenant_id: str = Depends(get_tenant_id),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    node, edges = await store_shared_memory(
        db=db,
        tenant_id=tenant_id,
        label=body.label,
        content=body.content,
        node_type=body.node_type,
        created_by_agent="Fundador / Usuário",
        importance=body.importance,
    )
    await neural_bus.emit(
        tenant_id=tenant_id,
        event_type="memory.write",
        source_id="brain_central",
        target_id=node.id,
        label=f"Memória Injetada: {node.label}",
        detail=node.content[:140],
    )
    return {"id": node.id, "label": node.label, "edges_created": len(edges)}


@router.delete("/brain/memories/{memory_id}")
async def delete_memory(memory_id: str, db: AsyncSession = Depends(get_db)) -> dict[str, bool]:
    mem = (await db.execute(select(MemoryNode).where(MemoryNode.id == memory_id))).scalar_one_or_none()
    if mem:
        await db.delete(mem)
    return {"deleted": True}


# --- Export Downloads ---

@router.get("/exports/{filename}")
async def download_export(filename: str) -> FileResponse:
    safe_name = filename.replace("/", "").replace("..", "")
    path = settings.exports_dir / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Export file not found")

    media_types = {
        ".pdf": "application/pdf",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".csv": "text/csv; charset=utf-8",
    }
    return FileResponse(
        path=path,
        filename=safe_name,
        media_type=media_types.get(path.suffix.lower(), "application/octet-stream"),
    )
