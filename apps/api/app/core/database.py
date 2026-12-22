from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Header, HTTPException
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.core.security import encrypt_tenant_secrets
from app.models.entities import (
    Agent,
    Base,
    MCPConnection,
    MemoryEdge,
    MemoryNode,
    SemanticTableMapping,
    Skill,
    Tenant,
    TenantDataSource,
)

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

RLS_TABLES = [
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
]


@asynccontextmanager
async def tenant_session(tenant_id: str) -> AsyncGenerator[AsyncSession, None]:
    """Opens an AsyncSession locked to tenant_id via PostgreSQL Row-Level Security (NOBYPASSRLS role)."""
    async with AsyncSessionLocal() as session:
        await session.execute(text("SET ROLE henning_rls_app"))
        await session.execute(
            text("SELECT set_config('app.current_tenant_id', :tid, false)"),
            {"tid": tenant_id},
        )
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            try:
                await session.execute(text("RESET ROLE"))
                await session.execute(text("SELECT set_config('app.current_tenant_id', '', false)"))
                await session.commit()
            except Exception:
                pass


async def get_tenant_id(x_tenant_id: str = Header(default="tnt_aurora")) -> str:
    if not x_tenant_id or len(x_tenant_id) > 64:
        raise HTTPException(status_code=400, detail="Invalid X-Tenant-ID header")
    return x_tenant_id


async def get_db(x_tenant_id: str = Header(default="tnt_aurora")) -> AsyncGenerator[AsyncSession, None]:
    async with tenant_session(x_tenant_id) as session:
        yield session


async def init_db() -> None:
    """Initializes pgvector, schema, NOBYPASSRLS runtime role, engine-enforced RLS policies, and seed."""
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text(
                "ALTER TABLE tenants ADD COLUMN IF NOT EXISTS workspace_type VARCHAR(40) NOT NULL DEFAULT 'ecommerce'"
            )
        )

        await conn.execute(
            text(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'henning_rls_app') THEN
                        CREATE ROLE henning_rls_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
                    END IF;
                END
                $$;
                GRANT USAGE ON SCHEMA public TO henning_rls_app;
                GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO henning_rls_app;
                GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO henning_rls_app;
                """
            )
        )

        for tbl in RLS_TABLES:
            await conn.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY"))
            await conn.execute(text(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY"))
            await conn.execute(text(f"DROP POLICY IF EXISTS tenant_isolation_policy ON {tbl}"))
            await conn.execute(
                text(
                    f"""
                    CREATE POLICY tenant_isolation_policy ON {tbl}
                    USING (
                        tenant_id = current_setting('app.current_tenant_id', true)
                        OR current_setting('app.current_tenant_id', true) = '__system_seed__'
                    )
                    WITH CHECK (
                        tenant_id = current_setting('app.current_tenant_id', true)
                        OR current_setting('app.current_tenant_id', true) = '__system_seed__'
                    )
                    """
                )
            )

    await _seed_initial_tenants()
    await _ensure_career_workspace_seed()


async def _seed_initial_tenants() -> None:
    async with tenant_session("__system_seed__") as session:
        existing = (await session.execute(select(Tenant))).scalars().all()
        if existing:
            return

        # Tenant 1: Aurora Brands (D2C + Marketplaces Fashion & Home)
        t1 = Tenant(
            id="tnt_aurora",
            name="Aurora Commerce Group",
            slug="aurora-commerce",
            plan="enterprise",
            commerce_segment="Moda, Casa & Wellness (Omnichannel)",
            default_model=settings.openai_default_model,
        )
        # Tenant 2: VoltTech Brasil (Eletrônicos & Gamer — prova real de isolamento Multi-Tenant)
        t2 = Tenant(
            id="tnt_volttech",
            name="VoltTech Eletrônicos",
            slug="volttech-br",
            plan="scale",
            commerce_segment="Hardware, Áudio & Periféricos",
            default_model=settings.openai_default_model,
        )
        session.add_all([t1, t2])
        await session.flush()

        # Skills for Aurora
        sk_margin = Skill(
            id="skl_aurora_margin",
            tenant_id=t1.id,
            name="Auditoria de Margem & Curva ABC",
            slug="auditoria-margem-abc",
            category="financas",
            description="Cruza custo de reposição, frete médio, comissão de marketplace e ROAS para detectar erosão de margem líquida por SKU.",
            instructions_md=(
                "1. Consulte a memória compartilhada por alertas recentes de fornecedores, frete ou câmbio.\n"
                "2. Decomponha a margem de contribuição (Preço - Impostos - Comissão Canal - Frete - CMV - CPA Ads).\n"
                "3. Gere um gráfico comparativo e uma tabela acionável dos SKUs críticos com recomendação clara de reajuste ou pausa de mídia."
            ),
            output_format="chart_and_table",
            is_builtin=True,
        )
        sk_supplier = Skill(
            id="skl_aurora_supplier",
            tenant_id=t1.id,
            name="Triagem de Fornecedores (Email & Telegram)",
            slug="triagem-fornecedores-comms",
            category="operacoes",
            description="Monitora e-mails e mensagens do Telegram de fornecedores/transportadoras, grava impactos no Cérebro Compartilhado e prepara respostas.",
            instructions_md=(
                "1. Leia os e-mails e alertas do Telegram via MCP.\n"
                "2. Se identificar atraso de lote, ruptura ou reajuste de tabela, grave imediatamente um nó no Grafo de Memória vinculado aos SKUs afetados.\n"
                "3. Prepare rascunho objetivo de negociação ou aviso operacional respeitando o modo de aprovação."
            ),
            output_format="rich_chat",
            is_builtin=True,
        )
        sk_exec_pdf = Skill(
            id="skl_aurora_report",
            tenant_id=t1.id,
            name="Fechamento Executivo Multicanal (PDF/XLSX)",
            slug="fechamento-executivo-pdf",
            category="relatorios",
            description="Consolida KPIs de faturamento, margem, estoque e SLA dos canais e exporta relatório executivo em PDF ou planilha XLSX.",
            instructions_md=(
                "1. Estruture os principais KPIs do período com variação percentual.\n"
                "2. Renderize gráfico de tendência e acione o gerador de PDF ou XLSX quando solicitado pelo usuário."
            ),
            output_format="pdf_export",
            is_builtin=True,
        )
        session.add_all([sk_margin, sk_supplier, sk_exec_pdf])

        # Agents for Aurora
        ag_ops = Agent(
            id="agt_aurora_ops",
            tenant_id=t1.id,
            name="Atlas — Supply & Operações",
            role="Especialista em Compras, Fornecedores, Estoque e Logística",
            color="#10b981",
            icon="truck",
            system_prompt=(
                "Você é Atlas, responsável por Supply Chain, SLAs logísticos e relacionamento com fornecedores da Aurora Commerce. "
                "Sempre verifique e-mails e Telegram antes de recomendar compras e registre riscos de ruptura na Memória Compartilhada."
            ),
            reasoning_effort="medium",
            autonomy_mode="require_approval",
            skill_ids=[sk_supplier.id],
            mcp_providers=["email", "telegram"],
        )
        ag_margin = Agent(
            id="agt_aurora_pricing",
            tenant_id=t1.id,
            name="Vega — Pricing, Margem & Growth",
            role="Estrategista de Precificação, ROAS, BuyBox e Margem Líquida",
            color="#8b5cf6",
            icon="trending-up",
            system_prompt=(
                "Você é Vega, especialista em rentabilidade de e-commerce, elasticidade de preço, taxas de marketplace e eficiência de tráfego pago. "
                "Cruze memórias operacionais gravadas pelo Atlas com dados financeiros e entregue análises visuais precisas."
            ),
            reasoning_effort="high",
            autonomy_mode="require_approval",
            skill_ids=[sk_margin.id, sk_exec_pdf.id],
            mcp_providers=["telegram", "vtex", "mercadolivre", "shopee"],
        )
        ag_cx = Agent(
            id="agt_aurora_cx",
            tenant_id=t1.id,
            name="Lyra — Reputação & CX VIP",
            role="Guardiã de SLA de Atendimento, Reputação em Marketplaces e Retenção",
            color="#f59e0b",
            icon="sparkles",
            system_prompt=(
                "Você é Lyra, focada em experiência pós-venda, prevenção de mediações/reclamações e retenção de clientes VIP."
            ),
            reasoning_effort="medium",
            autonomy_mode="autonomous",
            skill_ids=[sk_supplier.id],
            mcp_providers=["email", "telegram"],
        )
        session.add_all([ag_ops, ag_margin, ag_cx])

        # MCP Connections for Aurora (Email + Telegram active in simulation/ready for live credentials + VTEX/Meli/Shopee roadmap slots)
        mcps_aurora = [
            MCPConnection(
                id="mcp_aurora_email",
                tenant_id=t1.id,
                provider="email",
                name="Email Corporativo (Gmail / IMAP)",
                category="communication",
                status="simulated",
                config_public={"account": "ops@auroracommerce.com.br", "imap_host": "imap.gmail.com", "sync_window": "7d"},
                capabilities=["search_emails", "read_thread", "draft_or_send_email"],
            ),
            MCPConnection(
                id="mcp_aurora_telegram",
                tenant_id=t1.id,
                provider="telegram",
                name="Telegram Ops & War-Room Bot",
                category="communication",
                status="simulated",
                config_public={"bot_username": "@AuroraOpsBrainBot", "default_channel": "War-Room E-commerce"},
                capabilities=["read_recent_messages", "send_telegram_message", "send_kpi_alert"],
            ),
            MCPConnection(
                id="mcp_aurora_custom",
                tenant_id=t1.id,
                provider="custom_mcp",
                name="Custom MCP Server (SSE / HTTP)",
                category="custom",
                status="disconnected",
                config_public={"endpoint_url": "", "transport": "streamable_http"},
                capabilities=["discover_tools", "invoke_remote_tool"],
            ),
            MCPConnection(
                id="mcp_aurora_vtex",
                tenant_id=t1.id,
                provider="vtex",
                name="VTEX Commerce (OMS & Catálogo)",
                category="ecommerce",
                status="roadmap",
                config_public={"account_name": "aurorastore", "environment": "vtexcommercestable"},
                capabilities=["orders_feed", "sku_inventory", "pricing_hub", "promotions"],
            ),
            MCPConnection(
                id="mcp_aurora_meli",
                tenant_id=t1.id,
                provider="mercadolivre",
                name="Mercado Livre (Full & Reputação)",
                category="marketplace",
                status="roadmap",
                config_public={"seller_level": "MercadoLíder Platinum", "fulfillment": "Mercado Envios Full"},
                capabilities=["orders_and_fees", "questions_sla", "reputation_monitor", "mercado_ads"],
            ),
            MCPConnection(
                id="mcp_aurora_shopee",
                tenant_id=t1.id,
                provider="shopee",
                name="Shopee Oficial (Mall & Ads)",
                category="marketplace",
                status="roadmap",
                config_public={"shop_region": "BR", "official_store": True},
                capabilities=["orders_sync", "flash_deals", "shopee_ads", "chat_sla"],
            ),
        ]
        session.add_all(mcps_aurora)

        # Shared Memory Graph Nodes & Synaptic Edges for Aurora
        m1 = MemoryNode(
            id="mem_aurora_1",
            tenant_id=t1.id,
            node_type="supplier",
            label="Têxtil Vale Sul (+14% custo algodão)",
            content="Fornecedor Têxtil Vale Sul notificou por e-mail reajuste de +14% no lote de Abril e atraso de 5 dias na entrega dos kits Cama Queen 400 Fios (SKU-CQ400 e SKU-KL600).",
            created_by_agent="Atlas — Supply & Operações",
            source_mcp="email",
            importance=0.95,
            metadata_json={"affected_skus": ["SKU-CQ400", "SKU-KL600"], "cost_delta_pct": 14.0},
        )
        m2 = MemoryNode(
            id="mem_aurora_2",
            tenant_id=t1.id,
            node_type="sku",
            label="SKU-CQ400 Jogo Queen 400 Fios (Curva A)",
            content="SKU-CQ400 representa 22% do faturamento mensal (R$ 184.000/mês), preço atual R$ 389,90, CMV antigo R$ 142,00 (novo R$ 161,88), estoque atual para apenas 8 dias de cobertura.",
            created_by_agent="Vega — Pricing, Margem & Growth",
            source_mcp="vtex",
            importance=0.92,
            metadata_json={"revenue_monthly": 184000, "price": 389.90, "stock_days": 8},
        )
        m3 = MemoryNode(
            id="mem_aurora_3",
            tenant_id=t1.id,
            node_type="alert",
            label="Frete Sul/Sudeste +11% (Telegram Logística)",
            content="Alerta no grupo Telegram War-Room: transportadora JadExpress aumentou tabela emergencial em 11% nas faixas acima de 3kg, comprimindo em -2,8 p.p. a margem líquida de enxovais pesados.",
            created_by_agent="Atlas — Supply & Operações",
            source_mcp="telegram",
            importance=0.88,
            metadata_json={"carrier": "JadExpress", "margin_impact_pp": -2.8},
        )
        m4 = MemoryNode(
            id="mem_aurora_4",
            tenant_id=t1.id,
            node_type="channel",
            label="Meta Ads Escala Outono (ROAS 3.1x -> 2.3x)",
            content="Campanha Advantage+ de Outono está acelerando vendas do SKU-CQ400 com CPA subindo 26% (ROAS caiu de 3.1x para 2.3x), risco alto de queimar os 8 dias restantes de estoque com margem espremida.",
            created_by_agent="Vega — Pricing, Margem & Growth",
            source_mcp=None,
            importance=0.90,
            metadata_json={"roas_prev": 3.1, "roas_curr": 2.3},
        )
        m5 = MemoryNode(
            id="mem_aurora_5",
            tenant_id=t1.id,
            node_type="preference",
            label="Regra Diretoria: Piso de Margem Líquida 18%",
            content="Política financeira definida pelo fundador: nenhum SKU Curva A pode operar abaixo de 18% de margem de contribuição líquida pós-frete e mídia sem aprovação explícita.",
            created_by_agent="Central Brain",
            source_mcp=None,
            importance=0.98,
            metadata_json={"min_net_margin_pct": 18.0},
        )
        session.add_all([m1, m2, m3, m4, m5])
        await session.flush()

        session.add_all(
            [
                MemoryEdge(tenant_id=t1.id, source_node_id=m1.id, target_node_id=m2.id, relation="eleva_cmv_e_atrasa", weight=0.95),
                MemoryEdge(tenant_id=t1.id, source_node_id=m3.id, target_node_id=m2.id, relation="comprime_frete", weight=0.85),
                MemoryEdge(tenant_id=t1.id, source_node_id=m4.id, target_node_id=m2.id, relation="acelera_ruptura", weight=0.90),
                MemoryEdge(tenant_id=t1.id, source_node_id=m2.id, target_node_id=m5.id, relation="viola_piso_18pct", weight=0.94),
            ]
        )

        # Seed Tenant 2 (VoltTech) with distinct Agent & Memory to showcase strict Multi-Tenant isolation
        ag_volt = Agent(
            id="agt_volt_rma",
            tenant_id=t2.id,
            name="Orion — Engenharia de RMA & Importação",
            role="Especialista em Garantia Técnica, Lotes Shenzhen e BuyBox Eletrônicos",
            color="#06b6d4",
            icon="cpu",
            system_prompt="Você é Orion, especialista em operação de hardware, taxa de RMA e importação da VoltTech Eletrônicos.",
            reasoning_effort="medium",
            autonomy_mode="require_approval",
            skill_ids=[],
            mcp_providers=["email", "telegram"],
        )
        mv1 = MemoryNode(
            id="mem_volt_1",
            tenant_id=t2.id,
            node_type="sku",
            label="Headset Pro Wireless X9 (Lote Shenzhen #44)",
            content="Lote #44 de 1.500 unidades do Headset X9 liberado no desembaraço aduaneiro em Itajaí com dólar fechado a R$ 5,42 e margem projetada de 24,5%.",
            created_by_agent="Orion — Engenharia de RMA & Importação",
            source_mcp="telegram",
            importance=0.91,
        )
        session.add_all(
            [
                ag_volt,
                mv1,
                MCPConnection(
                    id="mcp_volt_telegram",
                    tenant_id=t2.id,
                    provider="telegram",
                    name="Telegram Importação & Comex",
                    category="communication",
                    status="simulated",
                    config_public={"bot_username": "@VoltTechComexBot", "default_channel": "Comex & Estoque"},
                    capabilities=["read_recent_messages", "send_telegram_message"],
                ),
                MCPConnection(
                    id="mcp_volt_email",
                    tenant_id=t2.id,
                    provider="email",
                    name="Email Suporte & Fornecedores Ásia",
                    category="communication",
                    status="simulated",
                    config_public={"account": "comex@volttech.com.br"},
                    capabilities=["search_emails", "draft_or_send_email"],
                ),
            ]
        )


async def _ensure_career_workspace_seed() -> None:
    """Provisions an isolated Personal & Career workspace (`tnt_career`) adapted from surucucu-app."""
    async with tenant_session("__system_seed__") as session:
        existing_career = (
            await session.execute(select(Tenant).where(Tenant.id == "tnt_career"))
        ).scalar_one_or_none()
        if existing_career:
            return

        t_career = Tenant(
            id="tnt_career",
            name="Pessoal & Carreira",
            slug="pessoal-carreira",
            plan="personal",
            workspace_type="personal_career",
            commerce_segment="Carreira Tech, GitHub & LinkedIn",
            default_model=settings.openai_default_model,
        )
        session.add(t_career)
        await session.flush()

        # 3 Career Skills adapted directly from surucucu-app/packages/ai_common/agents/skills/
        sk_audit = Skill(
            id="skl_career_linkedin_github",
            tenant_id=t_career.id,
            name="Auditoria LinkedIn × GitHub × CV & Não Publicados",
            slug="auditoria-linkedin-github-cv",
            category="carreira",
            description="Cruza repositórios reais do GitHub e erik_portfolio/index.html com o LinkedIn/CV e aponta divergências, projetos não publicados e melhorias.",
            instructions_md=(
                "## Auditoria LinkedIn × GitHub × Currículo & Radar de Não Publicados\n\n"
                "1. **Coleta real obrigatória antes de opinar**:\n"
                "   - **GitHub**: chame `query_mcp_channel(provider='github')` para levantar repositórios reais, stacks, linguagens e READMEs; para ler o portfólio chame `query_mcp_channel(provider='github', query_filter='file:ErikHenning927/erik_portfolio/index.html')`.\n"
                "   - **LinkedIn & Currículo (SSOT)**: chame `query_mcp_channel(provider='linkedin')` e `recall_shared_brain`.\n"
                "   - Se faltar o texto atual de Headline/Sobre/Experiências do LinkedIn (login-wall), **não invente**: entregue o diagnóstico baseado em GitHub + CV e peça o PDF exportado do LinkedIn.\n"
                "2. **Formato estruturado**:\n"
                "   - **Tabela (via `render_table_ui`) — Mapa de Incoerências & Projetos Não Publicados** (`Seção/Repo`, `Evidência no GitHub`, `Status no Portfólio/LinkedIn`, `Ajuste Sugerido`).\n"
                "   - **Headline**: 2 sugestões diretas orientadas a posicionamento Sênior/IA.\n"
                "   - **Sobre & Experiência**: textos prontos para copiar e colar sem clichês."
            ),
            output_format="chart_and_table",
            is_builtin=True,
        )
        sk_posts = Skill(
            id="skl_career_linkedin_posts",
            tenant_id=t_career.id,
            name="Posts LinkedIn Sênior (HITL & Editorial)",
            slug="posts-linkedin-senior-hitl",
            category="linkedin",
            description="Redige posts técnicos sem clichês com base em repositórios reais e cria Card de Aprovação Humana (HITL) antes de publicar no LinkedIn.",
            instructions_md=(
                "## Posts Técnicos para LinkedIn (Qualidade Editorial Sênior + HITL Obrigatório)\n\n"
                "1. **Veracidade (PROIBIDO ALUCINAR)**: Antes de escrever sobre qualquer repositório, inspecione-o com `query_mcp_channel(provider='github')`. Se retornar 404 ou não existir, avise o usuário.\n"
                "2. **Regras Editoriais**:\n"
                "   - Zero emojis no corpo (salvo pedido explícito) e zero aberturas genéricas de coach ('Você já se perguntou...', 'E você, o que acha?').\n"
                "   - Conecte decisão de arquitetura com impacto real (latência, FinOps/tokens, segurança, autonomia).\n"
                "   - Nunca use subtítulos burocráticos ('Por que importa', 'Pontos principais') nem deixe placeholders.\n"
                "   - Estruture com Hook de tese técnica -> Contexto/Gargalo -> Solução arquitetural -> Impacto prático -> 5 a 8 hashtags.\n"
                "3. **Fluxo HITL Obrigatório**: NUNCA publique sem aprovação. Sempre chame `propose_or_execute_mcp_action(provider='linkedin', action_type='publish_linkedin_post', recipient='feed_publico', subject=..., body=...)` para renderizar o Card de Aprovação no chat."
            ),
            output_format="rich_chat",
            is_builtin=True,
        )
        sk_portfolio = Skill(
            id="skl_career_portfolio_review",
            tenant_id=t_career.id,
            name="Manutenção Cirúrgica do Portfólio (erik_portfolio)",
            slug="manutencao-portfolio-erik",
            category="engenharia",
            description="Lê ErikHenning927/erik_portfolio/index.html via GitHub e propõe edições cirúrgicas preservando CSS e cards existentes.",
            instructions_md=(
                "## Manutenção Cirúrgica do Portfólio (`ErikHenning927/erik_portfolio`)\n\n"
                "1. **Leitura obrigatória**: Sempre leia `index.html` com `query_mcp_channel(provider='github', query_filter='file:ErikHenning927/erik_portfolio/index.html')` antes de propor qualquer mudança.\n"
                "2. **Zero Regressão**: Preserve links de CSS (`assets/css/apple-theme.css`, FontAwesome), seções (`#hero`, `#about`, `#skills`, `#projects`, `#certificates`, `#contact`) e classes `<div class='project-card'>`.\n"
                "3. **Diagnóstico & Plano**: Compare os cards atuais de `#projects` com os repositórios mais fortes do GitHub e gere um plano de atualização cirúrgica ou PDF técnico para aprovação."
            ),
            output_format="chart_and_table",
            is_builtin=True,
        )
        session.add_all([sk_audit, sk_posts, sk_portfolio])

        all_skill_ids = [sk_audit.id, sk_posts.id, sk_portfolio.id]
        ag_mentor = Agent(
            id="agt_career_mentor",
            tenant_id=t_career.id,
            name="Mentor de Carreira",
            role="Estrategista de Posicionamento Profissional, LinkedIn, CV & Posts HITL",
            color="#0B3D2E",
            icon="bot",
            system_prompt=(
                "Você é um Mentor de Carreira Tech sênior. Ajude o usuário a alinhar seu LinkedIn, currículo e storytelling técnico "
                "com os projetos reais que ele já construiu no GitHub. Seja direto, prático, sem clichês de coach e sempre use HITL antes de publicar no LinkedIn."
            ),
            reasoning_effort="high",
            autonomy_mode="require_approval",
            skill_ids=all_skill_ids,
            mcp_providers=["github", "linkedin", "email", "telegram"],
        )
        ag_techlead = Agent(
            id="agt_career_techlead",
            tenant_id=t_career.id,
            name="Tech Lead — GitHub Reviewer",
            role="Revisor de Repositórios, Portfólio (erik_portfolio) e Arquitetura",
            color="#2E7D32",
            icon="cpu",
            system_prompt=(
                "Você é um Tech Lead experiente avaliando repositórios no GitHub e o portfólio erik_portfolio para maximizar clareza arquitetural e autoridade técnica."
            ),
            reasoning_effort="medium",
            autonomy_mode="autonomous",
            skill_ids=[sk_audit.id, sk_portfolio.id],
            mcp_providers=["github"],
        )
        session.add_all([ag_mentor, ag_techlead])

        gh_secrets = (
            encrypt_tenant_secrets(t_career.id, {"personal_access_token": settings.github_token})
            if settings.github_token
            else ""
        )
        li_secrets = (
            encrypt_tenant_secrets(
                t_career.id,
                {
                    "access_token": settings.linkedin_access_token,
                    "person_urn": settings.linkedin_person_urn,
                },
            )
            if settings.linkedin_access_token
            else ""
        )

        session.add_all(
            [
                MCPConnection(
                    id="mcp_career_github",
                    tenant_id=t_career.id,
                    provider="github",
                    name="GitHub API & Repositórios",
                    category="career_dev",
                    status="connected" if settings.github_token else "disconnected",
                    config_public={"username": "ErikHenning927"},
                    encrypted_credentials=gh_secrets,
                    capabilities=["list_repositories", "read_readme", "read_repo_file"],
                ),
                MCPConnection(
                    id="mcp_career_linkedin",
                    tenant_id=t_career.id,
                    provider="linkedin",
                    name="LinkedIn API + Perfil (PDF / CV)",
                    category="career_dev",
                    status="connected" if settings.linkedin_access_token else "disconnected",
                    config_public={
                        "person_urn": settings.linkedin_person_urn,
                        "profile_url": "https://www.linkedin.com/in/",
                    },
                    encrypted_credentials=li_secrets,
                    capabilities=["read_userinfo_api", "read_profile_pdf", "publish_linkedin_post", "comment_on_post"],
                ),
                MCPConnection(
                    id="mcp_career_email",
                    tenant_id=t_career.id,
                    provider="email",
                    name="Email Pessoal",
                    category="communication",
                    status="simulated",
                    config_public={"account": "pessoal@seudominio.com"},
                    capabilities=["search_emails", "draft_or_send_email"],
                ),
                MCPConnection(
                    id="mcp_career_telegram",
                    tenant_id=t_career.id,
                    provider="telegram",
                    name="Telegram Pessoal & Lembretes",
                    category="communication",
                    status="simulated",
                    config_public={"bot_username": "@HenningPersonalBot", "default_channel": "Notas & Carreira"},
                    capabilities=["read_recent_messages", "send_telegram_message"],
                ),
                MCPConnection(
                    id="mcp_career_custom",
                    tenant_id=t_career.id,
                    provider="custom_mcp",
                    name="Custom MCP Server (SSE / HTTP)",
                    category="custom",
                    status="disconnected",
                    config_public={"endpoint_url": "", "transport": "streamable_http"},
                    capabilities=["discover_tools", "invoke_remote_tool"],
                ),
            ]
        )

        # Load canonical CV from surucucu-app if present locally
        cv_path = Path("/home/erik/dev/surucucu-app/career/curriculo_atualizado_pt.md")
        if cv_path.exists():
            cv_text = cv_path.read_text(encoding="utf-8", errors="replace").strip()
            if cv_text:
                session.add(
                    MemoryNode(
                        id="mem_career_cv_ssot",
                        tenant_id=t_career.id,
                        node_type="fact",
                        label="Currículo Canônico (SSOT - PT-BR)",
                        content=cv_text[:14000],
                        created_by_agent="Mentor de Carreira",
                        source_mcp="linkedin",
                        importance=0.96,
                        metadata_json={"origin": "surucucu-app/career/curriculo_atualizado_pt.md"},
                    )
                )
