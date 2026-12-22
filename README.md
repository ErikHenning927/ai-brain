# AI Brain — Multi-Tenant AI Workspace for E-commerce

> **English Summary:** Multi-tenant AI platform for e-commerce operations combining **OpenAI frontier reasoning models via Responses API (streaming + native thinking)**, **shared memory across specialized agents (`pgvector`)**, a **dedicated MCP Hub** (Email, Telegram, and extensible connectors for VTEX, Mercado Livre, and Shopee), an **interactive neural memory graph (`react-force-graph-2d`)**, and **Generative UI** (charts, tables, PDF/XLSX/CSV exports, and human-in-the-loop approval cards). Secured with **PostgreSQL `FORCE ROW LEVEL SECURITY` per `tenant_id`** and a **per-tenant KMS vault (`AES-256-GCM` derived via `HKDF-SHA256`)**.

---

Plataforma de Inteligência Artificial multi-tenant para operações de E-commerce combinando **modelos de fronteira OpenAI com Thinking via Responses API** sem perda de poder generalista, **Cérebro e Memória Compartilhada** entre agentes personalizados, **Espaço Dedicado MCP** (Email, Telegram e arquitetura pronta para VTEX, Mercado Livre e Shopee), **Mapa do Cérebro em Grafo Neural Orgânico** e **Generative UI** (gráficos, tabelas, exportação PDF/XLSX/CSV e cards de aprovação humana).

## Arquitetura do Sistema / System Architecture

```mermaid
flowchart LR
    UI["Web Workspace\n(React 19 + Vite + Tailwind v4\nNeural Graph + Generative UI)"] -->|"SSE Streaming / REST"| API["FastAPI Async API\n(apps/api :8000)"]
    API --> Harness["Agent Brain Harness\n(OpenAI Responses API\nNative Reasoning + HITL)"]
    API --> MCP["MCP Hub\n(Email, Telegram, Web Reader,\nVTEX / MeLi / Shopee ready)"]
    API --> KMS["Per-Tenant KMS Vault\n(AES-256-GCM + HKDF-SHA256)"]
    API --> Export["Export Sandbox\n(PDF / XLSX / CSV)"]
    API --> DB[("PostgreSQL + pgvector\nFORCE ROW LEVEL SECURITY")]
    API --> Redis[("Redis Pub/Sub\n& Realtime Telemetry")]
```

## Destaques de Engenharia / Key Engineering Highlights

- **Isolamento Multi-Tenant em Profundidade:** `FORCE ROW LEVEL SECURITY` no PostgreSQL por `tenant_id`, garantindo que nenhum agente, memória ou consulta cruze fronteiras entre lojistas.
- **Cofre KMS por Lojista:** credenciais de integrações cifradas em repouso com `AES-256-GCM` e chaves derivadas via `HKDF-SHA256`.
- **Cérebro Compartilhado (`pgvector`):** memória semântica unificada entre agentes especializados com telemetria por turno.
- **MCP Hub Extensível:** camada desacoplada de ferramentas e conectores (Email, Telegram, web reader e arquitetura pronta para ERPs/marketplaces).
- **Generative UI & HITL:** renderização rica de gráficos (`Recharts`), tabelas (`@tanstack/react-table`), exportação de relatórios (`fpdf2` / `openpyxl`) e cards de aprovação humana.

## Stack Tecnológica

- **Frontend (`apps/web`):** React 19, Vite, TypeScript, Tailwind CSS v4, `react-force-graph-2d` (Canvas/WebGL Neural Graph), `Recharts`, `@tanstack/react-table`.
- **Backend (`apps/api`):** Python 3.12+, FastAPI Async, OpenAI Responses API (Streaming + Native Reasoning), SQLAlchemy 2.0 + `psycopg` async, `pgvector`, Redis Pub/Sub, `fpdf2` & `openpyxl`.
- **Segurança & Multi-Tenancy:** PostgreSQL `FORCE ROW LEVEL SECURITY` + KMS `AES-256-GCM` / `HKDF-SHA256`.

## Como Executar / Quick Start

```bash
# 1. Copiar variáveis de ambiente e preencher OPENAI_API_KEY
cp .env.example .env

# 2. Subir PostgreSQL (pgvector) e Redis
make up

# 3. Iniciar Backend FastAPI (porta 8000)
make dev-api

# 4. Iniciar Frontend React (porta 5174)
make dev-web
```

Acesse a interface em: **http://localhost:5174**

## Licença / License

Distribuído sob a licença [MIT](./LICENSE).
