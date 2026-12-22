import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Database,
  EyeOff,
  Lock,
  Play,
  Plus,
  RefreshCw,
  Save,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import {
  DataSourceItem,
  SemanticColumnMeta,
  SemanticTableMappingItem,
} from '../types';
import { apiFetch } from '../lib/api';

interface Props {
  tenantId: string;
  dataSources: DataSourceItem[];
  onChanged: () => void;
}

const CANONICAL_OPTIONS = [
  { value: 'orders', label: 'Pedidos (Orders)' },
  { value: 'order_items', label: 'Itens do Pedido' },
  { value: 'products', label: 'Produtos / SKUs' },
  { value: 'inventory', label: 'Estoque / CD' },
  { value: 'customers', label: 'Clientes' },
  { value: 'shipping', label: 'Frete / Logística' },
  { value: 'payments', label: 'Pagamentos / Repasses' },
  { value: 'marketing', label: 'Mídia / Campanhas' },
  { value: 'other', label: 'Outro / Auxiliar' },
];

export const DataSourcesView: React.FC<Props> = ({
  tenantId,
  dataSources,
  onChanged,
}) => {
  const [selectedDsId, setSelectedDsId] = useState<string | null>(
    dataSources[0]?.id || null
  );
  const [mappings, setMappings] = useState<SemanticTableMappingItem[]>([]);
  const [businessRules, setBusinessRules] = useState('');
  const [expandedTableId, setExpandedTableId] = useState<string | null>(null);

  const [showAddForm, setShowAddForm] = useState(false);
  const [authMode, setAuthMode] = useState<'fields' | 'uri'>('fields');
  const [dsName, setDsName] = useState('');
  const [dsDialect, setDsDialect] = useState<'postgresql' | 'mysql'>('postgresql');
  const [dsSchema, setDsSchema] = useState('public');
  const [dsUri, setDsUri] = useState('');
  const [dsHost, setDsHost] = useState('localhost');
  const [dsPort, setDsPort] = useState('5432');
  const [dsDb, setDsDb] = useState('');
  const [dsUser, setDsUser] = useState('');
  const [dsPass, setDsPass] = useState('');
  const [dsRules, setDsRules] = useState('');
  const [creating, setCreating] = useState(false);
  const [formError, setFormError] = useState('');

  const [busyAction, setBusyAction] = useState<string>('');
  const [actionMsg, setActionMsg] = useState<string>('');

  // Guardrail test console
  const [previewSql, setPreviewSql] = useState('SELECT COUNT(*) AS total FROM ');
  const [previewResult, setPreviewResult] = useState<any>(null);
  const [previewError, setPreviewError] = useState('');

  useEffect(() => {
    if (dataSources.length === 0) {
      setSelectedDsId(null);
      setMappings([]);
      setBusinessRules('');
      return;
    }
    if (!selectedDsId || !dataSources.some((d) => d.id === selectedDsId)) {
      setSelectedDsId(dataSources[0].id);
    }
  }, [dataSources, selectedDsId]);

  const loadMappings = async (dsId: string) => {
    const res = await apiFetch<{
      data_source_id: string;
      business_rules: string;
      mappings: SemanticTableMappingItem[];
    }>(`/api/datasources/${dsId}/mappings`, tenantId);
    setMappings(res.mappings);
    setBusinessRules(res.business_rules || '');
    const firstAllowed = res.mappings.find((m) => m.is_allowed) || res.mappings[0];
    if (firstAllowed) {
      setPreviewSql(`SELECT * FROM ${firstAllowed.table_name} LIMIT 10`);
    }
  };

  useEffect(() => {
    if (selectedDsId) {
      loadMappings(selectedDsId).catch(() => {});
    }
  }, [selectedDsId, tenantId]);

  const selectedDs = dataSources.find((d) => d.id === selectedDsId) || null;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setFormError('');
    try {
      const payload =
        authMode === 'uri'
          ? {
              name: dsName,
              dialect: dsDialect,
              schema_name: dsSchema,
              connection_uri: dsUri,
              business_rules: dsRules,
            }
          : {
              name: dsName,
              dialect: dsDialect,
              schema_name: dsSchema,
              host: dsHost,
              port: Number(dsPort) || (dsDialect === 'postgresql' ? 5432 : 3306),
              database: dsDb,
              username: dsUser,
              password: dsPass,
              business_rules: dsRules,
            };

      const created = await apiFetch<DataSourceItem & { mappings?: SemanticTableMappingItem[] }>(
        '/api/datasources',
        tenantId,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );
      setShowAddForm(false);
      setDsName('');
      setDsUri('');
      setDsPass('');
      setDsRules('');
      onChanged();
      setSelectedDsId(created.id);
      if (created.last_error) {
        setActionMsg(`Fonte salva, mas houve erro ao conectar: ${created.last_error}`);
      } else {
        setActionMsg(`Fonte conectada! ${created.tables_total} tabela(s) descoberta(s).`);
      }
    } catch (err: any) {
      setFormError(err.message || 'Erro ao salvar fonte de dados.');
    } finally {
      setCreating(false);
    }
  };

  const handleIntrospect = async (dsId: string) => {
    setBusyAction('introspect');
    setActionMsg('');
    try {
      const res = await apiFetch<{ tables_total: number }>(
        `/api/datasources/${dsId}/introspect`,
        tenantId,
        { method: 'POST' }
      );
      await loadMappings(dsId);
      onChanged();
      setActionMsg(`Schema atualizado: ${res.tables_total} tabela(s) encontrada(s).`);
    } catch (err: any) {
      setActionMsg(err.message);
    } finally {
      setBusyAction('');
    }
  };

  const handleAutoMap = async (dsId: string) => {
    setBusyAction('automap');
    setActionMsg('');
    try {
      const res = await apiFetch<{
        business_rules: string;
        mappings: SemanticTableMappingItem[];
      }>(`/api/datasources/${dsId}/auto-map`, tenantId, { method: 'POST' });
      setMappings(res.mappings);
      setBusinessRules(res.business_rules || '');
      onChanged();
      setActionMsg('Mapeamento semântico concluído pela IA! Revise a whitelist abaixo.');
    } catch (err: any) {
      setActionMsg(err.message);
    } finally {
      setBusyAction('');
    }
  };

  const handleDelete = async (dsId: string) => {
    await apiFetch(`/api/datasources/${dsId}`, tenantId, { method: 'DELETE' });
    setSelectedDsId(null);
    onChanged();
  };

  const updateMapping = async (
    mapItem: SemanticTableMappingItem,
    patch: Partial<SemanticTableMappingItem>
  ) => {
    if (!selectedDsId) return;
    const updated = await apiFetch<SemanticTableMappingItem>(
      `/api/datasources/${selectedDsId}/mappings/${mapItem.id}`,
      tenantId,
      {
        method: 'PUT',
        body: JSON.stringify(patch),
      }
    );
    setMappings((prev) => prev.map((m) => (m.id === updated.id ? updated : m)));
    onChanged();
  };

  const toggleColumnPii = async (
    mapItem: SemanticTableMappingItem,
    col: SemanticColumnMeta
  ) => {
    const nextCols = mapItem.columns_meta.map((c) =>
      c.name === col.name ? { ...c, pii_masked: !c.pii_masked } : c
    );
    await updateMapping(mapItem, { columns_meta: nextCols });
  };

  const saveRules = async () => {
    if (!selectedDsId) return;
    setBusyAction('rules');
    try {
      await apiFetch(`/api/datasources/${selectedDsId}/rules`, tenantId, {
        method: 'PUT',
        body: JSON.stringify({ business_rules: businessRules }),
      });
      onChanged();
      setActionMsg('Regras de negócio salvas para o Cérebro e Agentes.');
    } finally {
      setBusyAction('');
    }
  };

  const runPreviewQuery = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDsId) return;
    setPreviewError('');
    setPreviewResult(null);
    setBusyAction('query');
    try {
      const res = await apiFetch(`/api/datasources/${selectedDsId}/query-preview`, tenantId, {
        method: 'POST',
        body: JSON.stringify({ sql: previewSql }),
      });
      setPreviewResult(res);
    } catch (err: any) {
      setPreviewError(err.message || 'Consulta bloqueada ou inválida.');
    } finally {
      setBusyAction('');
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-extrabold text-[#0B3D2E]">
            Fontes de Dados SQL (BYODB) & Mapeador Semântico
          </h2>
          <p className="text-sm text-[#4A6356]">
            Plugue o banco Read-Only de cada seller, escolha as tabelas permitidas (whitelist), mascare PII e ensine regras de negócio ao Cérebro.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 rounded-xl border border-[#B9D3C3] bg-[#EBF2EE] px-3 py-2 text-xs font-bold text-[#0B3D2E]">
            <ShieldCheck className="h-4 w-4 text-[#2E7D32]" /> SQL Guardrail AST + KMS
          </span>
          <button
            onClick={() => setShowAddForm(!showAddForm)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white shadow-xs hover:bg-[#256628] transition"
          >
            <Plus className="h-4 w-4" /> Conectar Banco do Cliente
          </button>
        </div>
      </div>

      {/* Add Data Source Form */}
      {showAddForm && (
        <form
          onSubmit={handleCreate}
          className="mb-6 rounded-2xl border border-[#D8E5DD] bg-white p-5 shadow-md"
        >
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-base font-extrabold text-[#0B3D2E]">
                Nova Conexão Read-Only do Seller
              </h3>
              <p className="text-xs text-[#4A6356]">
                Credenciais são criptografadas com chave derivada do tenant e todas as consultas passam pelo AST Guardrail (apenas SELECT).
              </p>
            </div>
            <div className="rounded-xl border border-[#D8E5DD] bg-[#EBF2EE] p-1 text-xs">
              <button
                type="button"
                onClick={() => setAuthMode('fields')}
                className={`rounded-lg px-3 py-1 font-bold ${
                  authMode === 'fields' ? 'bg-white text-[#0B3D2E]' : 'text-[#4A6356]'
                }`}
              >
                Campos
              </button>
              <button
                type="button"
                onClick={() => setAuthMode('uri')}
                className={`rounded-lg px-3 py-1 font-bold ${
                  authMode === 'uri' ? 'bg-white text-[#0B3D2E]' : 'text-[#4A6356]'
                }`}
              >
                String URI
              </button>
            </div>
          </div>

          {formError && (
            <div className="mb-4 rounded-xl border border-[#F8B4B4] bg-[#FDE8E8] p-3 text-xs font-semibold text-[#D32F2F]">
              {formError}
            </div>
          )}

          <div className="grid gap-4 md:grid-cols-3 text-xs">
            <div>
              <label className="font-bold text-[#0B3D2E]">Nome da Fonte</label>
              <input
                required
                value={dsName}
                onChange={(e) => setDsName(e.target.value)}
                placeholder="Ex: ERP Loja Principal (Réplica)"
                className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
              />
            </div>
            <div>
              <label className="font-bold text-[#0B3D2E]">Motor SQL</label>
              <select
                value={dsDialect}
                onChange={(e) => {
                  const d = e.target.value as 'postgresql' | 'mysql';
                  setDsDialect(d);
                  setDsPort(d === 'postgresql' ? '5432' : '3306');
                }}
                className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
              >
                <option value="postgresql">PostgreSQL</option>
                <option value="mysql">MySQL / MariaDB</option>
              </select>
            </div>
            <div>
              <label className="font-bold text-[#0B3D2E]">
                {dsDialect === 'postgresql' ? 'Schema Alvo' : 'Schema / Banco'}
              </label>
              <input
                value={dsSchema}
                onChange={(e) => setDsSchema(e.target.value)}
                placeholder="public"
                className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
              />
            </div>
          </div>

          {authMode === 'uri' ? (
            <div className="mt-4 text-xs">
              <label className="font-bold text-[#0B3D2E]">Connection URI (Read-Only recomendado)</label>
              <input
                required
                type="password"
                value={dsUri}
                onChange={(e) => setDsUri(e.target.value)}
                placeholder="postgresql://readonly_user:senha@host:5432/loja"
                className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 font-mono text-xs text-[#1A1A1A]"
              />
            </div>
          ) : (
            <div className="mt-4 grid gap-4 md:grid-cols-5 text-xs">
              <div className="md:col-span-2">
                <label className="font-bold text-[#0B3D2E]">Host / Endpoint</label>
                <input
                  required
                  value={dsHost}
                  onChange={(e) => setDsHost(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                />
              </div>
              <div>
                <label className="font-bold text-[#0B3D2E]">Porta</label>
                <input
                  required
                  value={dsPort}
                  onChange={(e) => setDsPort(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                />
              </div>
              <div>
                <label className="font-bold text-[#0B3D2E]">Database</label>
                <input
                  required
                  value={dsDb}
                  onChange={(e) => setDsDb(e.target.value)}
                  placeholder="ecommerce_prod"
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                />
              </div>
              <div>
                <label className="font-bold text-[#0B3D2E]">Usuário Read-Only</label>
                <input
                  required
                  value={dsUser}
                  onChange={(e) => setDsUser(e.target.value)}
                  placeholder="ro_henning"
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                />
              </div>
              <div className="md:col-span-2">
                <label className="font-bold text-[#0B3D2E]">Senha</label>
                <input
                  type="password"
                  value={dsPass}
                  onChange={(e) => setDsPass(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                />
              </div>
              <div className="md:col-span-3">
                <label className="font-bold text-[#0B3D2E]">Regras de Negócio Iniciais (Opcional)</label>
                <input
                  value={dsRules}
                  onChange={(e) => setDsRules(e.target.value)}
                  placeholder="Ex: Pedido válido = status NOT IN ('CANCELADO', 'ESTORNADO')"
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                />
              </div>
            </div>
          )}

          <div className="mt-5 flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowAddForm(false)}
              className="rounded-xl border border-[#D8E5DD] px-4 py-2 text-xs font-bold text-[#4A6356]"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={creating}
              className="rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white hover:bg-[#256628]"
            >
              {creating ? 'Conectando & Lendo Schema...' : 'Conectar & Descobrir Tabelas'}
            </button>
          </div>
        </form>
      )}

      {actionMsg && (
        <div className="mb-4 rounded-xl border border-[#B9D3C3] bg-[#EBF2EE] px-4 py-2.5 text-xs font-semibold text-[#0B3D2E]">
          {actionMsg}
        </div>
      )}

      {/* Main Split: Data Sources List + Semantic Mapper */}
      {dataSources.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#B9D3C3] bg-white p-10 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#EBF2EE] text-[#0B3D2E]">
            <Database className="h-6 w-6" />
          </div>
          <h3 className="text-base font-extrabold text-[#0B3D2E]">
            Nenhuma fonte de dados SQL plugada neste workspace
          </h3>
          <p className="mx-auto mt-1 max-w-lg text-xs text-[#4A6356] leading-relaxed">
            Cada seller pode conectar seu próprio banco PostgreSQL ou MySQL (usuário read-only). O Cérebro lê apenas o schema, sugere o mapeamento com IA e responde perguntas sobre pedidos, estoque e margem diretamente na base real.
          </p>
          <button
            onClick={() => setShowAddForm(true)}
            className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white hover:bg-[#256628]"
          >
            <Plus className="h-4 w-4" /> Conectar Primeiro Banco
          </button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left: Connected Sources */}
          <div className="space-y-3 lg:col-span-4">
            {dataSources.map((ds) => {
              const active = ds.id === selectedDsId;
              return (
                <div
                  key={ds.id}
                  onClick={() => setSelectedDsId(ds.id)}
                  className={`cursor-pointer rounded-2xl border p-4 transition ${
                    active
                      ? 'border-[#2E7D32] bg-white shadow-sm'
                      : 'border-[#D8E5DD] bg-white/80 hover:border-[#2E7D32]/50'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0B3D2E] text-[#A7D17F]">
                        <Database className="h-4 w-4" />
                      </div>
                      <div>
                        <h4 className="text-sm font-extrabold text-[#0B3D2E]">{ds.name}</h4>
                        <p className="font-mono text-[11px] text-[#4A6356]">{ds.host_display}</p>
                      </div>
                    </div>
                    {ds.status === 'connected' ? (
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-[#2E7D32]" />
                    ) : (
                      <AlertCircle className="h-4 w-4 shrink-0 text-[#D32F2F]" />
                    )}
                  </div>

                  {ds.last_error && (
                    <p className="mt-2 rounded-lg bg-[#FDE8E8] p-2 text-[11px] text-[#D32F2F]">
                      {ds.last_error}
                    </p>
                  )}

                  <div className="mt-3 flex items-center justify-between text-[11px] text-[#4A6356]">
                    <span>
                      <strong className="text-[#0B3D2E]">{ds.tables_allowed}</strong> / {ds.tables_total} tabelas liberadas
                    </span>
                    <span className="rounded bg-[#EBF2EE] px-2 py-0.5 font-mono uppercase text-[#0B3D2E]">
                      {ds.dialect}
                    </span>
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-[#EBF2EE] pt-2.5">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleIntrospect(ds.id);
                      }}
                      disabled={busyAction === 'introspect'}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#D8E5DD] bg-[#F7F9F8] px-2.5 py-1 text-[11px] font-bold text-[#0B3D2E] hover:bg-[#EBF2EE]"
                    >
                      <RefreshCw className="h-3 w-3 text-[#2E7D32]" /> Ler Schema
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleAutoMap(ds.id);
                      }}
                      disabled={busyAction === 'automap'}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#2E7D32] px-2.5 py-1 text-[11px] font-bold text-white hover:bg-[#256628]"
                    >
                      <Sparkles className="h-3 w-3" />
                      {busyAction === 'automap' ? 'Mapeando...' : 'Mapear com IA'}
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDelete(ds.id);
                      }}
                      className="ml-auto rounded-lg p-1 text-[#8BA196] hover:bg-[#FDE8E8] hover:text-[#D32F2F]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Right: Semantic Mapper + Business Rules + Guardrail Console */}
          {selectedDs && (
            <div className="space-y-5 lg:col-span-8">
              {/* Business Rules Editor */}
              <div className="rounded-2xl border border-[#D8E5DD] bg-white p-4 shadow-2xs">
                <div className="mb-2 flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-extrabold text-[#0B3D2E]">
                      Regras Semânticas & Definições de Negócio ({selectedDs.name})
                    </h3>
                    <p className="text-xs text-[#4A6356]">
                      O Cérebro lê estas regras antes de gerar qualquer SQL nesta fonte.
                    </p>
                  </div>
                  <button
                    onClick={saveRules}
                    disabled={busyAction === 'rules'}
                    className="inline-flex items-center gap-1 rounded-xl bg-[#0B3D2E] px-3 py-1.5 text-xs font-bold text-white hover:bg-[#132B22]"
                  >
                    <Save className="h-3.5 w-3.5 text-[#A7D17F]" /> Salvar Regras
                  </button>
                </div>
                <textarea
                  rows={2}
                  value={businessRules}
                  onChange={(e) => setBusinessRules(e.target.value)}
                  placeholder="Ex: Considerar pedido válido apenas quando status NOT IN ('CANCELADO', 'ESTORNADO'). Receita líquida = valor_total - desconto."
                  className="w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-xs text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                />
              </div>

              {/* Tables Whitelist & Canonical Mapping */}
              <div className="rounded-2xl border border-[#D8E5DD] bg-white p-4 shadow-2xs">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="text-sm font-extrabold text-[#0B3D2E]">
                    Tabelas Descobertas ({mappings.length}) — Whitelist & PII
                  </h3>
                  <span className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#4A6356]">
                    <Lock className="h-3 w-3 text-[#2E7D32]" /> Apenas tabelas marcadas ficam visíveis à IA
                  </span>
                </div>

                {mappings.length === 0 ? (
                  <p className="py-6 text-center text-xs text-[#8BA196]">
                    Nenhuma tabela descoberta neste schema. Clique em "Ler Schema" para sincronizar.
                  </p>
                ) : (
                  <div className="space-y-2.5">
                    {mappings.map((m) => {
                      const isExpanded = expandedTableId === m.id;
                      return (
                        <div
                          key={m.id}
                          className={`rounded-xl border transition ${
                            m.is_allowed
                              ? 'border-[#B9D3C3] bg-[#F7F9F8]'
                              : 'border-[#E4ECE7] bg-white opacity-85'
                          }`}
                        >
                          <div className="flex flex-wrap items-center gap-3 p-3">
                            <button
                              type="button"
                              onClick={() => setExpandedTableId(isExpanded ? null : m.id)}
                              className="text-[#4A6356] hover:text-[#0B3D2E]"
                            >
                              {isExpanded ? (
                                <ChevronDown className="h-4 w-4" />
                              ) : (
                                <ChevronRight className="h-4 w-4" />
                              )}
                            </button>

                            <label className="inline-flex cursor-pointer items-center gap-2">
                              <input
                                type="checkbox"
                                checked={m.is_allowed}
                                onChange={() => updateMapping(m, { is_allowed: !m.is_allowed })}
                                className="h-4 w-4 accent-[#2E7D32]"
                              />
                              <span className="font-mono text-xs font-bold text-[#0B3D2E]">
                                {m.table_name}
                              </span>
                            </label>

                            <select
                              value={m.canonical_entity}
                              onChange={(e) =>
                                updateMapping(m, { canonical_entity: e.target.value })
                              }
                              className="rounded-lg border border-[#D8E5DD] bg-white px-2 py-1 text-xs font-semibold text-[#0B3D2E]"
                            >
                              {CANONICAL_OPTIONS.map((opt) => (
                                <option key={opt.value} value={opt.value}>
                                  {opt.label}
                                </option>
                              ))}
                            </select>

                            <input
                              defaultValue={m.description}
                              onBlur={(e) => {
                                if (e.target.value !== m.description) {
                                  updateMapping(m, { description: e.target.value });
                                }
                              }}
                              placeholder="Descrição semântica para o Cérebro..."
                              className="min-w-[200px] flex-1 rounded-lg border border-[#D8E5DD] bg-white px-2.5 py-1 text-xs text-[#1A1A1A]"
                            />

                            <span className="text-[11px] text-[#4A6356]">
                              {m.columns_meta.length} col.
                            </span>
                          </div>

                          {isExpanded && (
                            <div className="border-t border-[#D8E5DD] bg-white px-4 py-3">
                              <div className="mb-2 text-[11px] font-bold uppercase tracking-wider text-[#4A6356]">
                                Colunas & Proteção PII
                              </div>
                              <div className="grid gap-1.5 sm:grid-cols-2">
                                {m.columns_meta.map((col) => (
                                  <div
                                    key={col.name}
                                    className="flex items-center justify-between rounded-lg border border-[#EBF2EE] bg-[#F7F9F8] px-2.5 py-1.5 text-xs"
                                  >
                                    <div className="min-w-0">
                                      <span className="font-mono font-bold text-[#0B3D2E]">
                                        {col.name}
                                      </span>
                                      <span className="ml-1.5 text-[10px] text-[#8BA196]">
                                        {col.data_type}
                                      </span>
                                      {col.semantic_role && (
                                        <span className="ml-1.5 rounded bg-[#EBF2EE] px-1.5 py-0.5 text-[10px] font-semibold text-[#2E7D32]">
                                          {col.semantic_role}
                                        </span>
                                      )}
                                    </div>
                                    <button
                                      type="button"
                                      onClick={() => toggleColumnPii(m, col)}
                                      className={`inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[10px] font-bold transition ${
                                        col.pii_masked
                                          ? 'bg-[#FCF9F4] text-[#A67C46] border border-[#E8DCC6]'
                                          : 'bg-white text-[#8BA196] border border-[#D8E5DD]'
                                      }`}
                                      title="Mascarar coluna sensível no retorno para a IA"
                                    >
                                      <EyeOff className="h-3 w-3" />
                                      {col.pii_masked ? 'PII Mascarado' : 'Visível'}
                                    </button>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Guardrail Test Console */}
              <form
                onSubmit={runPreviewQuery}
                className="rounded-2xl border border-[#D8E5DD] bg-white p-4 shadow-2xs"
              >
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-extrabold text-[#0B3D2E]">
                    Console Read-Only (Testar SQL Guardrail)
                  </span>
                  <button
                    type="submit"
                    disabled={busyAction === 'query'}
                    className="inline-flex items-center gap-1 rounded-xl bg-[#2E7D32] px-3 py-1.5 text-xs font-bold text-white hover:bg-[#256628]"
                  >
                    <Play className="h-3 w-3" /> Executar SELECT
                  </button>
                </div>
                <textarea
                  rows={2}
                  value={previewSql}
                  onChange={(e) => setPreviewSql(e.target.value)}
                  className="w-full rounded-xl border border-[#D8E5DD] bg-[#0D211A] p-2.5 font-mono text-xs text-[#F5F2EB] focus:outline-none"
                />
                {previewError && (
                  <p className="mt-2 rounded-lg bg-[#FDE8E8] p-2 text-xs font-semibold text-[#D32F2F]">
                    Guardrail: {previewError}
                  </p>
                )}
                {previewResult && (
                  <div className="mt-2 overflow-x-auto rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] p-2.5 text-xs">
                    <div className="mb-1 text-[11px] font-semibold text-[#2E7D32]">
                      {previewResult.row_count} linha(s) • SQL normalizado: <code>{previewResult.executed_sql}</code>
                    </div>
                    <pre className="max-h-40 overflow-auto font-mono text-[11px] text-[#1A1A1A]">
                      {JSON.stringify(previewResult.rows, null, 2)}
                    </pre>
                  </div>
                )}
              </form>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
