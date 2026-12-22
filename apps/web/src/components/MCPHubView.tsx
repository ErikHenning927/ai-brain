import React, { useState } from 'react';
import {
  Briefcase,
  CheckCircle2,
  Clock,
  FileUp,
  Github,
  Globe,
  KeyRound,
  Linkedin,
  Lock,
  Mail,
  Plug,
  Radio,
  Send,
  ShoppingBag,
  Store,
} from 'lucide-react';
import { MCPItem } from '../types';
import { API_BASE, apiFetch } from '../lib/api';

interface Props {
  tenantId: string;
  workspaceType?: string;
  mcps: MCPItem[];
  onChanged: () => void;
}

export const MCPHubView: React.FC<Props> = ({
  tenantId,
  workspaceType = 'ecommerce',
  mcps,
  onChanged,
}) => {
  const [configuring, setConfiguring] = useState<MCPItem | null>(null);
  const [publicFields, setPublicFields] = useState<Record<string, string>>({});
  const [secretFields, setSecretFields] = useState<Record<string, string>>({});
  const [testOutput, setTestOutput] = useState<{ id: string; data: any } | null>(null);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // LinkedIn / CV Importer Modal state
  const [showLinkedinImport, setShowLinkedinImport] = useState(false);
  const [liFile, setLiFile] = useState<File | null>(null);
  const [liProfileUrl, setLiProfileUrl] = useState('');
  const [liPastedText, setLiPastedText] = useState('');
  const [liImporting, setLiImporting] = useState(false);
  const [liMsg, setLiMsg] = useState('');

  const openConfig = (m: MCPItem) => {
    setConfiguring(m);
    const pub: Record<string, string> = {};
    Object.entries(m.config_public || {}).forEach(([k, v]) => {
      pub[k] = String(v ?? '');
    });
    if (m.provider === 'github') {
      pub.username = pub.username || '';
      setSecretFields({ personal_access_token: '' });
    } else if (m.provider === 'linkedin') {
      pub.profile_url = pub.profile_url || '';
      pub.headline = pub.headline || '';
      setSecretFields({});
    } else if (m.provider === 'email') {
      pub.account = pub.account || 'ops@loja.com.br';
      pub.imap_host = pub.imap_host || 'imap.gmail.com';
      setSecretFields({ imap_host: pub.imap_host, smtp_host: 'smtp.gmail.com', username: pub.account, password: '' });
    } else if (m.provider === 'telegram') {
      pub.bot_username = pub.bot_username || '@MeuBot';
      pub.default_channel = pub.default_channel || 'Canal Principal';
      setSecretFields({ bot_token: '', default_chat_id: '' });
    } else if (m.provider === 'custom_mcp') {
      pub.endpoint_url = pub.endpoint_url || 'https://meu-mcp-server.com/sse';
      setSecretFields({ bearer_token: '' });
    } else {
      pub.account_name = pub.account_name || '';
      setSecretFields({ app_key: '', app_token: '' });
    }
    setPublicFields(pub);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!configuring) return;
    setSaving(true);
    try {
      const nonEmptySecrets = Object.fromEntries(
        Object.entries(secretFields).filter(([, v]) => v && v.trim() !== '')
      );
      const nextStatus =
        configuring.provider === 'github' && (publicFields.username?.trim() || Object.keys(nonEmptySecrets).length > 0)
          ? 'connected'
          : undefined;
      await apiFetch(`/api/mcps/${configuring.id}`, tenantId, {
        method: 'PUT',
        body: JSON.stringify({
          status: nextStatus,
          config_public: publicFields,
          secrets: Object.keys(nonEmptySecrets).length > 0 ? nonEmptySecrets : undefined,
        }),
      });
      setConfiguring(null);
      onChanged();
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (m: MCPItem) => {
    setTestingId(m.id);
    try {
      const res = await apiFetch<{ preview: any }>(`/api/mcps/${m.id}/test`, tenantId, {
        method: 'POST',
      });
      setTestOutput({ id: m.id, data: res.preview });
      onChanged();
    } finally {
      setTestingId(null);
    }
  };

  const handleLinkedinImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setLiImporting(true);
    setLiMsg('');
    try {
      const fd = new FormData();
      if (liFile) fd.append('file', liFile);
      fd.append('pasted_text', liPastedText);
      fd.append('profile_url', liProfileUrl);
      fd.append('doc_kind', 'linkedin_pdf');

      const res = await fetch(`${API_BASE}/api/mcps/linkedin/import`, {
        method: 'POST',
        headers: { 'X-Tenant-ID': tenantId },
        body: fd,
      });
      if (!res.ok) {
        const errTxt = await res.text();
        throw new Error(errTxt || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setLiMsg(`Importado com sucesso (${data.chars_extracted} caracteres salvos no Cérebro Compartilhado).`);
      setLiFile(null);
      setLiPastedText('');
      onChanged();
      setTimeout(() => {
        setShowLinkedinImport(false);
        setLiMsg('');
      }, 1200);
    } catch (err: any) {
      setLiMsg(err.message || 'Falha ao importar PDF/CV.');
    } finally {
      setLiImporting(false);
    }
  };

  const iconFor = (provider: string) => {
    if (provider === 'github') return <Github className="h-5 w-5" />;
    if (provider === 'linkedin') return <Linkedin className="h-5 w-5" />;
    if (provider === 'email') return <Mail className="h-5 w-5" />;
    if (provider === 'telegram') return <Send className="h-5 w-5" />;
    if (provider === 'vtex') return <Store className="h-5 w-5" />;
    if (provider === 'mercadolivre' || provider === 'shopee') return <ShoppingBag className="h-5 w-5" />;
    return <Globe className="h-5 w-5" />;
  };

  const careerDev = mcps.filter((m) => m.category === 'career_dev');
  const activeComms = mcps.filter((m) => m.category === 'communication' || m.category === 'custom');
  const commerceMkt = mcps.filter((m) => m.category === 'ecommerce' || m.category === 'marketplace');

  return (
    <div className="mx-auto max-w-6xl p-6">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-extrabold text-[#0B3D2E]">Conexões & Plugins MCP</h2>
          <p className="text-sm text-[#4A6356]">
            {workspaceType === 'personal_career'
              ? 'Conecte seu GitHub, importe seu LinkedIn/CV em PDF e gerencie seus canais pessoais com isolamento privado.'
              : 'Conecte canais de leitura e ação dos agentes. Credenciais protegidas em cofre criptografado isolado por workspace.'}
          </p>
        </div>
        <div className="inline-flex items-center gap-2 rounded-xl border border-[#B9D3C3] bg-[#EBF2EE] px-3.5 py-2 text-xs font-bold text-[#0B3D2E]">
          <Lock className="h-4 w-4 text-[#2E7D32]" /> Cofre KMS Multi-Tenant Ativo
        </div>
      </div>

      {/* Career & Engineering Section (GitHub + LinkedIn) */}
      {careerDev.length > 0 && (
        <>
          <h3 className="mb-3 flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wider text-[#0B3D2E]">
            <Briefcase className="h-3.5 w-3.5 text-[#2E7D32]" /> Carreira, Código & Portfólio (GitHub & LinkedIn)
          </h3>
          <div className="mb-8 grid gap-4 md:grid-cols-2">
            {careerDev.map((m) => (
              <div
                key={m.id}
                className="flex flex-col justify-between rounded-2xl border border-[#D8E5DD] bg-white p-5 shadow-2xs"
              >
                <div>
                  <div className="mb-3 flex items-start justify-between">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#0B3D2E] text-[#A7D17F]">
                      {iconFor(m.provider)}
                    </div>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                        m.status === 'connected'
                          ? 'bg-[#EBF2EE] text-[#2E7D32] border border-[#B9D3C3]'
                          : 'bg-[#F3F6F4] text-[#4A6356] border border-[#D8E5DD]'
                      }`}
                    >
                      <CheckCircle2 className="h-3 w-3" />
                      {m.status === 'connected' ? 'Conectado' : 'Aguardando Config.'}
                    </span>
                  </div>

                  <h4 className="text-base font-extrabold text-[#0B3D2E]">{m.name}</h4>
                  <p className="mt-1 text-xs text-[#4A6356] leading-relaxed">
                    {m.provider === 'github'
                      ? 'Lê repositórios reais, linguagens, READMEs e entregas via GitHub REST API.'
                      : 'A API pública do LinkedIn bloqueia leitura completa de perfil; importe o PDF do perfil ("Salvar como PDF") ou cole seu CV.'}
                  </p>

                  <div className="mt-2.5 space-y-1 text-xs text-[#4A6356]">
                    {Object.entries(m.config_public || {}).map(([k, v]) =>
                      v && k !== 'profile_excerpt' ? (
                        <div key={k} className="truncate">
                          <span className="font-semibold text-[#0B3D2E]">{k}:</span>{' '}
                          <span>{String(v)}</span>
                        </div>
                      ) : null
                    )}
                  </div>

                  <div className="mt-3 flex flex-wrap gap-1">
                    {m.capabilities.map((c) => (
                      <span
                        key={c}
                        className="rounded-md bg-[#EBF2EE] px-2 py-0.5 font-mono text-[10px] font-medium text-[#0B3D2E]"
                      >
                        {c}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[#EBF2EE] pt-3">
                  <button
                    onClick={() => handleTest(m)}
                    disabled={testingId === m.id}
                    className="inline-flex items-center gap-1 rounded-xl bg-[#2E7D32] px-3 py-1.5 text-xs font-bold text-white hover:bg-[#256628] transition"
                  >
                    <Radio className="h-3.5 w-3.5" />
                    {testingId === m.id ? 'Consultando...' : 'Testar Leitura'}
                  </button>

                  {m.provider === 'linkedin' ? (
                    <button
                      onClick={() => setShowLinkedinImport(true)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#2E7D32] bg-[#EBF2EE] px-3 py-1.5 text-xs font-bold text-[#0B3D2E] hover:bg-[#dce8e1]"
                    >
                      <FileUp className="h-3.5 w-3.5 text-[#2E7D32]" /> Importar PDF LinkedIn / CV
                    </button>
                  ) : (
                    <button
                      onClick={() => openConfig(m)}
                      className="inline-flex items-center gap-1 rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-1.5 text-xs font-bold text-[#0B3D2E] hover:bg-[#EBF2EE]"
                    >
                      <KeyRound className="h-3.5 w-3.5 text-[#2E7D32]" /> Configurar Token / User
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {/* Communication & Custom MCPs */}
      <h3 className="mb-3 text-xs font-extrabold uppercase tracking-wider text-[#0B3D2E]">
        Canais de Operação & Comunicação (Email, Telegram & Custom MCP)
      </h3>
      <div className="mb-8 grid gap-4 md:grid-cols-3">
        {activeComms.map((m) => (
          <div
            key={m.id}
            className="flex flex-col justify-between rounded-2xl border border-[#D8E5DD] bg-white p-5 shadow-2xs"
          >
            <div>
              <div className="mb-3 flex items-start justify-between">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#0B3D2E] text-[#A7D17F]">
                  {iconFor(m.provider)}
                </div>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold ${
                    m.status === 'connected' || m.status === 'simulated'
                      ? 'bg-[#EBF2EE] text-[#2E7D32] border border-[#B9D3C3]'
                      : 'bg-[#F3F6F4] text-[#4A6356] border border-[#D8E5DD]'
                  }`}
                >
                  <CheckCircle2 className="h-3 w-3" />
                  {m.status === 'connected'
                    ? 'Conectado (Live)'
                    : m.status === 'simulated'
                    ? 'Ativo (Sandbox)'
                    : 'Desconectado'}
                </span>
              </div>

              <h4 className="text-base font-extrabold text-[#0B3D2E]">{m.name}</h4>
              <div className="mt-2 space-y-1 text-xs text-[#4A6356]">
                {Object.entries(m.config_public || {}).map(([k, v]) =>
                  v ? (
                    <div key={k} className="truncate">
                      <span className="font-semibold text-[#0B3D2E]">{k}:</span>{' '}
                      <span>{String(v)}</span>
                    </div>
                  ) : null
                )}
              </div>

              <div className="mt-3 flex flex-wrap gap-1">
                {m.capabilities.map((c) => (
                  <span
                    key={c}
                    className="rounded-md bg-[#EBF2EE] px-2 py-0.5 font-mono text-[10px] font-medium text-[#0B3D2E]"
                  >
                    {c}
                  </span>
                ))}
              </div>
            </div>

            <div className="mt-4 flex items-center justify-between gap-2 border-t border-[#EBF2EE] pt-3">
              <button
                onClick={() => handleTest(m)}
                disabled={testingId === m.id}
                className="inline-flex items-center gap-1 rounded-xl bg-[#2E7D32] px-3 py-1.5 text-xs font-bold text-white hover:bg-[#256628] transition"
              >
                <Radio className="h-3.5 w-3.5" />
                {testingId === m.id ? 'Testando...' : 'Testar Pulso'}
              </button>
              <button
                onClick={() => openConfig(m)}
                className="inline-flex items-center gap-1 rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-1.5 text-xs font-bold text-[#0B3D2E] hover:bg-[#EBF2EE]"
              >
                <KeyRound className="h-3.5 w-3.5 text-[#2E7D32]" /> Configurar
              </button>
            </div>
          </div>
        ))}
      </div>

      {/* E-commerce & Marketplaces (hidden automatically in Career workspaces where none exist) */}
      {commerceMkt.length > 0 && (
        <>
          <h3 className="mb-3 text-xs font-extrabold uppercase tracking-wider text-[#4A6356]">
            Ecossistema E-commerce & Marketplaces (VTEX, Mercado Livre & Shopee)
          </h3>
          <div className="grid gap-4 md:grid-cols-3">
            {commerceMkt.map((m) => (
              <div
                key={m.id}
                className="flex flex-col justify-between rounded-2xl border border-[#D8E5DD] bg-[#EBF2EE]/55 p-5"
              >
                <div>
                  <div className="mb-3 flex items-start justify-between">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white text-[#0B3D2E] border border-[#D8E5DD]">
                      {iconFor(m.provider)}
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#FCF9F4] px-2.5 py-0.5 text-[11px] font-bold text-[#8C6D3F] border border-[#E8DCC6]">
                      <Clock className="h-3 w-3" /> Roadmap Pronto
                    </span>
                  </div>

                  <h4 className="text-base font-extrabold text-[#0B3D2E]">{m.name}</h4>
                  <p className="mt-1 text-xs text-[#4A6356] leading-relaxed">
                    Interface canônica de pedidos, catálogo/SKUs, taxas de repasse e reputação já mapeada no Cérebro Compartilhado.
                  </p>

                  <div className="mt-3 flex flex-wrap gap-1">
                    {m.capabilities.map((c) => (
                      <span
                        key={c}
                        className="rounded-md bg-white px-2 py-0.5 font-mono text-[10px] text-[#4A6356] border border-[#D8E5DD]"
                      >
                        {c}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-[#D8E5DD] pt-3">
                  <button
                    onClick={() => handleTest(m)}
                    className="inline-flex items-center gap-1 rounded-xl border border-[#D8E5DD] bg-white px-3 py-1.5 text-xs font-bold text-[#0B3D2E] hover:bg-[#EBF2EE]"
                  >
                    <Plug className="h-3.5 w-3.5 text-[#2E7D32]" /> Verificar Status
                  </button>
                  <button
                    onClick={() => openConfig(m)}
                    className="text-xs font-bold text-[#0B3D2E] hover:underline"
                  >
                    Pré-configurar
                  </button>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {/* Live MCP Test Output Drawer */}
      {testOutput && (
        <div className="mt-6 rounded-2xl border border-[#D8E5DD] bg-white p-4 shadow-sm">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-extrabold text-[#0B3D2E]">
              Retorno do Pulso MCP (Sinapse enviada ao Mapa do Cérebro)
            </span>
            <button
              onClick={() => setTestOutput(null)}
              className="text-xs font-bold text-[#4A6356] hover:text-[#0B3D2E]"
            >
              Fechar
            </button>
          </div>
          <pre className="max-h-60 overflow-auto rounded-xl bg-[#0D211A] p-3.5 font-mono text-[11px] text-[#F5F2EB]">
            {JSON.stringify(testOutput.data, null, 2)}
          </pre>
        </div>
      )}

      {/* LinkedIn PDF / CV Upload Modal */}
      {showLinkedinImport && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0D211A]/55 p-4 backdrop-blur-xs">
          <form
            onSubmit={handleLinkedinImport}
            className="w-full max-w-lg rounded-[20px] border border-[#D8E5DD] bg-white p-6 shadow-xl"
          >
            <h3 className="text-lg font-extrabold text-[#0B3D2E]">
              Importar Perfil do LinkedIn (PDF) ou Currículo
            </h3>
            <p className="mt-1 text-xs text-[#4A6356] leading-relaxed">
              No seu perfil do LinkedIn, clique em <strong>Recursos / Mais → Salvar como PDF</strong> e envie aqui — ou cole o texto do seu Sobre/Experiências abaixo para indexar no Cérebro Compartilhado.
            </p>

            {liMsg && (
              <div className="mt-3 rounded-xl border border-[#B9D3C3] bg-[#EBF2EE] p-2.5 text-xs font-semibold text-[#0B3D2E]">
                {liMsg}
              </div>
            )}

            <div className="mt-4 space-y-3 text-xs">
              <div>
                <label className="font-bold text-[#0B3D2E]">Arquivo PDF / TXT / MD do LinkedIn ou CV</label>
                <input
                  type="file"
                  accept=".pdf,.txt,.md"
                  onChange={(e) => setLiFile(e.target.files?.[0] || null)}
                  className="mt-1 block w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] p-2 text-xs text-[#1A1A1A]"
                />
              </div>

              <div>
                <label className="font-bold text-[#0B3D2E]">URL do Perfil (Opcional)</label>
                <input
                  value={liProfileUrl}
                  onChange={(e) => setLiProfileUrl(e.target.value)}
                  placeholder="https://www.linkedin.com/in/seu-perfil"
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-[#1A1A1A]"
                />
              </div>

              <div>
                <label className="font-bold text-[#0B3D2E]">Ou cole aqui Headline, Sobre e Experiências</label>
                <textarea
                  rows={5}
                  value={liPastedText}
                  onChange={(e) => setLiPastedText(e.target.value)}
                  placeholder="Cole textos extras, metas de vaga ou feedback que deseja cruzar com seu GitHub..."
                  className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-[#1A1A1A]"
                />
              </div>
            </div>

            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowLinkedinImport(false)}
                className="rounded-xl border border-[#D8E5DD] px-4 py-2 text-xs font-bold text-[#4A6356]"
              >
                Cancelar
              </button>
              <button
                disabled={liImporting || (!liFile && !liPastedText.trim())}
                type="submit"
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white hover:bg-[#256628] disabled:opacity-50"
              >
                <FileUp className="h-3.5 w-3.5" />
                {liImporting ? 'Indexando...' : 'Indexar no Cérebro'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Credential Vault Modal */}
      {configuring && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0D211A]/55 p-4 backdrop-blur-xs">
          <form
            onSubmit={handleSave}
            className="w-full max-w-lg rounded-[20px] border border-[#D8E5DD] bg-white p-6 shadow-xl"
          >
            <h3 className="text-lg font-extrabold text-[#0B3D2E]">
              Configurar {configuring.name}
            </h3>
            <p className="mt-1 text-xs text-[#4A6356]">
              {configuring.provider === 'github'
                ? 'Informe seu username do GitHub (repos públicos) e/ou um Personal Access Token para incluir repositórios privados.'
                : 'Salve configurações e credenciais reais criptografadas no cofre KMS deste workspace.'}
            </p>

            <div className="mt-4 space-y-3 text-xs">
              <div className="font-extrabold uppercase tracking-wider text-[#0B3D2E]">
                Configurações Públicas
              </div>
              {Object.entries(publicFields).map(([k, v]) => (
                <div key={k}>
                  <label className="font-semibold text-[#4A6356]">{k}</label>
                  <input
                    value={v}
                    onChange={(e) => setPublicFields({ ...publicFields, [k]: e.target.value })}
                    className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                  />
                </div>
              ))}

              {Object.keys(secretFields).length > 0 && (
                <>
                  <div className="pt-2 font-extrabold uppercase tracking-wider text-[#2E7D32]">
                    Credenciais Criptografadas (Cofre AES-256-GCM)
                  </div>
                  {Object.entries(secretFields).map(([k, v]) => (
                    <div key={k}>
                      <label className="font-semibold text-[#4A6356]">{k}</label>
                      <input
                        type="password"
                        value={v}
                        onChange={(e) => setSecretFields({ ...secretFields, [k]: e.target.value })}
                        placeholder={
                          configuring.has_credentials
                            ? '•••••••• (já salvo no cofre)'
                            : 'Opcional para conexão Live'
                        }
                        className="mt-1 w-full rounded-xl border border-[#D8E5DD] bg-[#F7F9F8] px-3 py-2 text-[#1A1A1A] focus:border-[#2E7D32] focus:bg-white focus:outline-none"
                      />
                    </div>
                  ))}
                </>
              )}
            </div>

            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setConfiguring(null)}
                className="rounded-xl border border-[#D8E5DD] px-4 py-2 text-xs font-bold text-[#4A6356] hover:bg-[#F3F6F4]"
              >
                Cancelar
              </button>
              <button
                disabled={saving}
                type="submit"
                className="rounded-xl bg-[#2E7D32] px-4 py-2 text-xs font-bold text-white hover:bg-[#256628]"
              >
                {saving ? 'Salvando...' : 'Salvar Conexão'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
