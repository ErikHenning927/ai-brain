import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import ForceGraph2D, { ForceGraphMethods } from 'react-force-graph-2d';
import {
  Activity,
  Brain,
  Moon,
  Plus,
  RefreshCw,
  Sparkles,
  Sun,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
import { BrainGraphData, BrainNode, NeuralEvent } from '../types';
import { apiFetch } from '../lib/api';

interface Props {
  tenantId: string;
  graph: BrainGraphData | null;
  liveEvents: NeuralEvent[];
  activeNodeIds: Set<string>;
  activeEdgeKeys: Set<string>;
  isThinking: boolean;
  compact?: boolean;
  onRefresh: () => void;
}

function surucucuNodeColor(node: BrainNode, darkCanvas: boolean): string {
  if (node.kind === 'brain') return darkCanvas ? '#2E7D32' : '#0B3D2E';
  if (node.kind === 'agent') {
    const raw = (node.color || '').toLowerCase();
    if (['#8b5cf6', '#a855f7', '#06b6d4', '#22d3ee', '#ec4899'].includes(raw)) {
      return darkCanvas ? '#A7D17F' : '#2E7D32';
    }
    if (raw === '#10b981') return '#2E7D32';
    if (raw === '#f59e0b') return '#B88946';
    return node.color || '#2E7D32';
  }
  if (node.kind === 'skill') return darkCanvas ? '#8BC34A' : '#558B2F';
  if (node.kind === 'datasource') return darkCanvas ? '#A7D17F' : '#0B3D2E';
  if (node.kind === 'mcp') {
    if (node.status === 'roadmap') return darkCanvas ? '#4A6356' : '#9EB0A6';
    return darkCanvas ? '#A7D17F' : '#2E7D32';
  }
  // Memory types in Surucucu earth & botanical harmony
  switch (node.memory_type) {
    case 'alert':
      return '#D97706';
    case 'supplier':
      return '#A67C46';
    case 'preference':
      return darkCanvas ? '#E8DCC6' : '#8C6D3F';
    case 'sku':
      return darkCanvas ? '#7CB342' : '#1F6E58';
    default:
      return darkCanvas ? '#8BA196' : '#4A6356';
  }
}

export const OrganicBrainMap: React.FC<Props> = ({
  tenantId,
  graph,
  liveEvents,
  activeNodeIds,
  activeEdgeKeys,
  isThinking,
  compact = false,
  onRefresh,
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const fgRef = useRef<ForceGraphMethods | undefined>(undefined);
  const [dims, setDims] = useState({ width: 520, height: 520 });
  const [darkCanvas, setDarkCanvas] = useState<boolean>(false); // Default calm Surucucu light mist
  const [selectedNode, setSelectedNode] = useState<BrainNode | null>(null);
  const [showAddMemory, setShowAddMemory] = useState(false);
  const [memLabel, setMemLabel] = useState('');
  const [memContent, setMemContent] = useState('');
  const [memType, setMemType] = useState('preference');
  const [savingMem, setSavingMem] = useState(false);

  useEffect(() => {
    if (!containerRef.current) return;
    const obs = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect;
        if (width > 40 && height > 40) {
          setDims({ width: Math.floor(width), height: Math.floor(height) });
        }
      }
    });
    obs.observe(containerRef.current);
    return () => obs.disconnect();
  }, []);

  useEffect(() => {
    if (!fgRef.current) return;
    const fg = fgRef.current;
    fg.d3Force('charge')?.strength(-215);
    fg.d3Force('link')?.distance((link: any) => {
      if (link.kind === 'agent_synapse') return 80;
      if (link.kind === 'skill_link') return 64;
      if (link.kind === 'memory_synapse') return 72;
      return 96;
    });
  }, [graph]);

  const graphClone = useMemo(() => {
    if (!graph) return { nodes: [], links: [] };
    return {
      nodes: graph.nodes.map((n) => ({
        ...n,
        resolvedColor: surucucuNodeColor(n, darkCanvas),
        ...(n.kind === 'brain' ? { fx: 0, fy: 0 } : {}),
      })),
      links: graph.links.map((l) => ({
        ...l,
        source: typeof l.source === 'object' ? l.source.id : l.source,
        target: typeof l.target === 'object' ? l.target.id : l.target,
      })),
    };
  }, [graph, darkCanvas]);

  const isEdgeActive = useCallback(
    (link: any) => {
      const s = typeof link.source === 'object' ? link.source.id : link.source;
      const t = typeof link.target === 'object' ? link.target.id : link.target;
      return activeEdgeKeys.has(`${s}->${t}`) || activeEdgeKeys.has(`${t}->${s}`);
    },
    [activeEdgeKeys]
  );

  const paintNode = useCallback(
    (node: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
      const x = node.x || 0;
      const y = node.y || 0;
      const r = node.radius || 10;
      const fillCol = node.resolvedColor || '#2E7D32';
      const isHot =
        activeNodeIds.has(node.id) ||
        (node.kind === 'brain' && isThinking) ||
        selectedNode?.id === node.id;

      // Soft botanical radial aura (calm, non-aggressive)
      const glowRadius = isHot ? r * 2.45 : r * 1.65;
      const grad = ctx.createRadialGradient(x, y, r * 0.2, x, y, glowRadius);
      grad.addColorStop(0, `${fillCol}44`);
      grad.addColorStop(0.55, `${fillCol}18`);
      grad.addColorStop(1, 'rgba(0, 0, 0, 0)');

      ctx.beginPath();
      ctx.arc(x, y, glowRadius, 0, 2 * Math.PI, false);
      ctx.fillStyle = grad;
      ctx.fill();

      // Active breathing ring
      if (isHot) {
        ctx.beginPath();
        ctx.arc(x, y, r * 1.42, 0, 2 * Math.PI, false);
        ctx.strokeStyle = darkCanvas ? '#A7D17F' : '#2E7D32';
        ctx.lineWidth = 1.6 / globalScale;
        ctx.stroke();
      }

      // Main neuron circle
      ctx.beginPath();
      ctx.arc(x, y, r, 0, 2 * Math.PI, false);
      if (node.status === 'roadmap') {
        ctx.fillStyle = darkCanvas ? '#132B22' : '#EBF2EE';
      } else {
        ctx.fillStyle = fillCol;
      }
      ctx.fill();
      ctx.lineWidth = (node.kind === 'brain' ? 2.4 : 1.4) / globalScale;
      ctx.strokeStyle = darkCanvas ? '#E8DCC6' : '#FFFFFF';
      ctx.stroke();

      // Label
      const fontSize = Math.max(9.5 / globalScale, Math.min(12, 11 / globalScale));
      if (globalScale > 0.55 || node.kind === 'brain' || node.kind === 'agent' || isHot) {
        const shortLabel =
          node.label.length > 26 ? `${node.label.slice(0, 25)}…` : node.label;
        ctx.font = `${node.kind === 'brain' || node.kind === 'agent' ? '700' : '600'} ${fontSize}px "Plus Jakarta Sans", sans-serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        ctx.fillStyle = darkCanvas
          ? node.status === 'roadmap'
            ? '#8BA196'
            : '#F5F2EB'
          : node.status === 'roadmap'
          ? '#6E8579'
          : '#0B3D2E';
        ctx.fillText(shortLabel, x, y + r + 3.5 / globalScale);
      }
    },
    [activeNodeIds, isThinking, selectedNode, darkCanvas]
  );

  const handleCreateMemory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!memLabel.trim() || !memContent.trim()) return;
    setSavingMem(true);
    try {
      await apiFetch('/api/brain/memories', tenantId, {
        method: 'POST',
        body: JSON.stringify({
          label: memLabel,
          content: memContent,
          node_type: memType,
          importance: 0.9,
        }),
      });
      setMemLabel('');
      setMemContent('');
      setShowAddMemory(false);
      onRefresh();
    } finally {
      setSavingMem(false);
    }
  };

  const handleDeleteMemory = async (memId: string) => {
    await apiFetch(`/api/brain/memories/${memId}`, tenantId, { method: 'DELETE' });
    setSelectedNode(null);
    onRefresh();
  };

  return (
    <div
      className={`relative flex h-full w-full flex-col overflow-hidden transition-colors ${
        darkCanvas ? 'bg-[#0D211A] text-[#F5F2EB]' : 'bg-[#F3F6F4] text-[#1A1A1A]'
      }`}
    >
      {/* Subtle botanical dot pattern */}
      <div
        className="pointer-events-none absolute inset-0 opacity-45"
        style={{
          backgroundImage: darkCanvas
            ? 'radial-gradient(circle at 50% 45%, rgba(46, 125, 50, 0.16), transparent 65%), radial-gradient(rgba(167, 209, 127, 0.14) 1px, transparent 1px)'
            : 'radial-gradient(circle at 50% 45%, rgba(46, 125, 50, 0.07), transparent 65%), radial-gradient(rgba(11, 61, 46, 0.11) 1px, transparent 1px)',
          backgroundSize: '100% 100%, 24px 24px',
        }}
      />

      {/* Top HUD Bar */}
      <div
        className={`relative z-10 flex items-center justify-between gap-2 border-b px-3.5 py-2.5 ${
          darkCanvas
            ? 'border-[#1E4336] bg-[#0B3D2E]/90'
            : 'border-[#D8E5DD] bg-white/95'
        }`}
      >
        <div className="flex items-center gap-2">
          <div
            className={`flex h-7 w-7 items-center justify-center rounded-lg ${
              darkCanvas
                ? 'bg-[#132B22] text-[#A7D17F]'
                : 'bg-[#EBF2EE] text-[#0B3D2E]'
            } ${isThinking ? 'ring-2 ring-[#2E7D32]' : ''}`}
          >
            <Brain className="h-4 w-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span
                className={`text-xs font-extrabold ${
                  darkCanvas ? 'text-[#F5F2EB]' : 'text-[#0B3D2E]'
                }`}
              >
                Mapa do Cérebro
              </span>
              {isThinking && (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#2E7D32] px-2 py-0.5 text-[10px] font-semibold text-white">
                  <Sparkles className="h-2.5 w-2.5" /> Sinapses Ativas
                </span>
              )}
            </div>
            {graph && (
              <p
                className={`text-[11px] ${
                  darkCanvas ? 'text-[#A7D17F]/80' : 'text-[#4A6356]'
                }`}
              >
                {graph.stats.agents} Agentes • {graph.stats.memories} Memórias • {graph.stats.synapses} Sinapses
              </p>
            )}
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            onClick={() => setDarkCanvas(!darkCanvas)}
            className={`rounded-lg border p-1.5 transition ${
              darkCanvas
                ? 'border-[#1E4336] bg-[#132B22] text-[#E8DCC6] hover:text-white'
                : 'border-[#D8E5DD] bg-[#F7F9F8] text-[#4A6356] hover:text-[#0B3D2E]'
            }`}
            title={darkCanvas ? 'Mudar para Fundo Claro Suave' : 'Mudar para Fundo Verde Amazônia Escuro'}
          >
            {darkCanvas ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
          <button
            onClick={() => setShowAddMemory(true)}
            className="inline-flex items-center gap-1 rounded-lg bg-[#2E7D32] px-2.5 py-1 text-xs font-bold text-white hover:bg-[#256628] transition"
          >
            <Plus className="h-3.5 w-3.5" /> Memória
          </button>
          <button
            onClick={onRefresh}
            className={`rounded-lg border p-1.5 ${
              darkCanvas
                ? 'border-[#1E4336] bg-[#132B22] text-[#8BA196] hover:text-white'
                : 'border-[#D8E5DD] bg-[#F7F9F8] text-[#4A6356] hover:text-[#0B3D2E]'
            }`}
            title="Recarregar topologia"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Legend pills */}
      <div
        className={`relative z-10 flex flex-wrap items-center gap-2.5 border-b px-3.5 py-1.5 text-[10px] font-medium ${
          darkCanvas
            ? 'border-[#1E4336] bg-[#0D211A]/80 text-[#E8DCC6]'
            : 'border-[#D8E5DD] bg-[#EBF2EE]/75 text-[#4A6356]'
        }`}
      >
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-[#0B3D2E] ring-1 ring-[#A7D17F]" /> Cérebro</span>
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-[#2E7D32]" /> Agentes</span>
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-[#689F38]" /> Skills</span>
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-[#A67C46]" /> Memória</span>
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-[#0B3D2E]" /> Fontes SQL</span>
        <span className="inline-flex items-center gap-1"><i className="h-2 w-2 rounded-full bg-[#9EB0A6]" /> MCPs</span>
      </div>

      {/* Canvas Graph Area */}
      <div ref={containerRef} className="relative flex-1 overflow-hidden">
        {graph && (
          <ForceGraph2D
            ref={fgRef}
            width={dims.width}
            height={dims.height}
            graphData={graphClone}
            backgroundColor="rgba(0,0,0,0)"
            nodeCanvasObject={paintNode}
            nodePointerAreaPaint={(node: any, color, ctx) => {
              ctx.fillStyle = color;
              ctx.beginPath();
              ctx.arc(node.x || 0, node.y || 0, (node.radius || 10) + 5, 0, 2 * Math.PI, false);
              ctx.fill();
            }}
            onNodeClick={(node: any) => setSelectedNode(node as BrainNode)}
            linkColor={(link: any) =>
              isEdgeActive(link)
                ? darkCanvas
                  ? '#A7D17F'
                  : '#2E7D32'
                : darkCanvas
                ? 'rgba(167, 209, 127, 0.25)'
                : 'rgba(11, 61, 46, 0.18)'
            }
            linkWidth={(link: any) => (isEdgeActive(link) ? 2.5 : 1.15)}
            linkCurvature={0.18}
            linkDirectionalParticles={(link: any) =>
              isEdgeActive(link) ? 4 : link.kind === 'agent_synapse' ? 1 : 0
            }
            linkDirectionalParticleWidth={(link: any) => (isEdgeActive(link) ? 3.2 : 1.8)}
            linkDirectionalParticleSpeed={(link: any) => (isEdgeActive(link) ? 0.012 : 0.003)}
            linkDirectionalParticleColor={() => (darkCanvas ? '#A7D17F' : '#2E7D32')}
            cooldownTicks={140}
          />
        )}

        {/* Selected Neuron Inspector Card */}
        {selectedNode && (
          <div className="absolute right-3 top-3 z-20 w-72 max-w-[90%] rounded-2xl border border-[#D8E5DD] bg-white p-3.5 text-[#1A1A1A] shadow-lg">
            <div className="mb-2 flex items-start justify-between gap-2">
              <div>
                <span className="inline-block rounded-md bg-[#EBF2EE] px-2 py-0.5 text-[10px] font-bold uppercase text-[#0B3D2E]">
                  {selectedNode.kind}
                </span>
                <h4 className="mt-1 text-sm font-bold text-[#0B3D2E]">{selectedNode.label}</h4>
                <p className="text-[11px] text-[#4A6356]">{selectedNode.sublabel}</p>
              </div>
              <button
                onClick={() => setSelectedNode(null)}
                className="rounded-lg p-1 text-[#4A6356] hover:bg-[#EBF2EE] hover:text-[#0B3D2E]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="max-h-52 space-y-2 overflow-y-auto border-t border-[#D8E5DD] pt-2.5 text-xs text-[#1A1A1A]">
              {selectedNode.details?.content && (
                <p className="leading-relaxed">{selectedNode.details.content}</p>
              )}
              {selectedNode.details?.description && (
                <p className="leading-relaxed">{selectedNode.details.description}</p>
              )}
              {selectedNode.details?.system_prompt && (
                <div>
                  <span className="text-[10px] font-bold uppercase text-[#4A6356]">System Prompt:</span>
                  <p className="mt-0.5 rounded-lg bg-[#F3F6F4] p-2 text-[11px] text-[#1A1A1A] border border-[#D8E5DD]">
                    {selectedNode.details.system_prompt}
                  </p>
                </div>
              )}
              {selectedNode.details?.capabilities && (
                <div>
                  <span className="text-[10px] font-bold uppercase text-[#4A6356]">Capacidades MCP:</span>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {selectedNode.details.capabilities.map((cap: string) => (
                      <span key={cap} className="rounded bg-[#EBF2EE] px-1.5 py-0.5 font-mono text-[10px] text-[#0B3D2E]">
                        {cap}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {selectedNode.details?.source_mcp && (
                <p className="text-[11px] font-semibold text-[#2E7D32]">
                  Origem sensorial: MCP <strong>{selectedNode.details.source_mcp.toUpperCase()}</strong>
                </p>
              )}
            </div>

            {selectedNode.kind === 'memory' && (
              <div className="mt-3 flex justify-end border-t border-[#D8E5DD] pt-2">
                <button
                  onClick={() => handleDeleteMemory(selectedNode.id)}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#FDE8E8] px-2.5 py-1 text-[11px] font-semibold text-[#D32F2F] hover:bg-[#fbd5d5]"
                >
                  <Trash2 className="h-3 w-3" /> Esquecer Memória
                </button>
              </div>
            )}
          </div>
        )}

        {/* Inject Shared Memory Modal */}
        {showAddMemory && (
          <div className="absolute inset-0 z-30 flex items-center justify-center bg-[#0D211A]/55 p-4 backdrop-blur-xs">
            <form
              onSubmit={handleCreateMemory}
              className="w-full max-w-md rounded-2xl border border-[#D8E5DD] bg-white p-5 text-[#1A1A1A] shadow-xl"
            >
              <div className="mb-3 flex items-center justify-between">
                <h4 className="text-sm font-extrabold text-[#0B3D2E]">
                  Nova Memória no Cérebro Compartilhado
                </h4>
                <button
                  type="button"
                  onClick={() => setShowAddMemory(false)}
                  className="text-[#4A6356] hover:text-[#0B3D2E]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
              <div className="space-y-2.5 text-xs">
                <div>
                  <label className="font-semibold text-[#0B3D2E]">Tipo de Memória</label>
                  <select
                    value={memType}
                    onChange={(e) => setMemType(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-2.5 py-2 text-[#1A1A1A]"
                  >
                    <option value="preference">Regra / Preferência do Lojista</option>
                    <option value="supplier">Fornecedor / Compras</option>
                    <option value="sku">Produto / SKU</option>
                    <option value="alert">Alerta Operacional</option>
                    <option value="fact">Fato Geral de Negócio</option>
                  </select>
                </div>
                <div>
                  <label className="font-semibold text-[#0B3D2E]">Título Curto</label>
                  <input
                    required
                    value={memLabel}
                    onChange={(e) => setMemLabel(e.target.value)}
                    placeholder="Ex: Meta ROAS mínimo Black Friday 3.5x"
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-2.5 py-2 text-[#1A1A1A]"
                  />
                </div>
                <div>
                  <label className="font-semibold text-[#0B3D2E]">Conteúdo Compartilhado</label>
                  <textarea
                    required
                    rows={3}
                    value={memContent}
                    onChange={(e) => setMemContent(e.target.value)}
                    placeholder="Descreva a regra, contexto de SKU ou acordo comercial..."
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-2.5 py-2 text-[#1A1A1A]"
                  />
                </div>
              </div>
              <div className="mt-4 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddMemory(false)}
                  className="rounded-xl border border-[#D8E5DD] px-3.5 py-1.5 text-xs font-semibold text-[#4A6356]"
                >
                  Cancelar
                </button>
                <button
                  disabled={savingMem}
                  type="submit"
                  className="rounded-xl bg-[#2E7D32] px-4 py-1.5 text-xs font-bold text-white hover:bg-[#256628]"
                >
                  {savingMem ? 'Gravando...' : 'Gravar no Cérebro'}
                </button>
              </div>
            </form>
          </div>
        )}
      </div>

      {/* Bottom Live Synaptic Pulse Ticker */}
      <div
        className={`relative z-10 border-t px-3.5 py-2 ${
          compact ? 'max-h-28' : 'max-h-36'
        } overflow-y-auto ${
          darkCanvas
            ? 'border-[#1E4336] bg-[#0B3D2E]/95'
            : 'border-[#D8E5DD] bg-white'
        }`}
      >
        <div
          className={`mb-1 flex items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider ${
            darkCanvas ? 'text-[#A7D17F]' : 'text-[#2E7D32]'
          }`}
        >
          <Activity className="h-3 w-3" /> Comunicação Sináptica em Tempo Real
        </div>
        {liveEvents.length === 0 ? (
          <p className={`text-[11px] ${darkCanvas ? 'text-[#8BA196]' : 'text-[#8BA196]'}`}>
            Envie uma mensagem no chat ou teste um MCP para ver o cérebro e os agentes conversando.
          </p>
        ) : (
          <div className="space-y-1">
            {liveEvents.slice(0, 6).map((ev, idx) => (
              <div key={`${ev.ts}-${idx}`} className="flex items-start gap-1.5 text-[11px]">
                <Zap
                  className={`mt-0.5 h-3 w-3 shrink-0 ${
                    darkCanvas ? 'text-[#A7D17F]' : 'text-[#2E7D32]'
                  }`}
                />
                <div className="truncate">
                  <span
                    className={`font-semibold ${
                      darkCanvas ? 'text-[#F5F2EB]' : 'text-[#0B3D2E]'
                    }`}
                  >
                    {ev.label}
                  </span>
                  {ev.detail && (
                    <span
                      className={`ml-1.5 ${
                        darkCanvas ? 'text-[#E8DCC6]/75' : 'text-[#4A6356]'
                      }`}
                    >
                      — {ev.detail}
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
