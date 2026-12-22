"""Multi-Tenant MCP Connector Hub (Email, Telegram, Custom MCP, and Canonical Commerce Feed)."""

import imaplib
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any

import httpx
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decrypt_tenant_secrets
from app.mcp_hub.linkedin_client import LinkedInClient
from app.models.entities import MCPConnection, MemoryNode


SIMULATED_EMAILS_BY_TENANT: dict[str, list[dict[str, Any]]] = {
    "tnt_aurora": [
        {
            "id": "eml_901",
            "from": "comercial@textilvalesul.com.br",
            "subject": "URGENTE: Reajuste Algodão Egípcio (+14%) e Atraso Lote #208",
            "date": "Hoje, 08:42",
            "snippet": "Informamos reajuste de 14% na linha 400 e 600 fios (SKU-CQ400 e SKU-KL600) devido à alta da pluma e atraso de 5 dias úteis no embarque.",
            "priority": "high",
        },
        {
            "id": "eml_902",
            "from": "keyaccount@jadexpress.com.br",
            "subject": "Nova Tabela de Frete Pesado Sul/Sudeste (+11% acima de 3kg)",
            "date": "Ontem, 17:15",
            "snippet": "Prezada operação Aurora, entra em vigor a atualização de +11% no frete rodoviário para kits cama/enxoval acima de 3kg.",
            "priority": "high",
        },
        {
            "id": "eml_903",
            "from": "compras@hotelariafasano-partner.com.br",
            "subject": "Cotação B2B — 180 Kits Cama Queen 400 Fios Brancos",
            "date": "Ontem, 14:20",
            "snippet": "Gostaria de proposta comercial com prazo de entrega em 12 dias em São Paulo para 180 unidades do Jogo Queen 400 Fios.",
            "priority": "opportunity",
        },
    ],
    "tnt_volttech": [
        {
            "id": "eml_v01",
            "from": "logistics@shenzhen-audio-oem.cn",
            "subject": "Shipment #44 Cleared — 1,500x Wireless Headset X9",
            "date": "Hoje, 07:10",
            "snippet": "Container released at Itajaí port. Next batch #45 requires PCB confirmation before Friday.",
            "priority": "normal",
        }
    ],
}

SIMULATED_TELEGRAM_BY_TENANT: dict[str, list[dict[str, Any]]] = {
    "tnt_aurora": [
        {
            "id": "tg_410",
            "channel": "War-Room E-commerce",
            "author": "Marina (Head de Tráfego)",
            "time": "Hoje, 09:30",
            "text": "Pessoal, CPA no Meta Ads do Jogo Queen 400 Fios (SKU-CQ400) subiu 26% nas últimas 48h (ROAS caiu de 3.1x pra 2.3x). Mantemos escala ou seguramos orçamento?",
        },
        {
            "id": "tg_411",
            "channel": "War-Room E-commerce",
            "author": " Carlos (CD Extrema/MG)",
            "time": "Hoje, 10:05",
            "text": "Alerta de cobertura no CD: restam só 215 unidades do SKU-CQ400 (8 dias de giro atual) e 95 unidades do Robe Modal Premium (SKU-RM210).",
        },
        {
            "id": "tg_412",
            "channel": "Alertas Marketplaces",
            "author": "Bot SLA Operação",
            "time": "Hoje, 11:12",
            "text": "Concorrente CasaNobre subiu preço do Jogo 400 Fios de R$ 379 para R$ 429 no Mercado Livre Full; janela aberta para recompor margem sem perder BuyBox.",
        },
    ],
    "tnt_volttech": [
        {
            "id": "tg_v01",
            "channel": "Comex & Estoque",
            "author": "Rafael (Importação)",
            "time": "Hoje, 09:50",
            "text": "Lote #44 do Headset X9 já está em trânsito para o CD Barueri. RMA do modelo antigo caiu para 1,1%.",
        }
    ],
}

async def read_mcp_data(
    db: AsyncSession,
    tenant_id: str,
    provider: str,
    query_filter: str = "",
) -> dict[str, Any]:
    """Reads live or simulated MCP data for Email, Telegram, or checks real Commerce connections."""
    conn = (
        await db.execute(select(MCPConnection).where(MCPConnection.provider == provider))
    ).scalars().first()

    if conn:
        conn.last_activity_at = datetime.now(timezone.utc)
        await db.flush()

    secrets = decrypt_tenant_secrets(tenant_id, conn.encrypted_credentials) if conn and conn.encrypted_credentials else {}

    if provider == "email":
        # Live IMAP if user configured real credentials
        if secrets.get("imap_host") and secrets.get("username") and secrets.get("password"):
            try:
                mail = imaplib.IMAP4_SSL(secrets["imap_host"], int(secrets.get("imap_port", 993)))
                mail.login(secrets["username"], secrets["password"])
                mail.select("INBOX")
                _, data = mail.search(None, "ALL")
                ids = data[0].split()[-5:]
                mail.logout()
                return {
                    "provider": "email",
                    "mode": "live_imap",
                    "account": secrets["username"],
                    "recent_count": len(ids),
                    "messages": SIMULATED_EMAILS_BY_TENANT.get(tenant_id, []),
                }
            except Exception as exc:
                return {"provider": "email", "mode": "fallback_after_error", "error": str(exc), "messages": SIMULATED_EMAILS_BY_TENANT.get(tenant_id, [])}

        emails = SIMULATED_EMAILS_BY_TENANT.get(tenant_id, [])
        if query_filter:
            q = query_filter.lower()
            filtered = [e for e in emails if q in e["subject"].lower() or q in e["snippet"].lower() or q in e["from"].lower()]
            if filtered:
                emails = filtered
        return {"provider": "email", "mode": "simulated_inbox" if emails else "empty_inbox", "messages": emails}

    if provider == "telegram":
        if secrets.get("bot_token"):
            try:
                async with httpx.AsyncClient(timeout=8.0) as client:
                    r = await client.get(f"https://api.telegram.org/bot{secrets['bot_token']}/getUpdates", params={"limit": 10})
                    if r.status_code == 200:
                        updates = r.json().get("result", [])
                        parsed = [
                            {
                                "id": str(u.get("update_id")),
                                "channel": u.get("message", {}).get("chat", {}).get("title", "Telegram Live"),
                                "author": u.get("message", {}).get("from", {}).get("first_name", "User"),
                                "text": u.get("message", {}).get("text", ""),
                            }
                            for u in updates
                            if u.get("message", {}).get("text")
                        ]
                        if parsed:
                            return {"provider": "telegram", "mode": "live_bot_api", "messages": parsed}
            except Exception:
                pass
        msgs = SIMULATED_TELEGRAM_BY_TENANT.get(tenant_id, [])
        return {"provider": "telegram", "mode": "simulated_war_room" if msgs else "empty_channel", "messages": msgs}

    if provider == "github":
        token = (secrets.get("personal_access_token") or settings.github_token or "").strip()
        username = ((conn.config_public or {}).get("username") or "").strip() if conn else ""
        if not token and not username:
            return {
                "provider": "github",
                "connected": False,
                "message": "Configure seu username ou Personal Access Token do GitHub na aba Conexões MCP.",
            }

        gh_headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "Henning-Neural-OS",
        }
        if token:
            gh_headers["Authorization"] = f"Bearer {token}"

        async with httpx.AsyncClient(timeout=12.0, headers=gh_headers) as client:
            if query_filter.strip().startswith("file:"):
                raw_spec = query_filter.strip()[5:].strip().lstrip("/")
                parts = raw_spec.split("/", 2)
                if len(parts) < 3:
                    return {
                        "provider": "github",
                        "error": "Formato esperado: file:owner/repo/caminho_arquivo",
                    }
                owner, repo, path = parts
                f_resp = await client.get(
                    f"https://api.github.com/repos/{owner}/{repo}/contents/{path}",
                    headers={"Accept": "application/vnd.github.raw+json"},
                )
                if f_resp.status_code >= 400:
                    return {
                        "provider": "github",
                        "file": raw_spec,
                        "status_code": f_resp.status_code,
                        "error": f_resp.text[:300],
                    }
                return {
                    "provider": "github",
                    "mode": "live_github_file",
                    "file": raw_spec,
                    "content": f_resp.text[:12000],
                }

            profile_url = "https://api.github.com/user" if token else f"https://api.github.com/users/{username}"
            repos_url = (
                "https://api.github.com/user/repos?sort=updated&per_page=25"
                if token
                else f"https://api.github.com/users/{username}/repos?sort=updated&per_page=25"
            )
            prof_resp, repos_resp = await client.get(profile_url), await client.get(repos_url)
            if prof_resp.status_code >= 400:
                return {
                    "provider": "github",
                    "connected": False,
                    "error": f"GitHub API ({prof_resp.status_code}): {prof_resp.text[:200]}",
                }
            prof_data = prof_resp.json()
            raw_repos = repos_resp.json() if repos_resp.status_code == 200 else []
            if query_filter:
                qf = query_filter.lower()
                raw_repos = [
                    r
                    for r in raw_repos
                    if qf in (r.get("name") or "").lower()
                    or qf in (r.get("description") or "").lower()
                    or qf in (r.get("language") or "").lower()
                ]

            repos_out: list[dict[str, Any]] = []
            for idx, r in enumerate(raw_repos[:20]):
                readme_preview = ""
                if idx < 5 and r.get("full_name"):
                    try:
                        rm = await client.get(
                            f"https://api.github.com/repos/{r['full_name']}/readme",
                            headers={"Accept": "application/vnd.github.raw+json"},
                        )
                        if rm.status_code == 200:
                            readme_preview = rm.text[:600]
                    except Exception:
                        pass
                repos_out.append(
                    {
                        "name": r.get("name"),
                        "full_name": r.get("full_name"),
                        "description": r.get("description") or "",
                        "language": r.get("language") or "",
                        "stars": r.get("stargazers_count", 0),
                        "updated_at": r.get("updated_at"),
                        "topics": r.get("topics", []),
                        "html_url": r.get("html_url"),
                        "private": bool(r.get("private", False)),
                        "readme_preview": readme_preview,
                    }
                )

            return {
                "provider": "github",
                "mode": "live_github_api",
                "profile": {
                    "login": prof_data.get("login"),
                    "name": prof_data.get("name"),
                    "bio": prof_data.get("bio"),
                    "public_repos": prof_data.get("public_repos"),
                    "followers": prof_data.get("followers"),
                    "html_url": prof_data.get("html_url"),
                },
                "repositories_count": len(repos_out),
                "repositories": repos_out,
            }

    if provider == "linkedin":
        li_token = (secrets.get("access_token") or settings.linkedin_access_token or "").strip()
        li_urn = (secrets.get("person_urn") or settings.linkedin_person_urn or "").strip()
        li_client = LinkedInClient(access_token=li_token, person_urn=li_urn)
        api_profile = await li_client.get_profile() if li_client.is_configured else {"connected": False}

        linkedin_memories = (
            await db.execute(
                select(MemoryNode)
                .where(MemoryNode.source_mcp == "linkedin")
                .order_by(desc(MemoryNode.created_at))
                .limit(10)
            )
        ).scalars().all()

        cfg = (conn.config_public or {}) if conn else {}
        if not api_profile.get("connected") and not linkedin_memories and not cfg.get("profile_excerpt"):
            return {
                "provider": "linkedin",
                "connected": False,
                "api_status": api_profile,
                "message": (
                    "Nenhum PDF do LinkedIn/CV importado e token OpenID inativo ou expirado. "
                    "Na aba Conexões MCP, clique em 'Importar PDF LinkedIn / CV'."
                ),
            }

        return {
            "provider": "linkedin",
            "mode": "linkedin_api_and_memory" if api_profile.get("connected") else "imported_profile_and_cv",
            "api_profile": api_profile,
            "profile_meta": cfg,
            "documents": [
                {
                    "id": m.id,
                    "label": m.label,
                    "content": m.content,
                    "created_at": m.created_at.isoformat(),
                }
                for m in linkedin_memories
            ],
        }

    if provider in ("commerce", "vtex", "mercadolivre", "shopee"):
        return {
            "provider": provider,
            "connected": False,
            "message": (
                "Nenhuma integração de loja/marketplace conectada ainda com credenciais reais. "
                "Use `get_tenant_data_catalog` para consultar bancos SQL plugados pelo seller em 'Fontes de Dados (SQL)'."
            ),
        }

    if provider == "custom_mcp" and conn and conn.config_public.get("endpoint_url"):
        endpoint = conn.config_public["endpoint_url"]
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(endpoint)
                return {"provider": "custom_mcp", "endpoint": endpoint, "status_code": r.status_code, "preview": r.text[:800]}
        except Exception as exc:
            return {"provider": "custom_mcp", "endpoint": endpoint, "error": str(exc)}

    return {"provider": provider, "status": "no_data"}


async def execute_outbound_mcp_action(
    db: AsyncSession,
    tenant_id: str,
    provider: str,
    action_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Executes an approved Email, Telegram, or Custom MCP outbound action."""
    conn = (
        await db.execute(select(MCPConnection).where(MCPConnection.provider == provider))
    ).scalars().first()
    secrets = decrypt_tenant_secrets(tenant_id, conn.encrypted_credentials) if conn and conn.encrypted_credentials else {}

    if provider == "telegram":
        bot_token = secrets.get("bot_token")
        chat_id = payload.get("recipient") or secrets.get("default_chat_id")
        if bot_token and chat_id and str(chat_id).lstrip("-").isdigit():
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"https://api.telegram.org/bot{bot_token}/sendMessage",
                    json={"chat_id": chat_id, "text": payload.get("body", "")},
                )
                return {"executed": True, "mode": "live_telegram_api", "http_status": resp.status_code}
        return {
            "executed": True,
            "mode": "simulated_telegram_dispatch",
            "channel": payload.get("recipient", "War-Room E-commerce"),
            "dispatched_at": datetime.now(timezone.utc).isoformat(),
        }

    if provider == "email":
        smtp_host = secrets.get("smtp_host")
        if smtp_host and secrets.get("username") and secrets.get("password"):
            msg = EmailMessage()
            msg["From"] = secrets["username"]
            msg["To"] = payload.get("recipient", secrets["username"])
            msg["Subject"] = payload.get("subject", "Comunicado Henning AI")
            msg.set_content(payload.get("body", ""))
            with smtplib.SMTP_SSL(smtp_host, int(secrets.get("smtp_port", 465))) as smtp:
                smtp.login(secrets["username"], secrets["password"])
                smtp.send_message(msg)
            return {"executed": True, "mode": "live_smtp"}
        return {
            "executed": True,
            "mode": "simulated_email_dispatch",
            "recipient": payload.get("recipient"),
            "subject": payload.get("subject"),
            "dispatched_at": datetime.now(timezone.utc).isoformat(),
        }

    if provider == "linkedin":
        li_token = (secrets.get("access_token") or settings.linkedin_access_token or "").strip()
        li_urn = (secrets.get("person_urn") or settings.linkedin_person_urn or "").strip()
        li_client = LinkedInClient(access_token=li_token, person_urn=li_urn)
        if action_type == "comment_post":
            return await li_client.comment_on_post(
                post_urn=payload.get("recipient", ""),
                comment_text=payload.get("body", ""),
            )
        return await li_client.create_post(
            text=payload.get("body", ""),
            title=payload.get("subject") or None,
        )

    return {
        "executed": True,
        "mode": "simulated_action",
        "provider": provider,
        "action_type": action_type,
        "dispatched_at": datetime.now(timezone.utc).isoformat(),
    }
