export interface TenantInfo {
  id: string;
  name: string;
  slug: string;
  plan?: string;
  workspace_type?: 'ecommerce' | 'personal_career' | 'custom';
  commerce_segment: string;
  default_model?: string;
}

export interface BootstrapData {
  active_tenant: TenantInfo | null;
  tenants: TenantInfo[];
  models: {
    default: string;
    available: string[];
  };
}

export interface ChartSeries {
  key: string;
  label: string;
  color?: string;
}

export interface ChartBlock {
  block_type: 'chart';
  title: string;
  subtitle?: string;
  chart_type: 'area' | 'bar' | 'line';
  x_key: string;
  series: ChartSeries[];
  data: Record<string, any>[];
}

export interface TableColumn {
  key: string;
  label: string;
}

export interface TableBlock {
  block_type: 'table';
  title: string;
  subtitle?: string;
  columns: TableColumn[];
  rows: Record<string, any>[];
}

export interface FileExportBlock {
  block_type: 'file_export';
  filename: string;
  format: 'pdf' | 'xlsx' | 'csv';
  title: string;
  size_bytes: number;
  rows_count: number;
  download_url: string;
}

export interface ApprovalBlock {
  block_type: 'approval';
  approval_id: string;
  agent_name: string;
  provider: string;
  action_type: string;
  title: string;
  payload: {
    recipient?: string;
    subject?: string;
    body?: string;
  };
  status: 'pending' | 'approved' | 'rejected';
}

export type UIBlock = ChartBlock | TableBlock | FileExportBlock | ApprovalBlock;

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  thinking_summary?: string;
  model_used?: string;
  ui_blocks?: UIBlock[];
  active_agents?: string[];
  created_at?: string;
  isStreaming?: boolean;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
}

export interface AgentItem {
  id: string;
  name: string;
  role: string;
  color: string;
  icon: string;
  system_prompt: string;
  model_override?: string | null;
  reasoning_effort: string;
  autonomy_mode: 'autonomous' | 'require_approval';
  skill_ids: string[];
  mcp_providers: string[];
  is_active: boolean;
}

export interface SkillItem {
  id: string;
  name: string;
  slug: string;
  category: string;
  description: string;
  instructions_md: string;
  output_format: string;
  is_builtin: boolean;
  is_active: boolean;
}

export interface MCPItem {
  id: string;
  provider: string;
  name: string;
  category: string;
  status: 'connected' | 'simulated' | 'roadmap' | 'disconnected';
  config_public: Record<string, any>;
  has_credentials: boolean;
  capabilities: string[];
  last_activity_at?: string | null;
}

export interface BrainNode {
  id: string;
  kind: 'brain' | 'agent' | 'skill' | 'memory' | 'mcp' | 'datasource';
  label: string;
  sublabel: string;
  color: string;
  radius: number;
  orbit: number;
  status?: string;
  provider?: string;
  memory_type?: string;
  details: Record<string, any>;
  x?: number;
  y?: number;
}

export interface BrainLink {
  source: string | BrainNode;
  target: string | BrainNode;
  kind: string;
  label: string;
  strength: number;
}

export interface NeuralEvent {
  ts: number;
  tenant_id: string;
  event_type: string;
  source_id: string;
  target_id?: string | null;
  label: string;
  detail: string;
  metadata?: Record<string, any>;
}

export interface BrainGraphData {
  tenant_id: string;
  tenant_name: string;
  nodes: BrainNode[];
  links: BrainLink[];
  stats: {
    agents: number;
    skills: number;
    memories: number;
    synapses: number;
    mcps_active: number;
  };
  recent_events: NeuralEvent[];
}

export interface SemanticColumnMeta {
  name: string;
  data_type: string;
  nullable: boolean;
  semantic_role: string;
  pii_masked: boolean;
  description: string;
}

export interface SemanticTableMappingItem {
  id: string;
  data_source_id: string;
  schema_name: string;
  table_name: string;
  is_allowed: boolean;
  canonical_entity: string;
  display_name: string;
  description: string;
  columns_meta: SemanticColumnMeta[];
}

export interface DataSourceItem {
  id: string;
  name: string;
  dialect: 'postgresql' | 'mysql';
  status: 'connected' | 'error' | 'draft';
  host_display: string;
  schema_name: string;
  business_rules: string;
  last_error?: string;
  last_introspected_at?: string | null;
  tables_total: number;
  tables_allowed: number;
}
