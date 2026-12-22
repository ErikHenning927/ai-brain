import React, { useState } from 'react';
import {
  Bot,
  Check,
  Edit3,
  Plus,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wrench,
} from 'lucide-react';
import { AgentItem, MCPItem, SkillItem } from '../types';
import { apiFetch } from '../lib/api';

interface Props {
  tenantId: string;
  workspaceType?: string;
  agents: AgentItem[];
  skills: SkillItem[];
  mcps: MCPItem[];
  availableModels: string[];
  onChanged: () => void;
}

const SURUCUCU_AGENT_COLORS = [
  '#0B3D2E', // Verde Amazônia
  '#2E7D32', // Verde Folha
  '#558B2F', // Oliva Natural
  '#A67C46', // Areia Dourada
  '#1F6E58', // Musgo Profundo
  '#4A6356', // Ardósia Botânica
];

function normalizeAgentColor(c: string): string {
  if (!c || ['#8b5cf6', '#a855f7', '#06b6d4', '#22d3ee', '#ec4899', '#10b981', '#f59e0b'].includes(c.toLowerCase())) {
    if (c?.toLowerCase() === '#f59e0b') return '#A67C46';
    if (c?.toLowerCase() === '#8b5cf6') return '#0B3D2E';
    return '#2E7D32';
  }
  return c;
}

export const AgentSkillsStudio: React.FC<Props> = ({
  tenantId,
  workspaceType = 'ecommerce',
  agents,
  skills,
  mcps,
  availableModels,
  onChanged,
}) => {
  const [subTab, setSubTab] = useState<'agents' | 'skills'>('agents');

  const categorySuggestions = Array.from(
    new Set([
      ...(workspaceType === 'personal_career'
        ? ['carreira', 'engenharia', 'linkedin', 'github', 'conteudo', 'produtividade']
        : ['ecommerce', 'financas', 'operacoes', 'growth', 'relatorios', 'atendimento']),
      ...skills.map((s) => s.category).filter(Boolean),
    ])
  );

  // Agent form state
  const [editingAgentId, setEditingAgentId] = useState<string | null>(null);
  const [agName, setAgName] = useState('');
  const [agRole, setAgRole] = useState('');
  const [agColor, setAgColor] = useState('#2E7D32');
  const [agPrompt, setAgPrompt] = useState('');
  const [agEffort, setAgEffort] = useState('medium');
  const [agModel, setAgModel] = useState('');
  const [agAutonomy, setAgAutonomy] = useState<'require_approval' | 'autonomous'>('require_approval');
  const [agSkills, setAgSkills] = useState<string[]>([]);
  const [agMcps, setAgMcps] = useState<string[]>(['email', 'telegram']);
  const [showAgentForm, setShowAgentForm] = useState(false);

  // Skill form state
  const [editingSkillId, setEditingSkillId] = useState<string | null>(null);
  const [skName, setSkName] = useState('');
  const [skCategory, setSkCategory] = useState('ecommerce');
  const [skDesc, setSkDesc] = useState('');
  const [skInstructions, setSkInstructions] = useState('');
  const [skOutput, setSkOutput] = useState('chart_and_table');
  const [showSkillForm, setShowSkillForm] = useState(false);

  const openNewAgent = () => {
    setEditingAgentId(null);
    setAgName('');
    setAgRole('');
    setAgColor(SURUCUCU_AGENT_COLORS[agents.length % SURUCUCU_AGENT_COLORS.length]);
    setAgPrompt('');
    setAgEffort('medium');
    setAgModel('');
    setAgAutonomy('require_approval');
    setAgSkills([]);
    setAgMcps(['email', 'telegram']);
    setShowAgentForm(true);
  };

  const openEditAgent = (a: AgentItem) => {
    setEditingAgentId(a.id);
    setAgName(a.name);
    setAgRole(a.role);
    setAgColor(normalizeAgentColor(a.color));
    setAgPrompt(a.system_prompt);
    setAgEffort(a.reasoning_effort);
    setAgModel(a.model_override || '');
    setAgAutonomy(a.autonomy_mode);
    setAgSkills(a.skill_ids || []);
    setAgMcps(a.mcp_providers || []);
    setShowAgentForm(true);
  };

  const saveAgent = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      name: agName,
      role: agRole,
      color: agColor,
      icon: 'bot',
      system_prompt: agPrompt,
      model_override: agModel || null,
      reasoning_effort: agEffort,
      autonomy_mode: agAutonomy,
      skill_ids: agSkills,
      mcp_providers: agMcps,
      is_active: true,
    };
    if (editingAgentId) {
      await apiFetch(`/api/agents/${editingAgentId}`, tenantId, {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
    } else {
      await apiFetch('/api/agents', tenantId, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    }
    setShowAgentForm(false);
    onChanged();
  };

  const removeAgent = async (id: string) => {
    await apiFetch(`/api/agents/${id}`, tenantId, { method: 'DELETE' });
    onChanged();
  };

  const openNewSkill = () => {
    setEditingSkillId(null);
    setSkName('');
    setSkCategory(workspaceType === 'personal_career' ? 'carreira' : 'ecommerce');
    setSkDesc('');
    setSkInstructions(
      '1. Consulte a Memória Compartilhada...\n2. Cruze métricas dos canais...\n3. Apresente gráfico + tabela acionável.'
    );
    setSkOutput('chart_and_table');
    setShowSkillForm(true);
  };

  const openEditSkill = (s: SkillItem) => {
    setEditingSkillId(s.id);
    setSkName(s.name);
    setSkCategory(s.category);
    setSkDesc(s.description);
    setSkInstructions(s.instructions_md);
    setSkOutput(s.output_format);
    setShowSkillForm(true);
  };

  const saveSkill = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      name: skName,
      category: skCategory,
      description: skDesc,
      instructions_md: skInstructions,
      output_format: skOutput,
      is_active: true,
    };
    if (editingSkillId) {
      await apiFetch(`/api/skills/${editingSkillId}`, tenantId, {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
    } else {
      await apiFetch('/api/skills', tenantId, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    }
    setShowSkillForm(false);
    onChanged();
  };

  const removeSkill = async (id: string) => {
    await apiFetch(`/api/skills/${id}`, tenantId, { method: 'DELETE' });
    onChanged();
  };

  const toggleInList = (list: string[], val: string, setter: (v: string[]) => void) => {
    setter(list.includes(val) ? list.filter((i) => i !== val) : [...list, val]);
  };

  return (
    <div className="mx-auto max-w-6xl p-6">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-extrabold text-[#0B3D2E]">Agentes & Skills</h2>
          <p className="text-sm text-[#4A6356]">
            Personalize seus agentes especialistas (System Prompt, nível de autonomia, Skills e permissões MCP). Todos compartilham o mesmo Cérebro e Memória.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <div className="rounded-xl border border-[#D8E5DD] bg-[#EBF2EE] p-1">
            <button
              onClick={() => setSubTab('agents')}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-bold transition ${
                subTab === 'agents'
                  ? 'bg-white text-[#0B3D2E] shadow-2xs'
                  : 'text-[#4A6356] hover:text-[#0B3D2E]'
              }`}
            >
              Agentes ({agents.length})
            </button>
            <button
              onClick={() => setSubTab('skills')}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-bold transition ${
                subTab === 'skills'
                  ? 'bg-white text-[#0B3D2E] shadow-2xs'
                  : 'text-[#4A6356] hover:text-[#0B3D2E]'
              }`}
            >
              Skills ({skills.length})
            </button>
          </div>

          {subTab === 'agents' ? (
            <button
              onClick={openNewAgent}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white shadow-xs hover:bg-[#256628] transition"
            >
              <Plus className="h-4 w-4" /> Novo Agente
            </button>
          ) : (
            <button
              onClick={openNewSkill}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#0B3D2E] px-4 py-2 text-xs font-bold text-white shadow-xs hover:bg-[#132B22] transition"
            >
              <Plus className="h-4 w-4" /> Nova Skill
            </button>
          )}
        </div>
      </div>

      {subTab === 'agents' && (
        <>
          {showAgentForm && (
            <form
              onSubmit={saveAgent}
              className="mb-6 rounded-2xl border border-[#D8E5DD] bg-white p-5 shadow-md"
            >
              <h3 className="mb-4 text-base font-extrabold text-[#0B3D2E]">
                {editingAgentId ? 'Editar Agente Especialista' : 'Criar Novo Agente Conectado ao Cérebro'}
              </h3>

              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Nome do Agente</label>
                  <input
                    required
                    value={agName}
                    onChange={(e) => setAgName(e.target.value)}
                    placeholder="Ex: Hermes — Marketplaces & BuyBox"
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Especialidade / Papel</label>
                  <input
                    required
                    value={agRole}
                    onChange={(e) => setAgRole(e.target.value)}
                    placeholder="Ex: Especialista em Reputação Mercado Livre, Shopee Ads e Frete"
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                  />
                </div>
              </div>

              <div className="mt-4">
                <label className="text-xs font-bold text-[#0B3D2E]">System Prompt Personalizado</label>
                <textarea
                  required
                  rows={4}
                  value={agPrompt}
                  onChange={(e) => setAgPrompt(e.target.value)}
                  placeholder="Defina como este agente pensa, quais KPIs prioriza, regras de negócio e tom de resposta..."
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                />
              </div>

              <div className="mt-4 grid gap-4 md:grid-cols-4">
                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Cor no Mapa do Cérebro</label>
                  <div className="mt-2 flex items-center gap-2">
                    {SURUCUCU_AGENT_COLORS.map((c) => (
                      <button
                        type="button"
                        key={c}
                        onClick={() => setAgColor(c)}
                        className={`h-6 w-6 rounded-full transition ${
                          agColor === c ? 'ring-2 ring-[#0B3D2E] ring-offset-2 scale-110' : 'opacity-75'
                        }`}
                        style={{ backgroundColor: c }}
                      />
                    ))}
                  </div>
                </div>

                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Intensidade de Thinking</label>
                  <select
                    value={agEffort}
                    onChange={(e) => setAgEffort(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-xs font-medium text-[#1A1A1A]"
                  >
                    <option value="low">Low (Rápido)</option>
                    <option value="medium">Medium (Equilibrado)</option>
                    <option value="high">High (Raciocínio Profundo)</option>
                  </select>
                </div>

                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Modelo Específico</label>
                  <select
                    value={agModel}
                    onChange={(e) => setAgModel(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-xs font-medium text-[#1A1A1A]"
                  >
                    <option value="">Herdar do Cérebro Central</option>
                    {availableModels.map((m) => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Governança / Autonomia</label>
                  <select
                    value={agAutonomy}
                    onChange={(e) => setAgAutonomy(e.target.value as 'require_approval' | 'autonomous')}
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-xs font-medium text-[#1A1A1A]"
                  >
                    <option value="require_approval">Co-piloto (Aprovar no chat)</option>
                    <option value="autonomous">100% Autônomo (Executar direto)</option>
                  </select>
                </div>
              </div>

              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Skills Vinculadas</label>
                  <div className="mt-1.5 flex flex-wrap gap-2">
                    {skills.map((sk) => {
                      const active = agSkills.includes(sk.id);
                      return (
                        <button
                          type="button"
                          key={sk.id}
                          onClick={() => toggleInList(agSkills, sk.id, setAgSkills)}
                          className={`inline-flex items-center gap-1 rounded-xl border px-3 py-1 text-xs font-semibold transition ${
                            active
                              ? 'border-[#2E7D32] bg-[#EBF2EE] text-[#0B3D2E]'
                              : 'border-[#D8E5DD] bg-[#F7F9F8] text-[#4A6356]'
                          }`}
                        >
                          {active && <Check className="h-3 w-3 text-[#2E7D32]" />} {sk.name}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Permissões de Conectores MCP</label>
                  <div className="mt-1.5 flex flex-wrap gap-2">
                    {mcps.map((m) => {
                      const active = agMcps.includes(m.provider);
                      return (
                        <button
                          type="button"
                          key={m.id}
                          onClick={() => toggleInList(agMcps, m.provider, setAgMcps)}
                          className={`inline-flex items-center gap-1 rounded-xl border px-3 py-1 text-xs font-semibold transition ${
                            active
                              ? 'border-[#0B3D2E] bg-[#0B3D2E] text-white'
                              : 'border-[#D8E5DD] bg-[#F7F9F8] text-[#4A6356]'
                          }`}
                        >
                          {active && <Check className="h-3 w-3 text-[#A7D17F]" />} {m.provider.toUpperCase()}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>

              <div className="mt-5 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAgentForm(false)}
                  className="rounded-xl border border-[#D8E5DD] px-4 py-2 text-xs font-bold text-[#4A6356] hover:bg-[#F3F6F4]"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white hover:bg-[#256628]"
                >
                  Salvar Agente
                </button>
              </div>
            </form>
          )}

          <div className="grid gap-4 md:grid-cols-3">
            {agents.map((ag) => {
              const col = normalizeAgentColor(ag.color);
              return (
                <div
                  key={ag.id}
                  className="flex flex-col justify-between rounded-2xl border border-[#D8E5DD] bg-white p-5 shadow-2xs hover:border-[#2E7D32]/60 transition"
                >
                  <div>
                    <div className="mb-3 flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div
                          className="flex h-10 w-10 items-center justify-center rounded-xl text-white shadow-xs"
                          style={{ backgroundColor: col }}
                        >
                          <Bot className="h-5 w-5" />
                        </div>
                        <div>
                          <h3 className="text-sm font-extrabold text-[#0B3D2E]">{ag.name}</h3>
                          <p className="text-xs text-[#4A6356]">{ag.role}</p>
                        </div>
                      </div>
                    </div>

                    <p className="mb-3 line-clamp-3 rounded-xl bg-[#F3F6F4] p-2.5 text-xs text-[#1A1A1A] leading-relaxed border border-[#E4ECE7]">
                      {ag.system_prompt}
                    </p>

                    <div className="mb-3 flex flex-wrap gap-1.5 text-[11px]">
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#EBF2EE] px-2.5 py-0.5 font-semibold text-[#0B3D2E]">
                        <Sparkles className="h-3 w-3 text-[#2E7D32]" /> Thinking: {ag.reasoning_effort}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-full bg-[#FCF9F4] px-2.5 py-0.5 font-semibold text-[#0B3D2E] border border-[#E8DCC6]">
                        <ShieldCheck className="h-3 w-3 text-[#A67C46]" />{' '}
                        {ag.autonomy_mode === 'autonomous' ? 'Autônomo' : 'Co-piloto'}
                      </span>
                    </div>

                    <div className="space-y-1.5 text-[11px]">
                      <div className="flex flex-wrap gap-1">
                        {(ag.skill_ids || []).map((sid) => {
                          const sk = skills.find((s) => s.id === sid);
                          return sk ? (
                            <span
                              key={sid}
                              className="rounded-md bg-[#EBF2EE] px-2 py-0.5 font-medium text-[#2E7D32]"
                            >
                              Skill: {sk.name}
                            </span>
                          ) : null;
                        })}
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {(ag.mcp_providers || []).map((p) => (
                          <span
                            key={p}
                            className="rounded-md bg-[#F3F6F4] px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-[#4A6356] border border-[#D8E5DD]"
                          >
                            MCP:{p}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div className="mt-4 flex items-center justify-end gap-2 border-t border-[#EBF2EE] pt-3">
                    <button
                      onClick={() => openEditAgent(ag)}
                      className="inline-flex items-center gap-1 rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-1.5 text-xs font-bold text-[#0B3D2E] hover:bg-[#EBF2EE]"
                    >
                      <Edit3 className="h-3.5 w-3.5 text-[#2E7D32]" /> Personalizar
                    </button>
                    <button
                      onClick={() => removeAgent(ag.id)}
                      className="rounded-xl border border-[#F8B4B4] bg-[#FDE8E8] p-1.5 text-[#D32F2F] hover:bg-[#fbd5d5]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}

      {subTab === 'skills' && (
        <>
          {showSkillForm && (
            <form
              onSubmit={saveSkill}
              className="mb-6 rounded-2xl border border-[#D8E5DD] bg-white p-5 shadow-md"
            >
              <h3 className="mb-4 text-base font-extrabold text-[#0B3D2E]">
                {editingSkillId ? 'Editar Skill' : 'Criar Nova Skill de E-commerce'}
              </h3>
              <div className="grid gap-4 md:grid-cols-3">
                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Nome da Skill</label>
                  <input
                    required
                    value={skName}
                    onChange={(e) => setSkName(e.target.value)}
                    placeholder="Ex: Defesa de BuyBox & Precificação Dinâmica"
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                  />
                </div>
                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Categoria (livre ou sugestão)</label>
                  <input
                    required
                    list="skill-categories-list"
                    value={skCategory}
                    onChange={(e) => setSkCategory(e.target.value)}
                    placeholder="Ex: carreira, fiscal, github..."
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                  />
                  <datalist id="skill-categories-list">
                    {categorySuggestions.map((cat) => (
                      <option key={cat} value={cat} />
                    ))}
                  </datalist>
                </div>
                <div>
                  <label className="text-xs font-bold text-[#0B3D2E]">Formato Rico Preferencial</label>
                  <select
                    value={skOutput}
                    onChange={(e) => setSkOutput(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                  >
                    <option value="chart_and_table">Gráfico + Tabela Interativa</option>
                    <option value="pdf_export">Relatório Executivo PDF / XLSX</option>
                    <option value="rich_chat">Análise + Card de Ação MCP</option>
                  </select>
                </div>
              </div>

              <div className="mt-4">
                <label className="text-xs font-bold text-[#0B3D2E]">Descrição Curta</label>
                <input
                  required
                  value={skDesc}
                  onChange={(e) => setSkDesc(e.target.value)}
                  placeholder="Quando o agente deve ativar esta skill..."
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-sm text-[#1A1A1A]"
                />
              </div>

              <div className="mt-4">
                <label className="text-xs font-bold text-[#0B3D2E]">Playbook / Instruções Markdown (`SKILL.md`)</label>
                <textarea
                  required
                  rows={5}
                  value={skInstructions}
                  onChange={(e) => setSkInstructions(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 font-mono text-xs text-[#1A1A1A]"
                />
              </div>

              <div className="mt-4 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowSkillForm(false)}
                  className="rounded-xl border border-[#D8E5DD] px-4 py-2 text-xs font-bold text-[#4A6356]"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  className="rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white hover:bg-[#256628]"
                >
                  Salvar Skill
                </button>
              </div>
            </form>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            {skills.map((sk) => (
              <div
                key={sk.id}
                className="flex flex-col justify-between rounded-2xl border border-[#D8E5DD] bg-white p-5 shadow-2xs"
              >
                <div>
                  <div className="mb-2 flex items-center justify-between">
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#EBF2EE] px-2.5 py-0.5 text-[11px] font-bold text-[#0B3D2E]">
                      <Wrench className="h-3 w-3 text-[#2E7D32]" /> {sk.category}
                    </span>
                    <span className="font-mono text-[11px] text-[#8BA196]">{sk.output_format}</span>
                  </div>
                  <h3 className="text-base font-extrabold text-[#0B3D2E]">{sk.name}</h3>
                  <p className="mt-1 text-xs text-[#4A6356]">{sk.description}</p>
                  <pre className="mt-3 max-h-32 overflow-y-auto whitespace-pre-wrap rounded-xl bg-[#F3F6F4] p-3 font-mono text-[11px] text-[#1A1A1A] border border-[#D8E5DD]">
                    {sk.instructions_md}
                  </pre>
                </div>

                <div className="mt-4 flex justify-end gap-2 border-t border-[#EBF2EE] pt-3">
                  <button
                    onClick={() => openEditSkill(sk)}
                    className="inline-flex items-center gap-1 rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-1.5 text-xs font-bold text-[#0B3D2E] hover:bg-[#EBF2EE]"
                  >
                    <Edit3 className="h-3.5 w-3.5 text-[#2E7D32]" /> Editar Playbook
                  </button>
                  <button
                    onClick={() => removeSkill(sk.id)}
                    className="rounded-xl border border-[#F8B4B4] bg-[#FDE8E8] p-1.5 text-[#D32F2F]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
};
