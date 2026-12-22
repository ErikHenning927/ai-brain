import uuid
from datetime import datetime, timezone
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class Base(DeclarativeBase):
    pass


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("tnt"))
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    plan: Mapped[str] = mapped_column(String(40), default="enterprise")
    workspace_type: Mapped[str] = mapped_column(String(40), default="ecommerce")  # ecommerce | personal_career | custom
    commerce_segment: Mapped[str] = mapped_column(String(120), default="Omnichannel E-commerce")
    default_model: Mapped[str] = mapped_column(String(80), default="gpt-6.2-sol")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Skill(Base):
    __tablename__ = "skills"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("skl"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(60), default="ecommerce")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    instructions_md: Mapped[str] = mapped_column(Text, nullable=False)
    output_format: Mapped[str] = mapped_column(String(80), default="rich_chat")
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("agt"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(180), nullable=False)
    color: Mapped[str] = mapped_column(String(24), default="#06b6d4")
    icon: Mapped[str] = mapped_column(String(40), default="bot")
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    model_override: Mapped[str | None] = mapped_column(String(80), nullable=True)
    reasoning_effort: Mapped[str] = mapped_column(String(20), default="medium")
    autonomy_mode: Mapped[str] = mapped_column(String(32), default="require_approval")  # autonomous | require_approval
    skill_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    mcp_providers: Mapped[list[str]] = mapped_column(JSONB, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MCPConnection(Base):
    __tablename__ = "mcp_connections"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("mcp"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(60), nullable=False)  # email, telegram, custom_mcp, vtex, mercadolivre, shopee
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(40), default="communication")  # communication | ecommerce | marketplace | custom
    status: Mapped[str] = mapped_column(String(32), default="disconnected")  # connected | simulated | roadmap | disconnected
    config_public: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    encrypted_credentials: Mapped[str] = mapped_column(Text, default="")
    capabilities: Mapped[list[str]] = mapped_column(JSONB, default=list)
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MemoryNode(Base):
    __tablename__ = "memory_nodes"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("mem"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    node_type: Mapped[str] = mapped_column(String(40), default="fact")  # fact | supplier | sku | channel | alert | preference | episode
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536), nullable=True)
    created_by_agent: Mapped[str] = mapped_column(String(120), default="Central Brain")
    source_mcp: Mapped[str | None] = mapped_column(String(60), nullable=True)
    importance: Mapped[float] = mapped_column(Float, default=0.75)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MemoryEdge(Base):
    __tablename__ = "memory_edges"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("edg"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    source_node_id: Mapped[str] = mapped_column(String(64), ForeignKey("memory_nodes.id", ondelete="CASCADE"))
    target_node_id: Mapped[str] = mapped_column(String(64), ForeignKey("memory_nodes.id", ondelete="CASCADE"))
    relation: Mapped[str] = mapped_column(String(80), default="relates_to")
    weight: Mapped[float] = mapped_column(Float, default=0.7)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("cnv"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="Nova Estratégia E-commerce")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("msg"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str] = mapped_column(String(64), ForeignKey("conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(24), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, default="")
    thinking_summary: Mapped[str] = mapped_column(Text, default="")
    model_used: Mapped[str] = mapped_column(String(80), default="")
    ui_blocks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    active_agents: Mapped[list[str]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PendingApproval(Base):
    __tablename__ = "pending_approvals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("apr"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False)
    mcp_provider: Mapped[str] = mapped_column(String(60), nullable=False)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="pending")  # pending | approved | rejected
    executed_result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TenantDataSource(Base):
    __tablename__ = "tenant_data_sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("ds"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(140), nullable=False)
    dialect: Mapped[str] = mapped_column(String(32), default="postgresql")  # postgresql | mysql
    status: Mapped[str] = mapped_column(String(32), default="draft")  # connected | error | draft
    host_display: Mapped[str] = mapped_column(String(240), default="")
    schema_name: Mapped[str] = mapped_column(String(80), default="public")
    encrypted_credentials: Mapped[str] = mapped_column(Text, default="")
    business_rules: Mapped[str] = mapped_column(Text, default="")
    last_error: Mapped[str] = mapped_column(Text, default="")
    last_introspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SemanticTableMapping(Base):
    __tablename__ = "semantic_table_mappings"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("map"))
    tenant_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenants.id", ondelete="CASCADE"), index=True)
    data_source_id: Mapped[str] = mapped_column(String(64), ForeignKey("tenant_data_sources.id", ondelete="CASCADE"), index=True)
    schema_name: Mapped[str] = mapped_column(String(80), default="public")
    table_name: Mapped[str] = mapped_column(String(140), nullable=False)
    is_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    canonical_entity: Mapped[str] = mapped_column(String(40), default="other")  # orders | order_items | products | inventory | customers | shipping | payments | marketing | other
    display_name: Mapped[str] = mapped_column(String(140), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    columns_meta: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
