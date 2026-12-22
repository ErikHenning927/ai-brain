import React, { useCallback, useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Bot,
  Brain,
  Building2,
  ChevronDown,
  ChevronRight,
  Cpu,
  Database,
  Globe,
  MessageSquare,
  MessageSquarePlus,
  Network,
  PanelRightClose,
  PanelRightOpen,
  Plug,
  Plus,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react';
import {
  AgentItem,
  BootstrapData,
  BrainGraphData,
  ChatMessage,
  ConversationSummary,
  DataSourceItem,
  MCPItem,
  NeuralEvent,
  SkillItem,
  TenantInfo,
  UIBlock,
} from './types';
import { API_BASE, apiFetch, streamBrainChat } from './lib/api';
import { RichUIBlockRenderer } from './components/RichBlocks';
import { OrganicBrainMap } from './components/OrganicBrainMap';
import { AgentSkillsStudio } from './components/AgentSkillsStudio';
import { MCPHubView } from './components/MCPHubView';
import { DataSourcesView } from './components/DataSourcesView';

type ActiveTab = 'chat' | 'brain' | 'studio' | 'datasources' | 'mcp';

const ECOMMERCE_STARTERS = [
  {
    badge: 'Base SQL Real (BYODB)',
    title: 'Consultar pedidos e métricas na fonte SQL plugada',
    prompt:
      'Consulte meu catálogo de fontes de dados SQL conectadas. Se houver tabelas liberadas, calcule a quantidade de pedidos válidos e mostre um gráfico e tabela; se não houver banco conectado ainda, me diga o que falta.',
  },
  {
    badge: 'Co-Piloto MCP (Email & Telegram)',
    title: 'Checar avisos operacionais no Email e Telegram',
    prompt:
      'Consulte os últimos avisos nos MCPs de Email e Telegram e prepare um resumo executivo com sugestões de resposta para aprovação.',
  },
  {
    badge: 'Relatório Executivo PDF',
    title: 'Gerar resumo analítico exportável em PDF/XLSX',
    prompt:
      'Com base nas memórias compartilhadas e nos dados reais disponíveis neste workspace, gere um relatório executivo em PDF com recomendações práticas.',
  },
  {
    badge: 'QI Generalista Puro (Thinking)',
    title: 'Modelagem matemática de elasticidade de preço e LTV/CAC',
    prompt:
      'Deduza um modelo prático de elasticidade-preço cruzada com LTV/CAC para decidir quando vale perder margem no 1º pedido em D2C vs Marketplace, incluindo código Python simulável.',
  },
];

const CAREER_STARTERS = [
  {
    badge: 'GitHub × LinkedIn (Auditoria)',
    title: 'Cruzar meus repositórios do GitHub com meu LinkedIn/CV',
    prompt:
      'Consulte meus repositórios reais no MCP GitHub e meu perfil importado no MCP LinkedIn. Liste projetos fortes do GitHub que ainda não estão destacados no LinkedIn e sugira melhorias concretas para Headline e Sobre.',
  },
  {
    badge: 'Engenharia & Portfólio',
    title: 'Avaliar minha stack e qualidade dos READMEs no GitHub',
    prompt:
      'Analise meus repositórios recentes no GitHub via MCP, gere uma tabela ranqueando documentação, clareza arquitetural e impacto, e aponte o que evoluir primeiro.',
  },
  {
    badge: 'Plano de Carreira em PDF',
    title: 'Gerar dossiê de carreira / posicionamento em PDF',
    prompt:
      'Com base no meu perfil LinkedIn, GitHub e memórias deste workspace, gere um PDF executivo com meu posicionamento, gaps técnicos prioritários e plano de 90 dias.',
  },
  {
    badge: 'Post Técnico LinkedIn',
    title: 'Rascunhar post técnico autêntico baseado em projeto real',
    prompt:
      'Escolha um dos meus repositórios mais interessantes no GitHub e escreva um rascunho de post técnico para o LinkedIn mostrando problema, arquitetura e aprendizados, sem clichês.',
  },
];

const ThinkingAccordion: React.FC<{ text: string; isStreaming?: boolean }> = ({
  text,
  isStreaming,
}) => {
  const [open, setOpen] = useState(false);
  if (!text) return null;

  return (
    <div className="mb-3 overflow-hidden rounded-xl border border-[#D8E5DD] bg-[#F3F6F4]">
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between px-3 py-2 text-left text-xs font-semibold text-[#0B3D2E] hover:bg-[#EBF2EE] transition"
      >
        <span className="inline-flex items-center gap-1.5">
          <Sparkles className={`h-3.5 w-3.5 text-[#2E7D32] ${isStreaming ? 'animate-spin' : ''}`} />
          {isStreaming ? 'Raciocinando & ativando sinapses...' : 'Ver Raciocínio & Sinapses Acionadas'}
        </span>
        {open ? <ChevronDown className="h-3.5 w-3.5 text-[#4A6356]" /> : <ChevronRight className="h-3.5 w-3.5 text-[#4A6356]" />}
      </button>
      {open && (
        <div className="border-t border-[#D8E5DD] bg-[#F7F9F8] px-3.5 py-2.5 font-mono text-[11px] leading-relaxed text-[#4A6356] whitespace-pre-wrap">
          {text}
        </div>
      )}
    </div>
  );
};

export const App: React.FC = () => {
  const [tenantId, setTenantId] = useState<string>(
    () => localStorage.getItem('henning_tenant_id') || 'tnt_aurora'
  );
  const [tenants, setTenants] = useState<TenantInfo[]>([]);
  const [availableModels, setAvailableModels] = useState<string[]>(['gpt-6.2-sol', 'gpt-5.5']);
  const [selectedModel, setSelectedModel] = useState<string>('gpt-6.2-sol');
  const [reasoningEffort, setReasoningEffort] = useState<string>('medium');
  const [pinnedAgentId, setPinnedAgentId] = useState<string>('');
  const [webSearchEnabled, setWebSearchEnabled] = useState<boolean>(true);

  const [activeTab, setActiveTab] = useState<ActiveTab>('chat');
  const [showSplitBrain, setShowSplitBrain] = useState<boolean>(true);

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState<string>('');
  const [isStreaming, setIsStreaming] = useState<boolean>(false);

  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [mcps, setMcps] = useState<MCPItem[]>([]);
  const [dataSources, setDataSources] = useState<DataSourceItem[]>([]);
  const [brainGraph, setBrainGraph] = useState<BrainGraphData | null>(null);

  const [liveEvents, setLiveEvents] = useState<NeuralEvent[]>([]);
  const [activeNodeIds, setActiveNodeIds] = useState<Set<string>>(new Set());
  const [activeEdgeKeys, setActiveEdgeKeys] = useState<Set<string>>(new Set());

  const [showNewTenant, setShowNewTenant] = useState(false);
  const [newTenantName, setNewTenantName] = useState('');
  const [newTenantType, setNewTenantType] = useState<'ecommerce' | 'personal_career' | 'custom'>('ecommerce');
  const [newTenantSegment, setNewTenantSegment] = useState('Moda & Lifestyle D2C');

  const chatEndRef = useRef<HTMLDivElement | null>(null);

  const pulseNeuralEvent = useCallback((ev: NeuralEvent) => {
    setLiveEvents((prev) => [ev, ...prev].slice(0, 30));
    const nodes = new Set<string>([ev.source_id]);
    if (ev.target_id) nodes.add(ev.target_id);

    setActiveNodeIds((prev) => new Set([...prev, ...nodes]));
    if (ev.target_id) {
      const edgeKey = `${ev.source_id}->${ev.target_id}`;
      setActiveEdgeKeys((prev) => new Set([...prev, edgeKey]));
      setTimeout(() => {
        setActiveEdgeKeys((prev) => {
          const next = new Set(prev);
          next.delete(edgeKey);
          return next;
        });
      }, 4500);
    }
    setTimeout(() => {
      setActiveNodeIds((prev) => {
        const next = new Set(prev);
        nodes.forEach((n) => next.delete(n));
        return next;
      });
    }, 4500);
  }, []);

  const refreshWorkspaceData = useCallback(async (tid: string) => {
    const [boot, ags, sks, mcpList, dsList, convs, graph] = await Promise.all([
      apiFetch<BootstrapData>('/api/system/bootstrap', tid),
      apiFetch<AgentItem[]>('/api/agents', tid),
      apiFetch<SkillItem[]>('/api/skills', tid),
      apiFetch<MCPItem[]>('/api/mcps', tid),
      apiFetch<DataSourceItem[]>('/api/datasources', tid),
      apiFetch<ConversationSummary[]>('/api/conversations', tid),
      apiFetch<BrainGraphData>('/api/brain/graph', tid),
    ]);

    setTenants(boot.tenants);
    if (boot.models?.available?.length) {
      setAvailableModels(boot.models.available);
      setSelectedModel((curr) =>
        boot.models.available.includes(curr) ? curr : boot.models.default
      );
    }
    setAgents(ags);
    setSkills(sks);
    setMcps(mcpList);
    setDataSources(dsList);
    setConversations(convs);
    setBrainGraph(graph);
    setLiveEvents(graph.recent_events?.length ? graph.recent_events : []);
  }, []);

  useEffect(() => {
    localStorage.setItem('henning_tenant_id', tenantId);
    setActiveConvId(null);
    setMessages([]);
    setPinnedAgentId('');
    refreshWorkspaceData(tenantId).catch(console.error);

    const es = new EventSource(
      `${API_BASE}/api/brain/telemetry/stream?tenant_id=${encodeURIComponent(tenantId)}`
    );
    es.onmessage = (msg) => {
      try {
        const data = JSON.parse(msg.data);
        if (data.type === 'neural_event' && data.event) {
          pulseNeuralEvent(data.event);
        }
      } catch {
        // ignore
      }
    };
    return () => es.close();
  }, [tenantId, refreshWorkspaceData, pulseNeuralEvent]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const loadConversation = async (convId: string) => {
    setActiveConvId(convId);
    setActiveTab('chat');
    const detail = await apiFetch<{ id: string; title: string; messages: ChatMessage[] }>(
      `/api/conversations/${convId}`,
      tenantId
    );
    setMessages(detail.messages);
  };

  const startNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setActiveTab('chat');
  };

  const deleteConv = async (convId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    await apiFetch(`/api/conversations/${convId}`, tenantId, { method: 'DELETE' });
    if (activeConvId === convId) {
      setActiveConvId(null);
      setMessages([]);
    }
    const convs = await apiFetch<ConversationSummary[]>('/api/conversations', tenantId);
    setConversations(convs);
  };

  const handleSend = async (promptOverride?: string) => {
    const text = (promptOverride ?? input).trim();
    if (!text || isStreaming) return;

    setInput('');
    setIsStreaming(true);

    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: 'user',
      content: text,
    };
    const tempAssistantId = `a_${Date.now()}`;
    const assistantPlaceholder: ChatMessage = {
      id: tempAssistantId,
      role: 'assistant',
      content: '',
      thinking_summary: '',
      model_used: selectedModel,
      ui_blocks: [],
      active_agents: [],
      isStreaming: true,
    };

    setMessages((prev) => [...prev, userMsg, assistantPlaceholder]);

    try {
      await streamBrainChat({
        tenantId,
        message: text,
        conversationId: activeConvId,
        model: selectedModel,
        reasoningEffort,
        pinnedAgentId: pinnedAgentId || null,
        webSearchEnabled,
        onEvent: (ev) => {
          if (ev.type === 'session') {
            setActiveConvId(ev.conversation_id);
          } else if (ev.type === 'neural_event' && ev.event) {
            pulseNeuralEvent(ev.event);
          } else if (ev.type === 'graph_refresh_needed') {
            apiFetch<BrainGraphData>('/api/brain/graph', tenantId)
              .then(setBrainGraph)
              .catch(() => {});
          } else if (ev.type === 'thinking_delta') {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? { ...m, thinking_summary: (m.thinking_summary || '') + ev.delta }
                  : m
              )
            );
          } else if (ev.type === 'text_delta') {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId ? { ...m, content: m.content + ev.delta } : m
              )
            );
          } else if (ev.type === 'ui_block') {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? { ...m, ui_blocks: [...(m.ui_blocks || []), ev.block as UIBlock] }
                  : m
              )
            );
          } else if (ev.type === 'agent_badge' && ev.agent) {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? {
                      ...m,
                      active_agents: Array.from(
                        new Set([...(m.active_agents || []), ev.agent.name])
                      ),
                    }
                  : m
              )
            );
          }
        },
      });
    } catch (err: any) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === tempAssistantId
            ? { ...m, content: m.content + `\n\n> Erro de conexão: ${err.message}` }
            : m
        )
      );
    } finally {
      setIsStreaming(false);
      setMessages((prev) =>
        prev.map((m) => (m.id === tempAssistantId ? { ...m, isStreaming: false } : m))
      );
      apiFetch<ConversationSummary[]>('/api/conversations', tenantId)
        .then(setConversations)
        .catch(() => {});
      apiFetch<BrainGraphData>('/api/brain/graph', tenantId)
        .then(setBrainGraph)
        .catch(() => {});
    }
  };

  const handleCreateTenant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTenantName.trim()) return;
    const created = await apiFetch<TenantInfo>('/api/tenants', tenantId, {
      method: 'POST',
      body: JSON.stringify({
        name: newTenantName,
        workspace_type: newTenantType,
        commerce_segment: newTenantSegment,
      }),
    });
    setShowNewTenant(false);
    setNewTenantName('');
    setActiveTab('chat');
    setTenantId(created.id);
  };

  const currentTenant = tenants.find((t) => t.id === tenantId);
  const activeStarters =
    currentTenant?.workspace_type === 'personal_career' ? CAREER_STARTERS : ECOMMERCE_STARTERS;

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#F7F9F8] text-[#1A1A1A]">
      {/* Noble Verde Amazônia Sidebar (Surucucu Brand Identity) */}
      <aside className="flex w-68 shrink-0 flex-col border-r border-[#1E4336] bg-[#0B3D2E] text-[#F5F2EB]">
        {/* Brand Header */}
        <div className="flex items-center gap-2.5 border-b border-[#1E4336] px-4 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#2E7D32] text-[#F5F2EB] shadow-sm">
            <Brain className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-base font-extrabold tracking-tight text-white">Henning</span>
              <span className="inline-flex items-center gap-1 rounded-full bg-[#132B22] px-2 py-0.5 text-[10px] font-semibold text-[#A7D17F] border border-[#1E4336]">
                <i className="h-1.5 w-1.5 rounded-full bg-[#A7D17F]" /> Online
              </span>
            </div>
            <p className="text-[11px] text-[#E8DCC6]/85">Ecossistema E-commerce</p>
          </div>
        </div>

        {/* Multi-Tenant Workspace Selector */}
        <div className="border-b border-[#1E4336] p-3.5">
          <div className="mb-1.5 flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-[#E8DCC6]/80">
            <span className="inline-flex items-center gap-1">
              <Building2 className="h-3 w-3 text-[#A7D17F]" /> Workspace
            </span>
            <button
              onClick={() => setShowNewTenant(true)}
              className="font-bold text-[#A7D17F] hover:underline"
              title="Criar novo workspace isolado"
            >
              + Novo
            </button>
          </div>
          <select
            value={tenantId}
            onChange={(e) => setTenantId(e.target.value)}
            className="w-full rounded-xl border border-[#1E4336] bg-[#132B22] px-2.5 py-2 text-xs font-semibold text-[#F5F2EB] focus:border-[#A7D17F] focus:outline-none"
          >
            {tenants.map((t) => (
              <option key={t.id} value={t.id} className="bg-[#0D211A]">
                {t.name}
              </option>
            ))}
          </select>
          {currentTenant && (
            <div className="mt-1.5 flex items-center justify-between gap-1.5 text-[10px]">
              <span className="truncate text-[#8BA196]">{currentTenant.commerce_segment}</span>
              <span className="shrink-0 rounded bg-[#132B22] px-1.5 py-0.5 font-semibold text-[#A7D17F] border border-[#1E4336]">
                {currentTenant.workspace_type === 'personal_career'
                  ? 'Carreira'
                  : currentTenant.workspace_type === 'custom'
                  ? 'Custom'
                  : 'E-comm'}
              </span>
            </div>
          )}
        </div>

        {/* Primary Navigation */}
        <nav className="space-y-1 border-b border-[#1E4336] p-3 text-xs">
          <button
            onClick={() => setActiveTab('chat')}
            className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 font-semibold transition ${
              activeTab === 'chat'
                ? 'bg-[#132B22] text-[#A7D17F] border border-[#2E7D32]/60'
                : 'text-[#F5F2EB]/80 hover:bg-[#132B22]/60 hover:text-white'
            }`}
          >
            <span className="inline-flex items-center gap-2.5">
              <MessageSquare className="h-4 w-4" /> Chat & Cérebro
            </span>
          </button>

          <button
            onClick={() => setActiveTab('brain')}
            className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 font-semibold transition ${
              activeTab === 'brain'
                ? 'bg-[#132B22] text-[#A7D17F] border border-[#2E7D32]/60'
                : 'text-[#F5F2EB]/80 hover:bg-[#132B22]/60 hover:text-white'
            }`}
          >
            <span className="inline-flex items-center gap-2.5">
              <Network className="h-4 w-4" /> Mapa do Cérebro
            </span>
            <span className="rounded-full bg-[#132B22] px-2 py-0.5 text-[10px] font-bold text-[#E8DCC6]">
              {brainGraph?.stats.memories ?? 0}
            </span>
          </button>

          <button
            onClick={() => setActiveTab('studio')}
            className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 font-semibold transition ${
              activeTab === 'studio'
                ? 'bg-[#132B22] text-[#A7D17F] border border-[#2E7D32]/60'
                : 'text-[#F5F2EB]/80 hover:bg-[#132B22]/60 hover:text-white'
            }`}
          >
            <span className="inline-flex items-center gap-2.5">
              <Bot className="h-4 w-4" /> Agentes & Skills
            </span>
            <span className="rounded-full bg-[#132B22] px-2 py-0.5 text-[10px] font-bold text-[#E8DCC6]">
              {agents.length}
            </span>
          </button>

          {currentTenant?.workspace_type !== 'personal_career' && (
            <button
              onClick={() => setActiveTab('datasources')}
              className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 font-semibold transition ${
                activeTab === 'datasources'
                  ? 'bg-[#132B22] text-[#A7D17F] border border-[#2E7D32]/60'
                  : 'text-[#F5F2EB]/80 hover:bg-[#132B22]/60 hover:text-white'
              }`}
            >
              <span className="inline-flex items-center gap-2.5">
                <Database className="h-4 w-4" /> Fontes de Dados (SQL)
              </span>
              <span className="rounded-full bg-[#132B22] px-2 py-0.5 text-[10px] font-bold text-[#E8DCC6]">
                {dataSources.length}
              </span>
            </button>
          )}

          <button
            onClick={() => setActiveTab('mcp')}
            className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 font-semibold transition ${
              activeTab === 'mcp'
                ? 'bg-[#132B22] text-[#A7D17F] border border-[#2E7D32]/60'
                : 'text-[#F5F2EB]/80 hover:bg-[#132B22]/60 hover:text-white'
            }`}
          >
            <span className="inline-flex items-center gap-2.5">
              <Plug className="h-4 w-4" /> Conexões MCP
            </span>
            <span className="rounded-full bg-[#132B22] px-2 py-0.5 text-[10px] font-bold text-[#A7D17F]">
              {mcps.filter((m) => m.status === 'connected' || m.status === 'simulated').length}
            </span>
          </button>
        </nav>

        {/* Thread History */}
        <div className="flex flex-1 flex-col overflow-hidden p-3">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-[10px] font-bold uppercase tracking-wider text-[#E8DCC6]/70">
              Conversas
            </span>
            <button
              onClick={startNewChat}
              className="inline-flex items-center gap-1 rounded-lg bg-[#2E7D32] px-2.5 py-1 text-[11px] font-bold text-white hover:bg-[#256628] transition"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" /> Nova
            </button>
          </div>

          <div className="flex-1 space-y-1 overflow-y-auto pr-1">
            {conversations.length === 0 ? (
              <p className="px-2 py-4 text-center text-[11px] text-[#8BA196]">
                Nenhuma conversa iniciada neste workspace.
              </p>
            ) : (
              conversations.map((c) => (
                <div
                  key={c.id}
                  onClick={() => loadConversation(c.id)}
                  className={`group flex cursor-pointer items-center justify-between rounded-xl px-2.5 py-2 text-xs transition ${
                    activeConvId === c.id
                      ? 'bg-[#132B22] font-semibold text-[#E8DCC6]'
                      : 'text-[#F5F2EB]/75 hover:bg-[#132B22]/60 hover:text-white'
                  }`}
                >
                  <span className="truncate">{c.title}</span>
                  <button
                    onClick={(e) => deleteConv(c.id, e)}
                    className="hidden rounded p-0.5 text-[#8BA196] hover:text-[#F8B4B4] group-hover:block"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </aside>

      {/* Main Workspace Area (#F7F9F8 Surucucu Light Mist) */}
      <main className="flex flex-1 flex-col overflow-hidden bg-[#F7F9F8]">
        {activeTab === 'brain' && (
          <OrganicBrainMap
            tenantId={tenantId}
            graph={brainGraph}
            liveEvents={liveEvents}
            activeNodeIds={activeNodeIds}
            activeEdgeKeys={activeEdgeKeys}
            isThinking={isStreaming}
            onRefresh={() => refreshWorkspaceData(tenantId)}
          />
        )}

        {activeTab === 'studio' && (
          <div className="flex-1 overflow-y-auto">
            <AgentSkillsStudio
              tenantId={tenantId}
              workspaceType={currentTenant?.workspace_type}
              agents={agents}
              skills={skills}
              mcps={mcps}
              availableModels={availableModels}
              onChanged={() => refreshWorkspaceData(tenantId)}
            />
          </div>
        )}

        {activeTab === 'datasources' && currentTenant?.workspace_type !== 'personal_career' && (
          <div className="flex-1 overflow-y-auto">
            <DataSourcesView
              tenantId={tenantId}
              dataSources={dataSources}
              onChanged={() => refreshWorkspaceData(tenantId)}
            />
          </div>
        )}

        {activeTab === 'mcp' && (
          <div className="flex-1 overflow-y-auto">
            <MCPHubView
              tenantId={tenantId}
              workspaceType={currentTenant?.workspace_type}
              mcps={mcps}
              onChanged={() => refreshWorkspaceData(tenantId)}
            />
          </div>
        )}

        {activeTab === 'chat' && (
          <div className="flex flex-1 overflow-hidden">
            {/* Chat Column */}
            <div className="flex flex-1 flex-col overflow-hidden">
              {/* Surucucu White Header Toolbar */}
              <header className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8E5DD] bg-white px-4 py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  {/* Model Pill (matching Surucucu workspace.mode pill) */}
                  <div className="inline-flex items-center gap-2 rounded-xl bg-[#EBF2EE] px-3 py-1.5 text-xs border border-[#D8E5DD]">
                    <span className="h-2 w-2 rounded-full bg-[#2E7D32]" />
                    <Cpu className="h-3.5 w-3.5 text-[#0B3D2E]" />
                    <select
                      value={selectedModel}
                      onChange={(e) => setSelectedModel(e.target.value)}
                      className="bg-transparent font-bold text-[#0B3D2E] focus:outline-none"
                    >
                      {availableModels.map((m) => (
                        <option key={m} value={m} className="bg-white text-[#1A1A1A]">
                          {m}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* Thinking Effort Pill */}
                  <div className="inline-flex items-center gap-1.5 rounded-xl bg-[#EBF2EE] px-3 py-1.5 text-xs border border-[#D8E5DD]">
                    <Sparkles className="h-3.5 w-3.5 text-[#2E7D32]" />
                    <span className="text-[#4A6356] font-medium">Thinking:</span>
                    <select
                      value={reasoningEffort}
                      onChange={(e) => setReasoningEffort(e.target.value)}
                      className="bg-transparent font-bold text-[#0B3D2E] focus:outline-none"
                    >
                      <option value="low" className="bg-white">Rápido (Low)</option>
                      <option value="medium" className="bg-white">Equilibrado (Medium)</option>
                      <option value="high" className="bg-white">Profundo (High)</option>
                    </select>
                  </div>

                  {/* Pinned Agent Pill */}
                  <div className="inline-flex items-center gap-1.5 rounded-xl bg-[#EBF2EE] px-3 py-1.5 text-xs border border-[#D8E5DD]">
                    <Bot className="h-3.5 w-3.5 text-[#0B3D2E]" />
                    <select
                      value={pinnedAgentId}
                      onChange={(e) => setPinnedAgentId(e.target.value)}
                      className="bg-transparent font-semibold text-[#0B3D2E] focus:outline-none"
                    >
                      <option value="" className="bg-white">
                        Orquestração Automática
                      </option>
                      {agents.map((a) => (
                        <option key={a.id} value={a.id} className="bg-white">
                          Agente: {a.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  {/* Web Search Toggle Pill */}
                  <button
                    type="button"
                    onClick={() => setWebSearchEnabled(!webSearchEnabled)}
                    className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                      webSearchEnabled
                        ? 'border-[#2E7D32]/40 bg-[#EBF2EE] text-[#0B3D2E]'
                        : 'border-[#D8E5DD] bg-white text-[#8BA196] hover:text-[#4A6356]'
                    }`}
                    title="Ativa/desativa pesquisa web em tempo real e leitura de links"
                  >
                    <span
                      className={`h-2 w-2 rounded-full ${
                        webSearchEnabled ? 'bg-[#2E7D32]' : 'bg-[#CCD6CF]'
                      }`}
                    />
                    <Globe className="h-3.5 w-3.5" />
                    Busca Web
                  </button>
                </div>

                <button
                  onClick={() => setShowSplitBrain(!showSplitBrain)}
                  className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-bold transition ${
                    showSplitBrain
                      ? 'border-[#2E7D32]/30 bg-[#EBF2EE] text-[#0B3D2E]'
                      : 'border-[#D8E5DD] bg-white text-[#4A6356] hover:text-[#0B3D2E]'
                  }`}
                >
                  {showSplitBrain ? (
                    <>
                      <PanelRightClose className="h-4 w-4 text-[#2E7D32]" /> Ocultar Mapa
                    </>
                  ) : (
                    <>
                      <PanelRightOpen className="h-4 w-4 text-[#2E7D32]" /> Mapa do Cérebro
                    </>
                  )}
                </button>
              </header>

              {/* Chat Messages Scroll Container */}
              <div className="flex-1 overflow-y-auto px-4 py-6 md:px-8">
                {messages.length === 0 ? (
                  <div className="mx-auto flex max-w-3xl flex-col items-center justify-center py-8">
                    <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-[#0B3D2E] text-[#A7D17F] shadow-md">
                      <Brain className="h-7 w-7" />
                    </div>
                    <h1 className="text-center text-2xl font-extrabold tracking-tight text-[#0B3D2E]">
                      {currentTenant?.name || 'Henning E-commerce'}
                    </h1>
                    <p className="mt-2 max-w-xl text-center text-sm text-[#4A6356] leading-relaxed">
                      {currentTenant?.workspace_type === 'personal_career'
                        ? `Seu Mentor Neural pessoal (${selectedModel}) conectado ao seu GitHub, LinkedIn/CV e Memória Compartilhada.`
                        : `Converse com todo o poder analítico do ${selectedModel} integrado aos seus Agentes, Memória Compartilhada, SQL e MCPs.`}
                    </p>

                    <div className="mt-8 grid w-full gap-3 md:grid-cols-2">
                      {activeStarters.map((sp, i) => (
                        <button
                          key={i}
                          onClick={() => handleSend(sp.prompt)}
                          className="group flex flex-col items-start rounded-2xl border border-[#D8E5DD] bg-white p-4 text-left shadow-2xs hover:border-[#2E7D32] hover:bg-[#FCFDFC] transition"
                        >
                          <span className="rounded-full bg-[#EBF2EE] px-2.5 py-0.5 text-[11px] font-bold text-[#0B3D2E]">
                            {sp.badge}
                          </span>
                          <span className="mt-2 text-sm font-bold text-[#0B3D2E] group-hover:text-[#2E7D32]">
                            {sp.title}
                          </span>
                          <span className="mt-1 line-clamp-2 text-xs text-[#4A6356]">
                            {sp.prompt}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="mx-auto max-w-3xl space-y-5">
                    {messages.map((msg) => (
                      <div
                        key={msg.id}
                        className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                      >
                        {msg.role === 'user' ? (
                          /* Surucucu bubbleUser: Verde Amazônia #0B3D2E, 18px radius, bottom-right 4px */
                          <div className="max-w-[85%] rounded-[18px] rounded-br-[4px] bg-[#0B3D2E] px-4 py-3 text-sm text-white shadow-xs">
                            <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                          </div>
                        ) : (
                          /* Surucucu bubbleBot: Pure White #FFFFFF, #D8E5DD border, 18px radius, bottom-left 4px */
                          <div className="w-full rounded-[18px] rounded-bl-[4px] border border-[#D8E5DD] bg-white p-4 md:p-5 shadow-2xs">
                            <div className="mb-2.5 flex flex-wrap items-center gap-2">
                              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#EBF2EE] px-2.5 py-0.5 text-[11px] font-bold text-[#0B3D2E]">
                                <Brain className="h-3 w-3 text-[#2E7D32]" /> {msg.model_used || selectedModel}
                              </span>
                              {(msg.active_agents || []).map((agName) => (
                                <span
                                  key={agName}
                                  className="inline-flex items-center gap-1 rounded-full bg-[#FCF9F4] px-2.5 py-0.5 text-[11px] font-semibold text-[#0B3D2E] border border-[#E8DCC6]"
                                >
                                  <Bot className="h-3 w-3 text-[#2E7D32]" /> {agName}
                                </span>
                              ))}
                            </div>

                            {msg.thinking_summary && (
                              <ThinkingAccordion
                                text={msg.thinking_summary}
                                isStreaming={msg.isStreaming}
                              />
                            )}

                            {(msg.ui_blocks || []).map((blk, idx) => (
                              <RichUIBlockRenderer
                                key={idx}
                                block={blk}
                                tenantId={tenantId}
                              />
                            ))}

                            {msg.content ? (
                              <div className="markdown-body text-sm">
                                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                                  {msg.content}
                                </ReactMarkdown>
                              </div>
                            ) : msg.isStreaming ? (
                              <div className="flex items-center gap-2 text-xs font-medium text-[#4A6356]">
                                <span className="h-2 w-2 animate-ping rounded-full bg-[#2E7D32]" />
                                Elaborando análise...
                              </div>
                            ) : null}
                          </div>
                        )}
                      </div>
                    ))}
                    <div ref={chatEndRef} />
                  </div>
                )}
              </div>

              {/* Surucucu Composer Bar (#FFFFFF bar + #F3F6F4 pill input + #2E7D32 send button) */}
              <div className="border-t border-[#D8E5DD] bg-white px-4 py-3 shadow-2xs">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    handleSend();
                  }}
                  className="mx-auto flex max-w-3xl items-end gap-2.5"
                >
                  <textarea
                    rows={2}
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        handleSend();
                      }
                    }}
                    placeholder="Converse com o Cérebro, peça gráficos, tabelas, relatórios PDF/XLSX ou acione seus agentes..."
                    className="max-h-36 flex-1 resize-none rounded-[22px] border-2 border-[#CCD6CF] bg-[#F3F6F4] px-4 py-2.5 text-sm text-[#1A1A1A] placeholder:text-[#8BA196] focus:border-[#2E7D32] focus:bg-white focus:outline-none transition"
                  />
                  <button
                    type="submit"
                    disabled={isStreaming || !input.trim()}
                    className="inline-flex h-11 items-center gap-1.5 rounded-full bg-[#2E7D32] px-5 text-xs font-bold text-white shadow-sm hover:bg-[#256628] disabled:bg-[#E8ECE9] disabled:text-[#8BA196] disabled:shadow-none transition"
                  >
                    <Send className="h-4 w-4" />
                    {isStreaming ? 'Pensando...' : 'Enviar'}
                  </button>
                </form>
              </div>
            </div>

            {/* Right Split-View Organic Brain Map */}
            {showSplitBrain && (
              <div className="hidden w-[430px] shrink-0 border-l border-[#D8E5DD] lg:flex xl:w-[490px]">
                <OrganicBrainMap
                  tenantId={tenantId}
                  graph={brainGraph}
                  liveEvents={liveEvents}
                  activeNodeIds={activeNodeIds}
                  activeEdgeKeys={activeEdgeKeys}
                  isThinking={isStreaming}
                  compact
                  onRefresh={() => refreshWorkspaceData(tenantId)}
                />
              </div>
            )}
          </div>
        )}
      </main>

      {/* Create New Multi-Tenant Workspace Modal (Surucucu Dialog Style) */}
      {showNewTenant && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0D211A]/55 p-4 backdrop-blur-xs">
          <form
            onSubmit={handleCreateTenant}
            className="w-full max-w-md rounded-[22px] border border-[#D8E5DD] bg-white p-6 shadow-xl"
          >
            <h3 className="text-lg font-extrabold text-[#0B3D2E]">
              Novo Workspace Multi-Tenant
            </h3>
            <p className="mt-1 text-xs text-[#4A6356] leading-relaxed">
              Seus dados, agentes, memórias e credenciais MCP são isolados por PostgreSQL RLS.
            </p>
            <div className="mt-4 space-y-3.5 text-xs">
              <div>
                <label className="font-bold text-[#0B3D2E]">Tipo de Ambiente (Domain Pack)</label>
                <div className="mt-1.5 grid grid-cols-3 gap-2">
                  {[
                    { id: 'ecommerce', label: 'E-commerce' },
                    { id: 'personal_career', label: 'Pessoal & Carreira' },
                    { id: 'custom', label: 'Personalizado' },
                  ].map((opt) => (
                    <button
                      type="button"
                      key={opt.id}
                      onClick={() => {
                        setNewTenantType(opt.id as 'ecommerce' | 'personal_career' | 'custom');
                        if (opt.id === 'personal_career') {
                          setNewTenantSegment('Carreira Tech, GitHub & LinkedIn');
                        } else if (opt.id === 'ecommerce') {
                          setNewTenantSegment('Omnichannel E-commerce');
                        } else {
                          setNewTenantSegment('Workspace Geral');
                        }
                      }}
                      className={`rounded-xl border px-2.5 py-2 text-xs font-bold transition ${
                        newTenantType === opt.id
                          ? 'border-[#2E7D32] bg-[#EBF2EE] text-[#0B3D2E]'
                          : 'border-[#D8E5DD] bg-[#F7F9F8] text-[#4A6356]'
                      }`}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <label className="font-bold text-[#0B3D2E]">Nome do Workspace</label>
                <input
                  required
                  value={newTenantName}
                  onChange={(e) => setNewTenantName(e.target.value)}
                  placeholder={newTenantType === 'personal_career' ? 'Ex: Carreira Erik' : 'Ex: NaturaViva Suplementos'}
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2.5 text-sm text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                />
              </div>
              <div>
                <label className="font-bold text-[#0B3D2E]">Segmento / Foco</label>
                <input
                  required
                  value={newTenantSegment}
                  onChange={(e) => setNewTenantSegment(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2.5 text-sm text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                />
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowNewTenant(false)}
                className="rounded-xl border border-[#D8E5DD] px-4 py-2 text-xs font-bold text-[#4A6356] hover:bg-[#F3F6F4]"
              >
                Cancelar
              </button>
              <button
                type="submit"
                className="inline-flex items-center gap-1 rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white hover:bg-[#256628]"
              >
                <Plus className="h-3.5 w-3.5" /> Criar Workspace
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
