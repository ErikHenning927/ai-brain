export const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

export async function apiFetch<T>(
  path: string,
  tenantId: string,
  options: RequestInit = {}
): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      'X-Tenant-ID': tenantId,
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return res.json();
}

export function resolveExportUrl(downloadUrl: string): string {
  if (downloadUrl.startsWith('http')) return downloadUrl;
  return `${API_BASE}${downloadUrl}`;
}

export async function streamBrainChat(params: {
  tenantId: string;
  message: string;
  conversationId?: string | null;
  model: string;
  reasoningEffort: string;
  pinnedAgentId?: string | null;
  webSearchEnabled?: boolean;
  onEvent: (ev: any) => void;
  signal?: AbortSignal;
}): Promise<void> {
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Tenant-ID': params.tenantId,
    },
    body: JSON.stringify({
      message: params.message,
      conversation_id: params.conversationId || null,
      model: params.model,
      reasoning_effort: params.reasoningEffort,
      pinned_agent_id: params.pinnedAgentId || null,
      web_search_enabled: params.webSearchEnabled ?? true,
    }),
    signal: params.signal,
  });

  if (!res.ok || !res.body) {
    throw new Error(`Stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split('\n\n');
    buffer = parts.pop() || '';

    for (const part of parts) {
      const line = part
        .split('\n')
        .find((l) => l.startsWith('data: '));
      if (!line) continue;
      try {
        const parsed = JSON.parse(line.slice(6));
        params.onEvent(parsed);
      } catch {
        // ignore malformed chunk
      }
    }
  }
}
