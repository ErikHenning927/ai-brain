import React, { useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  SortingState,
  useReactTable,
} from '@tanstack/react-table';
import {
  ArrowUpDown,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileText,
  Mail,
  Search,
  Send,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import {
  ApprovalBlock,
  ChartBlock,
  FileExportBlock,
  TableBlock,
  UIBlock,
} from '../types';
import { apiFetch, resolveExportUrl } from '../lib/api';
import { SURUCUCU_CHART_PALETTE } from '../theme';

function mapSeriesColor(color: string | undefined, idx: number): string {
  // Replace any legacy neon hex returned by the LLM with official Surucucu tones
  if (!color || ['#22d3ee', '#a855f7', '#ec4899', '#06b6d4', '#8b5cf6'].includes(color.toLowerCase())) {
    return SURUCUCU_CHART_PALETTE[idx % SURUCUCU_CHART_PALETTE.length];
  }
  return color;
}

function downloadClientCsv(filename: string, columns: { key: string; label: string }[], rows: Record<string, any>[]) {
  const header = columns.map((c) => `"${String(c.label).replace(/"/g, '""')}"`).join(',');
  const lines = rows.map((r) =>
    columns
      .map((c) => `"${String(r[c.key] ?? '').replace(/"/g, '""')}"`)
      .join(',')
  );
  const csvContent = '\uFEFF' + [header, ...lines].join('\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${filename}.csv`;
  a.click();
  URL.revokeObjectURL(url);
}

export const ChartBlockCard: React.FC<{ block: ChartBlock }> = ({ block }) => {
  const [mode, setMode] = useState<'area' | 'bar' | 'line'>(block.chart_type || 'area');

  const exportCols = useMemo(
    () => [{ key: block.x_key, label: block.x_key }, ...block.series.map((s) => ({ key: s.key, label: s.label }))],
    [block]
  );

  return (
    <div className="my-3.5 rounded-2xl border border-[#D8E5DD] bg-white p-4 shadow-xs">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="text-sm font-bold text-[#0B3D2E]">{block.title}</h4>
          {block.subtitle && <p className="text-xs text-[#4A6356]">{block.subtitle}</p>}
        </div>
        <div className="flex items-center gap-1.5">
          <div className="flex items-center rounded-xl bg-[#EBF2EE] p-0.5 border border-[#D8E5DD]">
            {(['area', 'bar', 'line'] as const).map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                  mode === m
                    ? 'bg-[#0B3D2E] text-white shadow-xs'
                    : 'text-[#4A6356] hover:text-[#0B3D2E]'
                }`}
              >
                {m === 'area' ? 'Área' : m === 'bar' ? 'Barras' : 'Linhas'}
              </button>
            ))}
          </div>
          <button
            onClick={() => downloadClientCsv(block.title.toLowerCase().replace(/\s+/g, '-'), exportCols, block.data)}
            className="inline-flex items-center gap-1 rounded-xl border border-[#D8E5DD] bg-[#F3F6F4] px-2.5 py-1 text-xs font-semibold text-[#0B3D2E] hover:bg-[#EBF2EE] transition"
            title="Exportar dados do gráfico em CSV"
          >
            <Download className="h-3.5 w-3.5 text-[#2E7D32]" /> CSV
          </button>
        </div>
      </div>

      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          {mode === 'bar' ? (
            <BarChart data={block.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E4EDE8" />
              <XAxis dataKey={block.x_key} stroke="#4A6356" fontSize={11} />
              <YAxis stroke="#4A6356" fontSize={11} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#FFFFFF',
                  borderColor: '#D8E5DD',
                  borderRadius: '0.85rem',
                  fontSize: '12px',
                  color: '#1A1A1A',
                  boxShadow: '0 4px 12px rgba(11,61,46,0.08)',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px', color: '#4A6356' }} />
              {block.series.map((s, idx) => (
                <Bar
                  key={s.key}
                  dataKey={s.key}
                  name={s.label}
                  fill={mapSeriesColor(s.color, idx)}
                  radius={[6, 6, 0, 0]}
                />
              ))}
            </BarChart>
          ) : mode === 'line' ? (
            <LineChart data={block.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E4EDE8" />
              <XAxis dataKey={block.x_key} stroke="#4A6356" fontSize={11} />
              <YAxis stroke="#4A6356" fontSize={11} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#FFFFFF',
                  borderColor: '#D8E5DD',
                  borderRadius: '0.85rem',
                  fontSize: '12px',
                  color: '#1A1A1A',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              {block.series.map((s, idx) => (
                <Line
                  key={s.key}
                  type="monotone"
                  dataKey={s.key}
                  name={s.label}
                  stroke={mapSeriesColor(s.color, idx)}
                  strokeWidth={2.5}
                  dot={{ r: 3.5 }}
                />
              ))}
            </LineChart>
          ) : (
            <AreaChart data={block.data} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E4EDE8" />
              <XAxis dataKey={block.x_key} stroke="#4A6356" fontSize={11} />
              <YAxis stroke="#4A6356" fontSize={11} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#FFFFFF',
                  borderColor: '#D8E5DD',
                  borderRadius: '0.85rem',
                  fontSize: '12px',
                  color: '#1A1A1A',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '12px' }} />
              {block.series.map((s, idx) => {
                const color = mapSeriesColor(s.color, idx);
                return (
                  <Area
                    key={s.key}
                    type="monotone"
                    dataKey={s.key}
                    name={s.label}
                    stroke={color}
                    fill={color}
                    fillOpacity={0.14}
                    strokeWidth={2.4}
                  />
                );
              })}
            </AreaChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
};

export const TableBlockCard: React.FC<{ block: TableBlock }> = ({ block }) => {
  const [sorting, setSorting] = useState<SortingState>([]);
  const [globalFilter, setGlobalFilter] = useState('');

  const columns = useMemo(
    () =>
      block.columns.map((col) => ({
        accessorKey: col.key,
        header: col.label,
        cell: (info: any) => {
          const val = info.getValue();
          const str = String(val ?? '');
          const upper = str.toUpperCase();
          if (upper.includes('CRÍTICO') || upper.includes('RUPTURA')) {
            return (
              <span className="rounded-full bg-[#FDE8E8] px-2.5 py-0.5 text-xs font-semibold text-[#C81E1E] border border-[#F8B4B4]">
                {str}
              </span>
            );
          }
          if (upper.includes('ALERTA') || upper.includes('ATENÇÃO')) {
            return (
              <span className="rounded-full bg-[#FEF3C7] px-2.5 py-0.5 text-xs font-semibold text-[#B45309] border border-[#FCD34D]">
                {str}
              </span>
            );
          }
          if (upper.includes('SAUDÁVEL')) {
            return (
              <span className="rounded-full bg-[#EBF2EE] px-2.5 py-0.5 text-xs font-semibold text-[#2E7D32] border border-[#B9D3C3]">
                {str}
              </span>
            );
          }
          return <span className="text-[#1A1A1A]">{str}</span>;
        },
      })),
    [block.columns]
  );

  const table = useReactTable({
    data: block.rows || [],
    columns,
    state: { sorting, globalFilter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  return (
    <div className="my-3.5 overflow-hidden rounded-2xl border border-[#D8E5DD] bg-white shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#D8E5DD] bg-[#F7F9F8] p-3.5">
        <div>
          <h4 className="text-sm font-bold text-[#0B3D2E]">{block.title}</h4>
          {block.subtitle && <p className="text-xs text-[#4A6356]">{block.subtitle}</p>}
        </div>
        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[#8BA196]" />
            <input
              value={globalFilter ?? ''}
              onChange={(e) => setGlobalFilter(e.target.value)}
              placeholder="Filtrar linhas..."
              className="rounded-xl border border-[#CCD6CF] bg-white py-1 pl-8 pr-2.5 text-xs text-[#1A1A1A] placeholder:text-[#8BA196] focus:border-[#2E7D32] focus:outline-none"
            />
          </div>
          <button
            onClick={() => downloadClientCsv(block.title.toLowerCase().replace(/\s+/g, '-'), block.columns, block.rows)}
            className="inline-flex items-center gap-1 rounded-xl border border-[#D8E5DD] bg-[#EBF2EE] px-2.5 py-1 text-xs font-semibold text-[#0B3D2E] hover:bg-[#dce8e1] transition"
          >
            <Download className="h-3.5 w-3.5 text-[#2E7D32]" /> CSV
          </button>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-[#F3F6F4] text-[#0B3D2E] uppercase">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((header) => (
                  <th
                    key={header.id}
                    onClick={header.column.getToggleSortingHandler()}
                    className="cursor-pointer select-none whitespace-nowrap px-3.5 py-2.5 font-bold hover:text-[#2E7D32]"
                  >
                    <div className="inline-flex items-center gap-1">
                      {flexRender(header.column.columnDef.header, header.getContext())}
                      <ArrowUpDown className="h-3 w-3 opacity-50" />
                    </div>
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-[#EBF2EE]">
            {table.getRowModel().rows.map((row) => (
              <tr key={row.id} className="hover:bg-[#F7F9F8] transition">
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="whitespace-nowrap px-3.5 py-2.5">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const FileExportCard: React.FC<{ block: FileExportBlock }> = ({ block }) => {
  const isPdf = block.format === 'pdf';
  const kb = Math.max(1, Math.round((block.size_bytes || 1024) / 1024));

  return (
    <div className="my-3.5 flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#D8E5DD] bg-[#EBF2EE]/75 p-4">
      <div className="flex items-center gap-3.5">
        <div
          className={`flex h-11 w-11 items-center justify-center rounded-xl border ${
            isPdf
              ? 'bg-[#0B3D2E] text-[#E8DCC6] border-[#0B3D2E]'
              : 'bg-white text-[#2E7D32] border-[#D8E5DD]'
          }`}
        >
          {isPdf ? <FileText className="h-5 w-5" /> : <FileSpreadsheet className="h-5 w-5" />}
        </div>
        <div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-bold text-[#0B3D2E]">{block.title}</span>
            <span className="rounded-md bg-white px-2 py-0.5 text-[10px] font-mono font-semibold uppercase text-[#2E7D32] border border-[#D8E5DD]">
              .{block.format}
            </span>
          </div>
          <p className="text-xs text-[#4A6356]">
            {block.filename} • {kb} KB {block.rows_count ? `• ${block.rows_count} registros` : ''}
          </p>
        </div>
      </div>

      <a
        href={resolveExportUrl(block.download_url)}
        download={block.filename}
        target="_blank"
        rel="noreferrer"
        className="inline-flex items-center gap-1.5 rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white shadow-sm hover:bg-[#256628] transition"
      >
        <Download className="h-4 w-4" /> Baixar {block.format.toUpperCase()}
      </a>
    </div>
  );
};

export const ApprovalBlockCard: React.FC<{
  block: ApprovalBlock;
  tenantId: string;
}> = ({ block, tenantId }) => {
  const [status, setStatus] = useState(block.status);
  const [recipient, setRecipient] = useState(block.payload?.recipient || '');
  const [subject, setSubject] = useState(block.payload?.subject || '');
  const [body, setBody] = useState(block.payload?.body || '');
  const [editing, setEditing] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleDecision = async (decision: 'approve' | 'reject') => {
    setLoading(true);
    try {
      const res = await apiFetch<{ status: 'approved' | 'rejected' }>(
        `/api/approvals/${block.approval_id}/decide`,
        tenantId,
        {
          method: 'POST',
          body: JSON.stringify({
            decision,
            edited_payload: { recipient, subject, body },
          }),
        }
      );
      setStatus(res.status);
      setEditing(false);
    } catch {
      // keep state
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="my-3.5 rounded-2xl border border-[#DFCFAE] bg-[#FCF9F4] p-4 shadow-xs">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0B3D2E] text-[#E8DCC6]">
            {block.provider === 'email' ? <Mail className="h-4 w-4" /> : <Send className="h-4 w-4" />}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-[#0B3D2E]">
                Co-Piloto MCP • {block.provider}
              </span>
              <span className="text-xs text-[#4A6356]">por {block.agent_name}</span>
            </div>
            <h4 className="text-sm font-bold text-[#1A1A1A]">{block.title}</h4>
          </div>
        </div>

        {status === 'pending' && (
          <span className="inline-flex items-center gap-1 rounded-full bg-[#E8DCC6]/60 px-2.5 py-0.5 text-xs font-semibold text-[#0B3D2E] border border-[#D4C3A3]">
            <ShieldAlert className="h-3.5 w-3.5 text-[#ED6C02]" /> Aguardando Aprovação
          </span>
        )}
        {status === 'approved' && (
          <span className="inline-flex items-center gap-1 rounded-full bg-[#EBF2EE] px-2.5 py-0.5 text-xs font-semibold text-[#2E7D32] border border-[#B9D3C3]">
            <CheckCircle2 className="h-3.5 w-3.5" /> Disparado via MCP
          </span>
        )}
        {status === 'rejected' && (
          <span className="inline-flex items-center gap-1 rounded-full bg-[#FDE8E8] px-2.5 py-0.5 text-xs font-semibold text-[#D32F2F] border border-[#F8B4B4]">
            <XCircle className="h-3.5 w-3.5" /> Cancelado
          </span>
        )}
      </div>

      <div className="space-y-2 rounded-xl border border-[#E5DEC9] bg-white p-3 text-xs">
        {editing ? (
          <>
            <div>
              <label className="text-[11px] font-semibold text-[#4A6356]">Destinatário / Canal</label>
              <input
                value={recipient}
                onChange={(e) => setRecipient(e.target.value)}
                className="mt-0.5 w-full rounded-lg border border-[#CCD6CF] bg-[#F7F9F8] px-2.5 py-1.5 text-[#1A1A1A] focus:border-[#2E7D32] focus:outline-none"
              />
            </div>
            <div>
              <label className="text-[11px] font-semibold text-[#4A6356]">Assunto</label>
              <input
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                className="mt-0.5 w-full rounded-lg border border-[#CCD6CF] bg-[#F7F9F8] px-2.5 py-1.5 text-[#1A1A1A] focus:border-[#2E7D32] focus:outline-none"
              />
            </div>
            <div>
              <label className="text-[11px] font-semibold text-[#4A6356]">Mensagem</label>
              <textarea
                rows={4}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                className="mt-0.5 w-full rounded-lg border border-[#CCD6CF] bg-[#F7F9F8] px-2.5 py-1.5 text-[#1A1A1A] focus:border-[#2E7D32] focus:outline-none"
              />
            </div>
          </>
        ) : (
          <>
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[#4A6356]">
              <span><strong className="text-[#0B3D2E]">Para:</strong> {recipient}</span>
              {subject && <span><strong className="text-[#0B3D2E]">Assunto:</strong> {subject}</span>}
            </div>
            <p className="whitespace-pre-wrap text-[#1A1A1A] leading-relaxed">{body}</p>
          </>
        )}
      </div>

      {status === 'pending' && (
        <div className="mt-3 flex items-center justify-end gap-2">
          <button
            onClick={() => setEditing(!editing)}
            className="rounded-xl border border-[#D8E5DD] bg-white px-3 py-1.5 text-xs font-semibold text-[#0B3D2E] hover:bg-[#EBF2EE]"
          >
            {editing ? 'Concluir Edição' : 'Editar Texto'}
          </button>
          <button
            disabled={loading}
            onClick={() => handleDecision('reject')}
            className="rounded-xl border border-[#F8B4B4] bg-[#FDE8E8] px-3 py-1.5 text-xs font-semibold text-[#D32F2F] hover:bg-[#fbd5d5]"
          >
            Cancelar
          </button>
          <button
            disabled={loading}
            onClick={() => handleDecision('approve')}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#2E7D32] px-4 py-1.5 text-xs font-bold text-white shadow-xs hover:bg-[#256628]"
          >
            <Send className="h-3.5 w-3.5" /> Aprovar & Enviar
          </button>
        </div>
      )}
    </div>
  );
};

export const RichUIBlockRenderer: React.FC<{ block: UIBlock; tenantId: string }> = ({
  block,
  tenantId,
}) => {
  switch (block.block_type) {
    case 'chart':
      return <ChartBlockCard block={block} />;
    case 'table':
      return <TableBlockCard block={block} />;
    case 'file_export':
      return <FileExportCard block={block} />;
    case 'approval':
      return <ApprovalBlockCard block={block} tenantId={tenantId} />;
    default:
      return null;
  }
};
