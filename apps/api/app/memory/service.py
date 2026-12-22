from typing import Any

from openai import AsyncOpenAI
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.entities import (
    Agent,
    MCPConnection,
    MemoryEdge,
    MemoryNode,
    SemanticTableMapping,
    Skill,
    Tenant,
    TenantDataSource,
)


_openai_client: AsyncOpenAI | None = None


def get_openai_client() -> AsyncOpenAI:
    global _openai_client
    if _openai_client is None:
        _openai_client = AsyncOpenAI(api_key=settings.openai_api_key)
    return _openai_client


async def compute_embedding(text_input: str) -> list[float] | None:
    if not settings.openai_api_key or not text_input.strip():
        return None
    try:
        client = get_openai_client()
        resp = await client.embeddings.create(
            model=settings.openai_embedding_model,
            input=text_input[:4000],
        )
        return resp.data[0].embedding
    except Exception:
        return None


async def recall_shared_memories(
    db: AsyncSession,
    query: str,
    limit: int = 8,
) -> list[MemoryNode]:
    """Hybrid semantic (pgvector cosine) + keyword + importance recall across the tenant's Shared Brain."""
    all_nodes = (
        await db.execute(
            select(MemoryNode).order_by(desc(MemoryNode.importance), desc(MemoryNode.created_at)).limit(40)
        )
    ).scalars().all()
    if not all_nodes:
        return []

    if not query.strip():
        return list(all_nodes[:limit])

    q_emb = await compute_embedding(query)
    q_terms = [t.lower() for t in query.split() if len(t) > 2]

    scored: list[tuple[float, MemoryNode]] = []
    for node in all_nodes:
        score = node.importance * 0.35
        hay = f"{node.label} {node.content} {node.node_type}".lower()
        for term in q_terms:
            if term in hay:
                score += 0.22
        if q_emb is not None and node.embedding is not None:
            # Dot product on normalized OpenAI embeddings equals cosine similarity
            dot = sum(a * b for a, b in zip(q_emb, list(node.embedding)))
            score += max(0.0, float(dot)) * 0.85
        scored.append((score, node))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [n for _, n in scored[:limit]]


async def store_shared_memory(
    db: AsyncSession,
    tenant_id: str,
    label: str,
    content: str,
    node_type: str = "fact",
    created_by_agent: str = "Central Brain",
    source_mcp: str | None = None,
    importance: float = 0.82,
    related_query: str | None = None,
) -> tuple[MemoryNode, list[MemoryEdge]]:
    """Persists a new shared memory neuron and auto-wires synaptic edges to related memories."""
    emb = await compute_embedding(f"{label}: {content}")
    related = await recall_shared_memories(db, related_query or f"{label} {content}", limit=2)

    node = MemoryNode(
        tenant_id=tenant_id,
        node_type=node_type,
        label=label[:160],
        content=content,
        embedding=emb,
        created_by_agent=created_by_agent,
        source_mcp=source_mcp,
        importance=min(1.0, max(0.1, importance)),
    )
    db.add(node)
    await db.flush()

    edges: list[MemoryEdge] = []
    for target in related:
        if target.id == node.id:
            continue
        edge = MemoryEdge(
            tenant_id=tenant_id,
            source_node_id=node.id,
            target_node_id=target.id,
            relation="sinapse_contextual",
            weight=0.78,
        )
        db.add(edge)
        edges.append(edge)

    await db.flush()
    return node, edges


async def build_organic_brain_graph(db: AsyncSession, tenant_id: str) -> dict[str, Any]:
    """Builds the complete organic neural network topology for the active tenant."""
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()
    agents = (await db.execute(select(Agent).order_by(Agent.created_at))).scalars().all()
    skills = (await db.execute(select(Skill).where(Skill.is_active.is_(True)))).scalars().all()
    mcps = (await db.execute(select(MCPConnection).order_by(MCPConnection.created_at))).scalars().all()
    memories = (
        await db.execute(select(MemoryNode).order_by(desc(MemoryNode.created_at)).limit(50))
    ).scalars().all()
    mem_edges = (await db.execute(select(MemoryEdge))).scalars().all()
    data_sources = (await db.execute(select(TenantDataSource).order_by(TenantDataSource.created_at))).scalars().all()
    allowed_maps = (
        await db.execute(select(SemanticTableMapping).where(SemanticTableMapping.is_allowed.is_(True)))
    ).scalars().all()
    maps_count_by_ds: dict[str, int] = {}
    for am in allowed_maps:
        maps_count_by_ds[am.data_source_id] = maps_count_by_ds.get(am.data_source_id, 0) + 1

    nodes: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []

    brain_id = "brain_central"
    nodes.append(
        {
            "id": brain_id,
            "kind": "brain",
            "label": f"Cérebro Central ({tenant.default_model if tenant else settings.openai_default_model})",
            "sublabel": tenant.name if tenant else "Workspace",
            "color": "#22d3ee",
            "radius": 22,
            "orbit": 0,
            "details": {
                "description": "Núcleo de raciocínio OpenAI Responses API com Thinking nativo e acesso total à Memória Compartilhada.",
                "model": tenant.default_model if tenant else settings.openai_default_model,
                "segment": tenant.commerce_segment if tenant else "",
            },
        }
    )

    agent_by_name: dict[str, str] = {}
    mcp_by_provider: dict[str, str] = {}

    for mcp in mcps:
        mcp_by_provider[mcp.provider] = mcp.id
        status_colors = {
            "connected": "#34d399",
            "simulated": "#38bdf8",
            "roadmap": "#64748b",
            "disconnected": "#475569",
        }
        nodes.append(
            {
                "id": mcp.id,
                "kind": "mcp",
                "provider": mcp.provider,
                "status": mcp.status,
                "label": mcp.name,
                "sublabel": f"MCP • {mcp.status.upper()}",
                "color": status_colors.get(mcp.status, "#38bdf8"),
                "radius": 11 if mcp.status != "roadmap" else 9,
                "orbit": 3,
                "details": {
                    "provider": mcp.provider,
                    "category": mcp.category,
                    "status": mcp.status,
                    "capabilities": mcp.capabilities,
                    "config": mcp.config_public,
                },
            }
        )
        if mcp.status in ("connected", "simulated"):
            links.append(
                {
                    "source": brain_id,
                    "target": mcp.id,
                    "kind": "mcp_bus",
                    "label": "barramento_mcp",
                    "strength": 0.35,
                }
            )

    skill_ids_present = set()
    for sk in skills:
        skill_ids_present.add(sk.id)
        nodes.append(
            {
                "id": sk.id,
                "kind": "skill",
                "label": sk.name,
                "sublabel": f"Skill • {sk.category}",
                "color": "#f472b6",
                "radius": 9,
                "orbit": 2,
                "details": {
                    "category": sk.category,
                    "description": sk.description,
                    "instructions_md": sk.instructions_md,
                    "output_format": sk.output_format,
                },
            }
        )

    for ag in agents:
        agent_by_name[ag.name] = ag.id
        nodes.append(
            {
                "id": ag.id,
                "kind": "agent",
                "label": ag.name,
                "sublabel": ag.role,
                "color": ag.color or "#a855f7",
                "radius": 15 if ag.is_active else 11,
                "orbit": 1,
                "details": {
                    "role": ag.role,
                    "system_prompt": ag.system_prompt,
                    "reasoning_effort": ag.reasoning_effort,
                    "autonomy_mode": ag.autonomy_mode,
                    "mcp_providers": ag.mcp_providers,
                    "is_active": ag.is_active,
                },
            }
        )
        links.append(
            {
                "source": brain_id,
                "target": ag.id,
                "kind": "agent_synapse",
                "label": "orquestra",
                "strength": 0.9,
            }
        )
        for sk_id in ag.skill_ids or []:
            if sk_id in skill_ids_present:
                links.append(
                    {
                        "source": ag.id,
                        "target": sk_id,
                        "kind": "skill_link",
                        "label": "domina_skill",
                        "strength": 0.65,
                    }
                )
        for prov in ag.mcp_providers or []:
            mcp_id = mcp_by_provider.get(prov)
            if mcp_id:
                links.append(
                    {
                        "source": ag.id,
                        "target": mcp_id,
                        "kind": "mcp_access",
                        "label": f"conecta_{prov}",
                        "strength": 0.55,
                    }
                )

    memory_colors = {
        "supplier": "#fb923c",
        "sku": "#a78bfa",
        "alert": "#f43f5e",
        "channel": "#38bdf8",
        "preference": "#facc15",
        "fact": "#2dd4bf",
        "episode": "#94a3b8",
    }
    mem_ids = {m.id for m in memories}
    for mem in memories:
        nodes.append(
            {
                "id": mem.id,
                "kind": "memory",
                "memory_type": mem.node_type,
                "label": mem.label,
                "sublabel": f"Memória ({mem.node_type}) • por {mem.created_by_agent}",
                "color": memory_colors.get(mem.node_type, "#2dd4bf"),
                "radius": 8 + round(mem.importance * 5),
                "orbit": 2,
                "details": {
                    "node_type": mem.node_type,
                    "content": mem.content,
                    "created_by_agent": mem.created_by_agent,
                    "source_mcp": mem.source_mcp,
                    "importance": mem.importance,
                    "metadata": mem.metadata_json,
                    "created_at": mem.created_at.isoformat(),
                },
            }
        )
        creator_node_id = agent_by_name.get(mem.created_by_agent, brain_id)
        links.append(
            {
                "source": creator_node_id,
                "target": mem.id,
                "kind": "memory_trace",
                "label": "compartilha_memoria",
                "strength": 0.6,
            }
        )
        if mem.source_mcp and mem.source_mcp in mcp_by_provider:
            links.append(
                {
                    "source": mcp_by_provider[mem.source_mcp],
                    "target": mem.id,
                    "kind": "sensory_origin",
                    "label": f"origem_{mem.source_mcp}",
                    "strength": 0.5,
                }
            )

    for edge in mem_edges:
        if edge.source_node_id in mem_ids and edge.target_node_id in mem_ids:
            links.append(
                {
                    "source": edge.source_node_id,
                    "target": edge.target_node_id,
                    "kind": "memory_synapse",
                    "label": edge.relation,
                    "strength": edge.weight,
                }
            )

    for ds in data_sources:
        allowed_cnt = maps_count_by_ds.get(ds.id, 0)
        nodes.append(
            {
                "id": ds.id,
                "kind": "datasource",
                "status": ds.status,
                "label": ds.name,
                "sublabel": f"SQL ({ds.dialect}) • {allowed_cnt} tabela(s)",
                "color": "#0B3D2E" if ds.status == "connected" else "#D97706",
                "radius": 13,
                "orbit": 3,
                "details": {
                    "dialect": ds.dialect,
                    "host_display": ds.host_display,
                    "schema_name": ds.schema_name,
                    "status": ds.status,
                    "allowed_tables_count": allowed_cnt,
                    "business_rules": ds.business_rules,
                },
            }
        )
        links.append(
            {
                "source": ds.id,
                "target": brain_id,
                "kind": "datasource_bus",
                "label": "byodb_sql_guardrail",
                "strength": 0.7,
            }
        )

    return {
        "tenant_id": tenant_id,
        "tenant_name": tenant.name if tenant else tenant_id,
        "nodes": nodes,
        "links": links,
        "stats": {
            "agents": len(agents),
            "skills": len(skills),
            "memories": len(memories),
            "synapses": len(links),
            "mcps_active": sum(1 for m in mcps if m.status in ("connected", "simulated")) + len(data_sources),
        },
    }
