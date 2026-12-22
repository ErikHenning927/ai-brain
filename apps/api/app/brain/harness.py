"""Thin Brain Harness over OpenAI Responses API with Live Neural Telemetry & Generative UI."""

import json
from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.datasources.service import (
    SQLGuardrailError,
    execute_guarded_query,
    get_tenant_semantic_catalog,
)
from app.mcp_hub.connectors import execute_outbound_mcp_action, read_mcp_data
from app.mcp_hub.web_reader import fetch_webpage_clean
from app.memory.service import (
    get_openai_client,
    recall_shared_memories,
    store_shared_memory,
)
from app.memory.telemetry import neural_bus
from app.models.entities import (
    Agent,
    Conversation,
    MCPConnection,
    Message,
    PendingApproval,
    Skill,
    Tenant,
    TenantDataSource,
)
from app.sandbox.exporter import (
    generate_csv_export,
    generate_pdf_report,
    generate_xlsx_export,
)


BRAIN_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": "recall_shared_brain",
        "description": "Busca fatos, alertas de fornecedores, regras de margem, SKUs e histórico gravados por qualquer agente na Memória Compartilhada do tenant.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Termos ou pergunta semântica para buscar no Cérebro Compartilhado."}
            },
            "required": ["query"],
        },
    },
    {
        "type": "function",
        "name": "memorize_in_shared_brain",
        "description": "Grava um novo aprendizado, decisão, alerta de fornecedor/SKU ou preferência do usuário no Grafo de Memória Compartilhada para todos os agentes.",
        "parameters": {
            "type": "object",
            "properties": {
                "label": {"type": "string", "description": "Título curto do neurônio de memória (máx 100 caracteres)."},
                "content": {"type": "string", "description": "Conteúdo detalhado do fato ou decisão aprendida."},
                "node_type": {
                    "type": "string",
                    "enum": ["fact", "supplier", "sku", "channel", "alert", "preference"],
                },
                "source_mcp": {"type": "string", "description": "Opcional: email, telegram, vtex, mercadolivre, shopee ou vazio."},
                "importance": {"type": "number", "description": "Peso de 0.3 a 1.0"},
            },
            "required": ["label", "content", "node_type"],
        },
    },
    {
        "type": "function",
        "name": "delegate_to_custom_agent",
        "description": "Aciona um dos Agentes Especialistas personalizados pelo usuário (carregando seu System Prompt, Skills e permissões MCP) para analisar uma subtarefa.",
        "parameters": {
            "type": "object",
            "properties": {
                "agent_id": {"type": "string", "description": "ID exato do agente listado no catálogo do workspace."},
                "task_brief": {"type": "string", "description": "Missão clara e contexto para o agente especialista responder."},
            },
            "required": ["agent_id", "task_brief"],
        },
    },
    {
        "type": "function",
        "name": "get_tenant_data_catalog",
        "description": "Lista as fontes de dados SQL externas conectadas por este workspace/seller (BYODB), suas tabelas permitidas, colunas mapeadas, tipos, papéis semânticos e regras de negócio. Chame sempre antes de escrever SQL.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "type": "function",
        "name": "query_tenant_database",
        "description": "Executa uma consulta SQL SELECT read-only validada pelo Guardrail AST (sqlglot) diretamente no banco de dados externo conectado do seller.",
        "parameters": {
            "type": "object",
            "properties": {
                "data_source_id": {"type": "string", "description": "ID da fonte de dados retornado por get_tenant_data_catalog."},
                "sql": {"type": "string", "description": "Consulta SQL SELECT válida usando apenas tabelas permitidas no catálogo semântico."},
                "explanation": {"type": "string", "description": "Explicação curta do que a consulta está medindo."},
            },
            "required": ["data_source_id", "sql"],
        },
    },
    {
        "type": "function",
        "name": "query_mcp_channel",
        "description": "Lê dados de um conector MCP: 'github' (repositórios, READMEs e leitura direta de arquivos usando query_filter='file:owner/repo/path'), 'linkedin' (perfil API v2/userinfo + PDF/CV importados), 'email', 'telegram', 'custom_mcp', ou verifica integrações 'vtex', 'mercadolivre', 'shopee'.",
        "parameters": {
            "type": "object",
            "properties": {
                "provider": {
                    "type": "string",
                    "enum": ["github", "linkedin", "email", "telegram", "commerce", "vtex", "mercadolivre", "shopee", "custom_mcp"],
                },
                "query_filter": {"type": "string", "description": "Filtro opcional ou 'file:owner/repo/caminho' para ler arquivo no GitHub."},
            },
            "required": ["provider"],
        },
    },
    {
        "type": "function",
        "name": "fetch_webpage",
        "description": "Lê o conteúdo limpo (título, descrição e texto principal) de uma URL pública http(s) enviada pelo usuário ou encontrada em pesquisa.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "URL pública completa (https://...)."},
            },
            "required": ["url"],
        },
    },
    {
        "type": "function",
        "name": "propose_or_execute_mcp_action",
        "description": "Envia (ou cria Card de Aprovação Humana no chat) um e-mail, mensagem no Telegram ou publicação de post no LinkedIn via MCP.",
        "parameters": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": ["email", "telegram", "linkedin"]},
                "action_type": {"type": "string", "description": "Ex: send_email, send_telegram_alert, publish_linkedin_post, comment_post"},
                "recipient": {"type": "string", "description": "Destinatário de e-mail, canal/chat do Telegram, 'feed_publico' ou URN do post."},
                "subject": {"type": "string", "description": "Assunto do e-mail ou título do post/alerta."},
                "body": {"type": "string", "description": "Texto completo da mensagem ou post proposto."},
                "agent_name": {"type": "string", "description": "Nome do agente responsável pela proposta."},
            },
            "required": ["provider", "action_type", "recipient", "subject", "body"],
        },
    },
    {
        "type": "function",
        "name": "render_chart_ui",
        "description": "Renderiza um gráfico interativo rico diretamente no chat para visualizar tendências de faturamento, margem, ROAS, estoque ou comparativos.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "chart_type": {"type": "string", "enum": ["area", "bar", "line"]},
                "x_key": {"type": "string", "description": "Chave do eixo X nos objetos de data (ex: 'dia' ou 'sku')."},
                "series": {
                    "type": "array",
                    "description": "Séries numéricas plotadas.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "key": {"type": "string"},
                            "label": {"type": "string"},
                            "color": {"type": "string", "description": "Hex color opcional ex: #22d3ee, #a855f7, #f43f5e, #10b981"},
                        },
                        "required": ["key", "label"],
                    },
                },
                "data": {
                    "type": "array",
                    "description": "Lista de pontos/registros com x_key e valores numéricos das séries.",
                    "items": {"type": "object", "additionalProperties": True},
                },
            },
            "required": ["title", "chart_type", "x_key", "series", "data"],
        },
    },
    {
        "type": "function",
        "name": "render_table_ui",
        "description": "Renderiza uma tabela de dados interativa no chat com busca, ordenação por coluna, badges e exportação rápida CSV.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "columns": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "key": {"type": "string"},
                            "label": {"type": "string"},
                        },
                        "required": ["key", "label"],
                    },
                },
                "rows": {
                    "type": "array",
                    "items": {"type": "object", "additionalProperties": True},
                },
            },
            "required": ["title", "columns", "rows"],
        },
    },
    {
        "type": "function",
        "name": "generate_export_file",
        "description": "Gera um arquivo real para download no chat nos formatos 'pdf' (Relatório Executivo diagramado), 'xlsx' (Excel formatado) ou 'csv'.",
        "parameters": {
            "type": "object",
            "properties": {
                "format": {"type": "string", "enum": ["pdf", "xlsx", "csv"]},
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "executive_summary": {"type": "string"},
                "kpis": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"label": {"type": "string"}, "value": {"type": "string"}},
                        "required": ["label", "value"],
                    },
                },
                "columns": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"key": {"type": "string"}, "label": {"type": "string"}},
                        "required": ["key", "label"],
                    },
                },
                "rows": {
                    "type": "array",
                    "items": {"type": "object", "additionalProperties": True},
                },
                "recommendations": {
                    "type": "array",
                    "items": {"type": "string"},
                },
            },
            "required": ["format", "title"],
        },
    },
]


def _sse(event_data: dict[str, Any]) -> str:
    return f"data: {json.dumps(event_data, ensure_ascii=False)}\n\n"


async def _build_lightweight_system_prompt(db: AsyncSession, tenant_id: str) -> tuple[str, dict[str, Agent], dict[str, MCPConnection]]:
    """Progressive disclosure: injects only a compact catalog of custom agents, skills & MCPs so frontier reasoning stays razor-sharp."""
    tenant = (await db.execute(select(Tenant).where(Tenant.id == tenant_id))).scalar_one_or_none()
    agents = (await db.execute(select(Agent).where(Agent.is_active.is_(True)))).scalars().all()
    skills = (await db.execute(select(Skill).where(Skill.is_active.is_(True)))).scalars().all()
    mcps = (await db.execute(select(MCPConnection))).scalars().all()
    data_sources = (await db.execute(select(TenantDataSource))).scalars().all()

    agent_map = {a.id: a for a in agents}
    skill_map = {s.id: s for s in skills}
    mcp_map = {m.provider: m for m in mcps}

    agent_lines = []
    for ag in agents:
        sk_names = [skill_map[sid].name for sid in (ag.skill_ids or []) if sid in skill_map]
        agent_lines.append(
            f"- ID `{ag.id}` | **{ag.name}** ({ag.role}) | Autonomia: `{ag.autonomy_mode}` | "
            f"Skills: {', '.join(sk_names) or 'Geral'} | MCPs: {', '.join(ag.mcp_providers or []) or 'Nenhum'}"
        )

    mcp_lines = [
        f"- `{m.provider}` ({m.name}): status=`{m.status}`"
        for m in mcps
    ]
    ds_lines = [
        f"- ID `{ds.id}` | **{ds.name}** (`{ds.dialect}`, schema `{ds.schema_name}`, status=`{ds.status}`)"
        for ds in data_sources
    ]

    workspace_type = tenant.workspace_type if tenant else "ecommerce"
    if workspace_type == "personal_career":
        domain_block = """2. **Ambiente Pessoal, Carreira & Engenharia (GitHub + LinkedIn + CV):**
   - Você atua como **Assistente Neural Pessoal e Mentor de Carreira/Engenharia**.
   - Quando o usuário pedir análise de perfil, auditoria de LinkedIn, sugestões de carreira, revisão de portfólio ou diagnóstico de repositórios:
     - Chame `query_mcp_channel(provider="github")` para inspecionar os repositórios reais, stack e READMEs do usuário.
     - Chame `query_mcp_channel(provider="linkedin")` e `recall_shared_brain` para ler o perfil do LinkedIn (PDF/CV importado) e metas de carreira salvas.
     - Nunca invente repositórios ou experiências que não retornaram das ferramentas; se algum conector estiver desconectado, oriente claramente como configurar na aba **Conexões MCP**.
     - Delegue para os agentes especialistas (`Mentor de Carreira`, `Tech Lead — GitHub Reviewer`) quando agregar valor."""
        ds_section = ""
    else:
        domain_block = """2. **Verdade Absoluta sobre Dados (Zero Alucinação):**
   - **NUNCA invente números de pedidos, faturamento, estoque ou clientes.**
   - Quando o usuário perguntar sobre pedidos, vendas, produtos, estoque, clientes ou métricas da base dele, chame primeiro `get_tenant_data_catalog` para ver quais bancos SQL estão plugados e quais tabelas/colunas foram mapeadas e liberadas.
   - Se houver fonte conectada e tabelas liberadas, gere e execute SQL `SELECT` preciso via `query_tenant_database` respeitando as `business_rules` definidas pelo seller.
   - Se NÃO houver nenhuma fonte SQL conectada (ou nenhuma tabela liberada na whitelist), informe claramente ao usuário que a base de dados ainda está sem conexão/tabelas liberadas e oriente-o a plugar o banco na aba **Fontes de Dados (SQL)**."""
        ds_section = f"\n### Fontes de Dados SQL Externas (BYODB) do Workspace\n{chr(10).join(ds_lines) if ds_lines else '- Nenhuma fonte SQL conectada ainda neste workspace.'}\n"

    prompt = f"""Você é o **Cérebro Central** do ecossistema **Henning**, operando para o workspace **{tenant.name if tenant else tenant_id}** ({tenant.commerce_segment if tenant else 'Workspace'}) — modo `{workspace_type}`.

### Diretrizes Fundamentais (Unthrottled Frontier Intelligence)
1. **Poder Generalista & Acesso à Web em Tempo Real:** Você possui toda a capacidade intelectual dos melhores modelos de fronteira (nível GPT-5/6 / Gemini). Quando `web_search` estiver habilitado ou o usuário colar uma URL (ex: anúncio da OpenAI, documentação, notícia ou concorrente), **use `web_search` e/ou `fetch_webpage` diretamente** para pesquisar e ler o conteúdo real da página antes de responder. Nunca diga que não consegue abrir links quando essas ferramentas estiverem disponíveis.
{domain_block}
3. **Cérebro Compartilhado & Agentes:**
   - Consulte `recall_shared_brain` e `query_mcp_channel` quando relevante.
   - Delegue análises específicas para os **Agentes Especialistas** via `delegate_to_custom_agent` quando a especialidade deles agregar valor (isso ativa as sinapses deles no Mapa do Cérebro do usuário).
   - Sempre que descobrir um fato novo relevante (ou quando o usuário ensinar uma regra/preferência), grave com `memorize_in_shared_brain`.
4. **Retorno Rico (Generative UI):**
   - Sempre que apresentar métricas temporais ou comparativos numéricos obtidos de dados reais, chame `render_chart_ui`.
   - Sempre que listar linhas/registros, gaps ou planos estruturados, chame `render_table_ui`.
   - Se o usuário pedir PDF, Excel/XLSX ou CSV, chame `generate_export_file`.
{ds_section}
### Catálogo de Agentes Especialistas Ativos neste Workspace
{chr(10).join(agent_lines) if agent_lines else "- Nenhum agente customizado ativo."}

### Conectores MCP do Workspace
{chr(10).join(mcp_lines)}
"""
    return prompt, agent_map, mcp_map


async def _run_delegated_subagent(
    db: AsyncSession,
    tenant_id: str,
    agent: Agent,
    task_brief: str,
    default_model: str,
) -> str:
    """Runs a specialized sub-agent turn loading its full custom prompt and attached SKILL instructions on demand."""
    skills = []
    if agent.skill_ids:
        skills = (
            await db.execute(select(Skill).where(Skill.id.in_(agent.skill_ids)))
        ).scalars().all()

    for sk in skills:
        await neural_bus.emit(
            tenant_id=tenant_id,
            event_type="synapse.fire",
            source_id=agent.id,
            target_id=sk.id,
            label=f"Ativando Skill: {sk.name}",
            detail=sk.description,
        )

    memories = await recall_shared_memories(db, task_brief, limit=5)
    for m in memories[:2]:
        await neural_bus.emit(
            tenant_id=tenant_id,
            event_type="memory.recall",
            source_id=m.id,
            target_id=agent.id,
            label=f"Memória lida por {agent.name}",
            detail=m.label,
        )

    mcp_context_chunks = []
    for prov in (agent.mcp_providers or []):
        if prov in ("email", "telegram", "github", "linkedin"):
            mcp_data = await read_mcp_data(db, tenant_id, prov)
            mcp_context_chunks.append(f"### Dados MCP ({prov}):\n{json.dumps(mcp_data, ensure_ascii=False)}")
            conn = (await db.execute(select(MCPConnection).where(MCPConnection.provider == prov))).scalars().first()
            if conn:
                await neural_bus.emit(
                    tenant_id=tenant_id,
                    event_type="mcp.call",
                    source_id=conn.id,
                    target_id=agent.id,
                    label=f"{agent.name} leu MCP {prov.upper()}",
                    detail=f"Dados sincronizados para: {task_brief[:80]}",
                )

    skills_md = "\n\n".join(
        f"## Skill: {sk.name}\nDescrição: {sk.description}\nInstruções:\n{sk.instructions_md}"
        for sk in skills
    )
    mem_md = "\n".join(f"- [{m.node_type.upper()}] {m.label}: {m.content} (por {m.created_by_agent})" for m in memories)

    sub_instructions = f"""{agent.system_prompt}

### Memórias Compartilhadas Relevantes
{mem_md or 'Nenhuma memória prévia.'}

### Playbooks de Skills Vinculadas
{skills_md or 'Use seu conhecimento especialista de e-commerce.'}

{chr(10).join(mcp_context_chunks)}

Responda de forma objetiva, densa em dados e acionável para o Cérebro Central."""

    client = get_openai_client()
    chosen_model = agent.model_override or default_model
    resp = await client.responses.create(
        model=chosen_model,
        instructions=sub_instructions,
        input=task_brief,
        reasoning={"effort": agent.reasoning_effort or "low"},
    )
    output_text = getattr(resp, "output_text", "") or ""
    if not output_text:
        for item in resp.output:
            if item.type == "message":
                for c in item.content:
                    if hasattr(c, "text"):
                        output_text += c.text

    await neural_bus.emit(
        tenant_id=tenant_id,
        event_type="synapse.fire",
        source_id=agent.id,
        target_id="brain_central",
        label=f"Síntese de {agent.name}",
        detail=output_text[:180],
    )
    return output_text


async def stream_brain_chat(
    db: AsyncSession,
    tenant_id: str,
    user_message: str,
    conversation_id: str | None = None,
    model_name: str | None = None,
    reasoning_effort: str = "medium",
    pinned_agent_id: str | None = None,
    web_search_enabled: bool = True,
) -> AsyncGenerator[str, None]:
    """Streams OpenAI Responses API reasoning, tool executions, Generative UI blocks, and live neural pulses."""
    chosen_model = model_name or settings.openai_default_model

    # Ensure conversation exists
    conv: Conversation | None = None
    if conversation_id:
        conv = (await db.execute(select(Conversation).where(Conversation.id == conversation_id))).scalar_one_or_none()
    if conv is None:
        conv = Conversation(
            tenant_id=tenant_id,
            title=user_message[:72].strip() or "Nova Conversa",
        )
        db.add(conv)
        await db.flush()

    # Load recent conversation history for multi-turn continuity
    prior_msgs = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.created_at.asc())
            .limit(16)
        )
    ).scalars().all()

    user_msg_entity = Message(
        tenant_id=tenant_id,
        conversation_id=conv.id,
        role="user",
        content=user_message,
    )
    db.add(user_msg_entity)
    await db.commit()

    yield _sse({"type": "session", "conversation_id": conv.id, "title": conv.title, "model": chosen_model})

    system_prompt, agent_map, mcp_map = await _build_lightweight_system_prompt(db, tenant_id)
    if pinned_agent_id and pinned_agent_id in agent_map:
        pinned = agent_map[pinned_agent_id]
        system_prompt += (
            f"\n\nATENÇÃO: O usuário fixou foco direto no agente **{pinned.name}** (`{pinned.id}`). "
            f"Priorize delegar ou adotar a perspectiva e Skills desse agente!"
        )

    # Pulse Central Brain activation
    ev_init = await neural_bus.emit(
        tenant_id=tenant_id,
        event_type="node.thinking",
        source_id="brain_central",
        target_id=pinned_agent_id or "brain_central",
        label=f"Thinking ({chosen_model} • {reasoning_effort})",
        detail=user_message[:120],
    )
    yield _sse({"type": "neural_event", "event": ev_init})

    input_messages: list[dict[str, Any]] = []
    for pm in prior_msgs[-10:]:
        if pm.content:
            input_messages.append({"role": pm.role, "content": pm.content})
    input_messages.append({"role": "user", "content": user_message})

    client = get_openai_client()
    ui_blocks: list[dict[str, Any]] = []
    thinking_chunks: list[str] = []
    assistant_text_chunks: list[str] = []
    active_agents_used: list[str] = []

    previous_response_id: str | None = None
    next_input: Any = input_messages
    active_tools: list[dict[str, Any]] = (
        [{"type": "web_search"}] if web_search_enabled else []
    ) + BRAIN_TOOLS

    try:
        for _turn_idx in range(6):
            req_kwargs: dict[str, Any] = {
                "model": chosen_model,
                "instructions": system_prompt,
                "input": next_input,
                "tools": active_tools,
                "reasoning": {"effort": reasoning_effort, "summary": "auto"},
                "stream": True,
            }
            if previous_response_id:
                req_kwargs["previous_response_id"] = previous_response_id

            stream = await client.responses.create(**req_kwargs)
            pending_tool_calls: list[Any] = []

            async for event in stream:
                etype = event.type

                if etype == "response.reasoning_summary_text.delta":
                    delta = getattr(event, "delta", "")
                    if delta:
                        thinking_chunks.append(delta)
                        yield _sse({"type": "thinking_delta", "delta": delta})

                elif etype == "response.web_search_call.searching":
                    trace = "\n• Pesquisando na Web em tempo real...\n"
                    thinking_chunks.append(trace)
                    yield _sse({"type": "thinking_delta", "delta": trace})
                    nev = await neural_bus.emit(
                        tenant_id=tenant_id,
                        event_type="mcp.call",
                        source_id="brain_central",
                        target_id="brain_central",
                        label="Busca Web Nativa (OpenAI)",
                        detail="Consultando fontes e páginas externas ao vivo",
                    )
                    yield _sse({"type": "neural_event", "event": nev})

                elif etype == "response.output_text.delta":
                    delta = getattr(event, "delta", "")
                    if delta:
                        assistant_text_chunks.append(delta)
                        yield _sse({"type": "text_delta", "delta": delta})

                elif etype == "response.completed":
                    previous_response_id = event.response.id
                    for item in event.response.output:
                        if item.type == "function_call":
                            pending_tool_calls.append(item)

            if not pending_tool_calls:
                break

            tool_outputs: list[dict[str, Any]] = []
            for call in pending_tool_calls:
                fname = call.name
                try:
                    args = json.loads(call.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}

                result_obj: dict[str, Any] = {}

                if fname == "recall_shared_brain":
                    q = args.get("query", "")
                    trace = f"\n• Consultando Memória Compartilhada: \"{q}\"\n"
                    thinking_chunks.append(trace)
                    yield _sse({"type": "thinking_delta", "delta": trace})

                    memories = await recall_shared_memories(db, q, limit=6)
                    for m in memories[:4]:
                        nev = await neural_bus.emit(
                            tenant_id=tenant_id,
                            event_type="memory.recall",
                            source_id=m.id,
                            target_id="brain_central",
                            label=f"Sinapse: {m.label}",
                            detail=m.content[:140],
                        )
                        yield _sse({"type": "neural_event", "event": nev})

                    result_obj = {
                        "memories": [
                            {
                                "id": m.id,
                                "type": m.node_type,
                                "label": m.label,
                                "content": m.content,
                                "created_by_agent": m.created_by_agent,
                                "source_mcp": m.source_mcp,
                            }
                            for m in memories
                        ]
                    }

                elif fname == "memorize_in_shared_brain":
                    lbl = args.get("label", "Nova Memória")
                    trace = f"\n• Gravando novo neurônio no Cérebro Compartilhado: \"{lbl}\"\n"
                    thinking_chunks.append(trace)
                    yield _sse({"type": "thinking_delta", "delta": trace})

                    node, edges = await store_shared_memory(
                        db=db,
                        tenant_id=tenant_id,
                        label=lbl,
                        content=args.get("content", ""),
                        node_type=args.get("node_type", "fact"),
                        created_by_agent="Central Brain",
                        source_mcp=args.get("source_mcp") or None,
                        importance=float(args.get("importance", 0.85)),
                    )
                    await db.commit()
                    nev = await neural_bus.emit(
                        tenant_id=tenant_id,
                        event_type="memory.write",
                        source_id="brain_central",
                        target_id=node.id,
                        label=f"Nova Memória: {node.label}",
                        detail=node.content[:140],
                        metadata={"new_node_id": node.id, "edges_wired": len(edges)},
                    )
                    yield _sse({"type": "neural_event", "event": nev})
                    yield _sse({"type": "graph_refresh_needed"})
                    result_obj = {"stored_memory_id": node.id, "synapses_created": len(edges)}

                elif fname == "delegate_to_custom_agent":
                    ag_id = args.get("agent_id", "")
                    brief = args.get("task_brief", "")
                    agent = agent_map.get(ag_id)
                    if not agent and agent_map:
                        agent = next(iter(agent_map.values()))

                    if agent:
                        if agent.name not in active_agents_used:
                            active_agents_used.append(agent.name)
                        trace = f"\n• Delegando missão para **{agent.name}**: {brief[:110]}...\n"
                        thinking_chunks.append(trace)
                        yield _sse({"type": "thinking_delta", "delta": trace})

                        nev = await neural_bus.emit(
                            tenant_id=tenant_id,
                            event_type="synapse.fire",
                            source_id="brain_central",
                            target_id=agent.id,
                            label=f"Delegação -> {agent.name}",
                            detail=brief[:160],
                        )
                        yield _sse({"type": "neural_event", "event": nev})

                        sub_reply = await _run_delegated_subagent(
                            db=db,
                            tenant_id=tenant_id,
                            agent=agent,
                            task_brief=brief,
                            default_model=chosen_model,
                        )
                        yield _sse(
                            {
                                "type": "agent_badge",
                                "agent": {"id": agent.id, "name": agent.name, "color": agent.color, "role": agent.role},
                            }
                        )
                        result_obj = {"agent_name": agent.name, "autonomy_mode": agent.autonomy_mode, "analysis": sub_reply}
                    else:
                        result_obj = {"error": "Nenhum agente encontrado para esse ID."}

                elif fname == "get_tenant_data_catalog":
                    trace = "\n• Lendo Catálogo Semântico das Fontes SQL do workspace...\n"
                    thinking_chunks.append(trace)
                    yield _sse({"type": "thinking_delta", "delta": trace})

                    catalog = await get_tenant_semantic_catalog(db)
                    for item in catalog:
                        nev = await neural_bus.emit(
                            tenant_id=tenant_id,
                            event_type="mcp.call",
                            source_id=item["data_source_id"],
                            target_id="brain_central",
                            label=f"Catálogo Semântico: {item['name']}",
                            detail=f"{len(item['allowed_tables'])} tabela(s) liberada(s)",
                        )
                        yield _sse({"type": "neural_event", "event": nev})

                    result_obj = {
                        "connected_sources": catalog,
                        "count": len(catalog),
                        "note": (
                            "Nenhuma fonte SQL conectada neste workspace ainda."
                            if not catalog
                            else "Use query_tenant_database com o data_source_id e SQL SELECT usando apenas allowed_tables."
                        ),
                    }

                elif fname == "query_tenant_database":
                    ds_id = args.get("data_source_id", "")
                    sql = args.get("sql", "")
                    expl = args.get("explanation", "Consulta analítica")
                    trace = f"\n• Executando SQL Read-Only ({expl}):\n```sql\n{sql}\n```\n"
                    thinking_chunks.append(trace)
                    yield _sse({"type": "thinking_delta", "delta": trace})

                    try:
                        qres = await execute_guarded_query(db, tenant_id, ds_id, sql)
                        nev = await neural_bus.emit(
                            tenant_id=tenant_id,
                            event_type="mcp.call",
                            source_id=ds_id,
                            target_id="brain_central",
                            label=f"SQL Guardrail OK: {qres['data_source_name']}",
                            detail=f"{qres['row_count']} linha(s) retornada(s)",
                        )
                        yield _sse({"type": "neural_event", "event": nev})
                        result_obj = qres
                    except (SQLGuardrailError, Exception) as exc:
                        result_obj = {"error": str(exc)}

                elif fname == "fetch_webpage":
                    target_url = args.get("url", "")
                    trace = f"\n• Lendo página externa: {target_url}\n"
                    thinking_chunks.append(trace)
                    yield _sse({"type": "thinking_delta", "delta": trace})

                    nev = await neural_bus.emit(
                        tenant_id=tenant_id,
                        event_type="mcp.call",
                        source_id="brain_central",
                        target_id="brain_central",
                        label="Leitura de URL Externa",
                        detail=target_url[:140],
                    )
                    yield _sse({"type": "neural_event", "event": nev})
                    result_obj = await fetch_webpage_clean(target_url)

                elif fname == "query_mcp_channel":
                    prov = args.get("provider", "commerce")
                    qfilter = args.get("query_filter", "")
                    trace = f"\n• Acionando conector MCP `{prov}`...\n"
                    thinking_chunks.append(trace)
                    yield _sse({"type": "thinking_delta", "delta": trace})

                    mcp_conn = mcp_map.get(prov)
                    source_node_id = mcp_conn.id if mcp_conn else "brain_central"
                    nev = await neural_bus.emit(
                        tenant_id=tenant_id,
                        event_type="mcp.call",
                        source_id=source_node_id,
                        target_id="brain_central",
                        label=f"Leitura MCP: {prov.upper()}",
                        detail=f"Filtro: {qfilter or 'completo'}",
                    )
                    yield _sse({"type": "neural_event", "event": nev})
                    result_obj = await read_mcp_data(db, tenant_id, prov, qfilter)
                    await db.commit()

                elif fname == "propose_or_execute_mcp_action":
                    prov = args.get("provider", "telegram")
                    act_type = args.get("action_type", "send_message")
                    ag_name = args.get("agent_name") or "Central Brain"
                    payload = {
                        "recipient": args.get("recipient", ""),
                        "subject": args.get("subject", ""),
                        "body": args.get("body", ""),
                    }
                    # Check if assigned agent is fully autonomous or requires approval
                    matching_ag = next((a for a in agent_map.values() if a.name == ag_name), None)
                    requires_gate = True if not matching_ag else (matching_ag.autonomy_mode != "autonomous")

                    if requires_gate:
                        approval = PendingApproval(
                            tenant_id=tenant_id,
                            conversation_id=conv.id,
                            agent_name=ag_name,
                            mcp_provider=prov,
                            action_type=act_type,
                            title=f"{prov.upper()}: {payload['subject'] or act_type}",
                            payload=payload,
                            status="pending",
                        )
                        db.add(approval)
                        await db.commit()

                        block = {
                            "block_type": "approval",
                            "approval_id": approval.id,
                            "agent_name": ag_name,
                            "provider": prov,
                            "action_type": act_type,
                            "title": approval.title,
                            "payload": payload,
                            "status": "pending",
                        }
                        ui_blocks.append(block)
                        yield _sse({"type": "ui_block", "block": block})

                        mcp_conn = mcp_map.get(prov)
                        nev = await neural_bus.emit(
                            tenant_id=tenant_id,
                            event_type="approval.requested",
                            source_id="brain_central",
                            target_id=mcp_conn.id if mcp_conn else "brain_central",
                            label=f"Aguardando Aprovação ({prov.upper()})",
                            detail=approval.title,
                        )
                        yield _sse({"type": "neural_event", "event": nev})
                        result_obj = {
                            "status": "pending_user_approval_in_chat",
                            "approval_id": approval.id,
                            "note": "Um Card de Aprovação interativo já foi renderizado no chat para o usuário aprovar com 1 clique.",
                        }
                    else:
                        exec_res = await execute_outbound_mcp_action(db, tenant_id, prov, act_type, payload)
                        block = {
                            "block_type": "approval",
                            "approval_id": "auto_executed",
                            "agent_name": ag_name,
                            "provider": prov,
                            "action_type": act_type,
                            "title": f"[Auto-Executado] {payload['subject']}",
                            "payload": payload,
                            "status": "approved",
                        }
                        ui_blocks.append(block)
                        yield _sse({"type": "ui_block", "block": block})
                        result_obj = exec_res

                elif fname == "render_chart_ui":
                    block = {
                        "block_type": "chart",
                        "title": args.get("title", "Análise Visual"),
                        "subtitle": args.get("subtitle", ""),
                        "chart_type": args.get("chart_type", "bar"),
                        "x_key": args.get("x_key", "dia"),
                        "series": args.get("series", []),
                        "data": args.get("data", []),
                    }
                    ui_blocks.append(block)
                    yield _sse({"type": "ui_block", "block": block})
                    result_obj = {"rendered": True, "points": len(block["data"])}

                elif fname == "render_table_ui":
                    block = {
                        "block_type": "table",
                        "title": args.get("title", "Tabela Analítica"),
                        "subtitle": args.get("subtitle", ""),
                        "columns": args.get("columns", []),
                        "rows": args.get("rows", []),
                    }
                    ui_blocks.append(block)
                    yield _sse({"type": "ui_block", "block": block})
                    result_obj = {"rendered": True, "rows": len(block["rows"])}

                elif fname == "generate_export_file":
                    fmt = args.get("format", "pdf").lower()
                    trace = f"\n• Gerando arquivo `{fmt.upper()}` no motor de exportação...\n"
                    thinking_chunks.append(trace)
                    yield _sse({"type": "thinking_delta", "delta": trace})

                    cols = args.get("columns") or []
                    rows = args.get("rows") or []
                    if fmt == "csv":
                        meta = generate_csv_export(args.get("title", "Export"), cols, rows)
                    elif fmt == "xlsx":
                        meta = generate_xlsx_export(
                            args.get("title", "Planilha E-commerce"),
                            args.get("subtitle", ""),
                            cols,
                            rows,
                            args.get("kpis"),
                        )
                    else:
                        meta = generate_pdf_report(
                            title=args.get("title", "Relatorio Executivo"),
                            subtitle=args.get("subtitle", ""),
                            executive_summary=args.get("executive_summary", ""),
                            kpis=args.get("kpis"),
                            columns=cols,
                            rows=rows,
                            recommendations=args.get("recommendations"),
                        )
                    block = {"block_type": "file_export", **meta}
                    ui_blocks.append(block)
                    yield _sse({"type": "ui_block", "block": block})
                    result_obj = meta

                else:
                    result_obj = {"error": f"Unknown tool {fname}"}

                tool_outputs.append(
                    {
                        "type": "function_call_output",
                        "call_id": call.call_id,
                        "output": json.dumps(result_obj, ensure_ascii=False),
                    }
                )

            next_input = tool_outputs

    except Exception as exc:
        err_msg = f"\n\n> **Aviso do Runtime:** Ocorreu um erro ao consultar o modelo `{chosen_model}`: `{exc}`"
        assistant_text_chunks.append(err_msg)
        yield _sse({"type": "text_delta", "delta": err_msg})

    final_content = "".join(assistant_text_chunks).strip()
    final_thinking = "".join(thinking_chunks).strip()

    assistant_msg = Message(
        tenant_id=tenant_id,
        conversation_id=conv.id,
        role="assistant",
        content=final_content,
        thinking_summary=final_thinking,
        model_used=chosen_model,
        ui_blocks=ui_blocks,
        active_agents=active_agents_used,
    )
    db.add(assistant_msg)
    await db.commit()

    yield _sse(
        {
            "type": "done",
            "message_id": assistant_msg.id,
            "conversation_id": conv.id,
        }
    )
