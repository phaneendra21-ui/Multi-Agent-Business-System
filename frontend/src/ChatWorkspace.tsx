import { ChangeEvent, FormEvent, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  ArrowUp,
  Briefcase,
  Check,
  Copy,
  FileSpreadsheet,
  FlaskConical,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Square,
  Trash2,
  X,
} from 'lucide-react';

type Data = Record<string, any>;
export type ChatTarget = { analysis_id?: number; report_id?: number; sample_slug?: string };
type Api = (path: string, init?: RequestInit) => Promise<Response>;
type Message = {
  id: number;
  role: string;
  content: string;
  status: string;
  error: string;
  request_id?: string;
  context_label: string;
  created_at?: string;
};
type Conversation = {
  id: number;
  title: string;
  analysis_id: number | null;
  report_id: number | null;
  sample_slug: string | null;
  response_mode: string;
  context_label: string;
  created_at?: string;
  updated_at?: string;
  messages?: Message[];
};

const contextKey = (c: ChatTarget | Conversation | null) =>
  c?.sample_slug ? 's:' + c.sample_slug : c?.report_id ? 'r:' + c.report_id : c?.analysis_id ? 'a:' + c.analysis_id : '';

function selection(key: string): ChatTarget {
  const [kind, id] = key.split(':');
  return kind === 's' ? { sample_slug: id } : kind === 'r' ? { report_id: Number(id) } : kind === 'a' ? { analysis_id: Number(id) } : {};
}

function setHash(id?: number) {
  window.history.replaceState(null, '', window.location.pathname + window.location.search + (id ? '#chat/' + id : '#chat'));
}

function dateBucket(iso?: string): string {
  if (!iso) return 'Recent';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return 'Recent';
  const today = new Date();
  const startToday = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
  const startItem = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((startToday - startItem) / 86400000);
  if (diffDays <= 0) return 'Today';
  if (diffDays === 1) return 'Yesterday';
  if (diffDays <= 7) return 'Previous 7 days';
  return 'Older';
}

function renderInlineRich(line: string): React.ReactNode {
  const parts = line.split(/(\[[^\]]+\]\(https?:\/\/[^\s)]+\)|\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((p, i) => {
    const linkMatch = p.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
    if (linkMatch) {
      return (
        <a key={i} href={linkMatch[2]} target="_blank" rel="noopener noreferrer" className="claude-md-link">
          {linkMatch[1]}
        </a>
      );
    }
    if (p.startsWith('**') && p.endsWith('**')) return <strong key={i}>{p.slice(2, -2)}</strong>;
    if (p.startsWith('`') && p.endsWith('`')) return <code key={i}>{p.slice(1, -1)}</code>;
    if (p.startsWith('*') && p.endsWith('*') && p.length > 2) return <em key={i}>{p.slice(1, -1)}</em>;
    return p;
  });
}

function Markdown({ text }: { text: string }) {
  const lines = text.split('\n');
  const blocks: React.ReactNode[] = [];
  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    const line = raw.trim();
    if (!line) continue;

    if (line.startsWith('```')) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i++;
      }
      blocks.push(
        <pre className="claude-code-block" key={i}>
          <code>{codeLines.join('\n')}</code>
        </pre>,
      );
      continue;
    }

    if (line.includes('|') && i + 1 < lines.length && /^\s*\|?\s*:?-{3}/.test(lines[i + 1])) {
      const cells = (s: string) =>
        s
          .trim()
          .replace(/^\||\|$/g, '')
          .split('|')
          .map((x) => x.trim());
      const head = cells(line);
      i++;
      const rows: string[][] = [];
      while (i + 1 < lines.length && lines[i + 1].includes('|')) rows.push(cells(lines[++i]));
      blocks.push(
        <div className="table-scroll claude-table-wrap" key={i}>
          <table>
            <thead>
              <tr>
                {head.map((x, n) => (
                  <th key={n}>{renderInlineRich(x)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, n) => (
                <tr key={n}>
                  {r.map((x, j) => (
                    <td key={j}>{renderInlineRich(x)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (/^#{1,6}\s/.test(line)) {
      blocks.push(<h4 key={i}>{renderInlineRich(line.replace(/^#{1,6}\s+/, ''))}</h4>);
      continue;
    }
    if (/^[-*]\s/.test(line) || /^\d+\.\s/.test(line)) {
      const ordered = /^\d+\.\s/.test(line);
      const items = [line.replace(/^(?:[-*]|\d+\.)\s+/, '')];
      while (i + 1 < lines.length && /^\s*(?:[-*]|\d+\.)\s/.test(lines[i + 1]))
        items.push(lines[++i].trim().replace(/^(?:[-*]|\d+\.)\s+/, ''));
      const ListTag = ordered ? 'ol' : 'ul';
      blocks.push(
        <ListTag key={i}>
          {items.map((x, n) => (
            <li key={n}>{renderInlineRich(x)}</li>
          ))}
        </ListTag>,
      );
      continue;
    }
    blocks.push(<p key={i}>{renderInlineRich(line)}</p>);
  }
  return <div className="claude-prose chat-markdown">{blocks}</div>;
}

export default function ChatWorkspace({
  api,
  target,
  geminiConfigured = false,
  onOpenAnalysis,
  onClearTarget,
}: {
  api: Api;
  target: ChatTarget | null;
  geminiConfigured?: boolean;
  onOpenAnalysis: (c: ChatTarget) => void;
  onClearTarget?: () => void;
}) {
  const [contexts, setContexts] = useState<Data>({ analyses: [], samples: [] });
  const [history, setHistory] = useState<Conversation[]>([]);
  const [current, setCurrent] = useState<Conversation | null>(null);
  const [draftContext, setDraftContext] = useState<ChatTarget>(target || {});
  const [input, setInput] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [streamingText, setStreamingText] = useState('');
  const [streamingPrompt, setStreamingPrompt] = useState('');
  const [loading, setLoading] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(() => typeof window === 'undefined' ? true : window.innerWidth > 780);
  const [historySearch, setHistorySearch] = useState('');
  const [attachOpen, setAttachOpen] = useState(false);
  const [attachedDocs, setAttachedDocs] = useState<{ id: number; title: string; filename: string }[]>([]);
  const [savedAssets, setSavedAssets] = useState<{ id: number; title: string; filename: string; has_file: boolean; content_text: string }[]>([]);
  const [uploadingDoc, setUploadingDoc] = useState(false);
  const docInputRef = useRef<HTMLInputElement>(null);
  const [rename, setRename] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [copied, setCopied] = useState<number | null>(null);
  const [scenario, setScenario] = useState(false);
  const [field, setField] = useState('startup_budget');
  const [amount, setAmount] = useState('');
  const [scenarioError, setScenarioError] = useState('');
  const [scenarioResult, setScenarioResult] = useState('');
  const pending = useRef<{ text: string; id: string } | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const context = current
    ? {
        analysis_id: current.analysis_id || undefined,
        report_id: current.report_id || undefined,
        sample_slug: current.sample_slug || undefined,
      }
    : draftContext;
  const key = contextKey(context);
  const sample = !!context.sample_slug;
  const selectedAnalysis = contexts.analyses.find(
    (a: Data) => a.analysis_id === context.analysis_id || a.reports?.some((r: Data) => r.id === context.report_id),
  );
  const isLocal = current ? current.response_mode === 'local' : sample || selectedAnalysis?.mode === 'demo';
  const label =
    current?.context_label && current.context_label !== 'General discussion'
      ? current.context_label
      : sample
        ? (contexts.samples.find((s: Data) => s.slug === context.sample_slug)?.name || context.sample_slug) + ' · Demo sample'
        : selectedAnalysis
          ? `${selectedAnalysis.name} · ${context.report_id ? 'Report #' + context.report_id : 'Analysis #' + selectedAnalysis.analysis_id}`
          : '';

  async function json(path: string, method = 'GET', body?: Data) {
    const res = await api('/api/chat' + path, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
    return res.status === 204 ? null : res.json();
  }

  async function refreshHistory() {
    setHistory(await json('/conversations'));
  }

  async function load(id: number) {
    setError('');
    setScenario(false);
    setScenarioError('');
    setScenarioResult('');
    setAttachOpen(false);
    const c = await json('/conversations/' + id);
    setCurrent(c);
    setInput('');
    pending.current = null;
    setHash(id);
  }

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const [ctx, items] = await Promise.all([json('/contexts'), json('/conversations')]);
        if (!active) return;
        setContexts(ctx);
        setHistory(items);
        const match = window.location.hash.match(/^#chat\/(\d+)$/);
        if (!target && match) {
          const c = await json('/conversations/' + match[1]);
          if (active) setCurrent(c);
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : 'Could not load conversations');
      } finally {
        if (active) setLoading(false);
      }
    }
    init();
    return () => {
      active = false;
      abortRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (target && (target.analysis_id || target.report_id || target.sample_slug)) {
      setCurrent(null);
      setDraftContext(target);
      setScenario(false);
      setScenarioError('');
      setScenarioResult('');
      setError('');
      setHash();
      onClearTarget?.();
    }
  }, [target?.analysis_id, target?.report_id, target?.sample_slug]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: 'nearest' });
  }, [current?.messages?.length, streamingText, busy]);

  function newChat() {
    abortRef.current?.abort();
    setCurrent(null);
    setDraftContext({});
    setInput('');
    setError('');
    setStreamingText('');
    setStreamingPrompt('');
    setRename(null);
    setDeleting(false);
    setScenario(false);
    setScenarioError('');
    setScenarioResult('');
    setAttachOpen(false);
    setAttachedDocs([]);
    pending.current = null;
    setHash();
    onClearTarget?.();
  }

  async function refreshSavedAssets() {
    try {
      const data = await api('/api/ops/assets').then((r) => r.json());
      setSavedAssets((data.assets || []).filter((a: Data) => a.has_file || a.content_text));
    } catch {
      setSavedAssets([]);
    }
  }

  function fileToB64(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const res = String(reader.result || '');
        const comma = res.indexOf(',');
        resolve(comma >= 0 ? res.slice(comma + 1) : res);
      };
      reader.onerror = () => reject(new Error('Could not read file.'));
      reader.readAsDataURL(file);
    });
  }

  async function handleDocUpload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (file.size > 8 * 1024 * 1024) {
      setError('Document exceeds the 8 MB limit.');
      return;
    }
    setUploadingDoc(true);
    setError('');
    try {
      const b64 = await fileToB64(file);
      const res = await api('/api/ops/assets', {
        method: 'POST',
        body: JSON.stringify({
          asset_type: 'document',
          title: file.name.replace(/\.[^.]+$/, '') || file.name,
          description: 'Uploaded in AI Chat for document analysis',
          filename: file.name,
          content_base64: b64,
        }),
      }).then((r) => r.json());
      setAttachedDocs((prev) => [...prev.filter((d) => d.id !== res.id), { id: res.id, title: res.title, filename: res.filename || file.name }].slice(-3));
      setAttachOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not upload document.');
    } finally {
      setUploadingDoc(false);
    }
  }

  async function changeContext(value: string) {
    setError('');
    setScenario(false);
    setScenarioError('');
    setScenarioResult('');
    setAttachOpen(false);
    const ctx = value ? selection(value) : {};
    if (!current) {
      setDraftContext(ctx);
      if (!value) onClearTarget?.();
      return;
    }
    try {
      const updated = await json('/conversations/' + current.id, 'PATCH', { context: ctx });
      setCurrent(updated);
      if (!value) onClearTarget?.();
      await refreshHistory();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not update attached context');
    }
  }

  async function send(text = input, retryId?: string) {
    const question = text.trim();
    if (!question || busy) return;
    setBusy(true);
    setError('');
    setAttachOpen(false);
    setStreamingText('');
    setStreamingPrompt(retryId ? '' : question);
    const id = retryId || (pending.current?.text === question ? pending.current.id : crypto.randomUUID());
    pending.current = { text: question, id };
    const controller = new AbortController();
    abortRef.current = controller;

    let cid = current?.id;
    try {
      if (!cid) {
        const c = await json('/conversations', 'POST', context);
        cid = c.id;
        setCurrent(c);
        setHash(cid);
      }

      const docIds = attachedDocs.map((d) => d.id);
      const res = await api('/api/chat/conversations/' + cid + '/stream', {
        method: 'POST',
        body: JSON.stringify({ content: question, request_id: id, attached_asset_ids: docIds }),
        signal: controller.signal,
      });

      if (!res.body) {
        const fallback = await json('/conversations/' + cid + '/messages', 'POST', { content: question, request_id: id, attached_asset_ids: docIds });
        setCurrent(fallback);
        setInput('');
        pending.current = null;
        await refreshHistory();
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let completedConv: Conversation | null = null;
      let streamErr = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split('\n');
        buffer = parts.pop() || '';
        for (const line of parts) {
          if (!line.trim()) continue;
          const evt = JSON.parse(line);
          if (evt.type === 'chunk' && typeof evt.delta === 'string') {
            setStreamingText((prev) => prev + evt.delta);
          } else if (evt.type === 'done' && evt.conversation) {
            completedConv = evt.conversation;
          } else if (evt.type === 'error') {
            streamErr = evt.detail || 'Could not generate a response. Please retry.';
            if (evt.conversation) setCurrent(evt.conversation);
          }
        }
      }

      if (streamErr) {
        setError(streamErr);
        if (cid) await refreshHistory();
        return;
      }

      if (completedConv) {
        setCurrent(completedConv);
        setInput('');
        pending.current = null;
        await refreshHistory();
      }
    } catch (e) {
      if ((e as Error)?.name === 'AbortError') {
        setError('Generation stopped. You can retry or send a new message.');
      } else {
        setError(e instanceof Error ? e.message : 'Could not send the message');
      }
      if (cid) {
        try {
          const c = await json('/conversations/' + cid);
          setCurrent(c);
          if (c.messages?.some((m: Message) => m.request_id === id && m.status === 'completed')) {
            setInput('');
            pending.current = null;
          }
          await refreshHistory();
        } catch {
          /* Preserve input draft and request_id for clean retry */
        }
      }
    } finally {
      abortRef.current = null;
      setStreamingText('');
      setStreamingPrompt('');
      setBusy(false);
    }
  }

  async function regenerate() {
    if (!current || busy) return;
    setBusy(true);
    setError('');
    try {
      const updated = await json('/conversations/' + current.id + '/regenerate', 'POST');
      setCurrent(updated);
      await refreshHistory();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not regenerate the response. Please retry.');
    } finally {
      setBusy(false);
    }
  }

  async function saveTitle(e: FormEvent) {
    e.preventDefault();
    if (!current || !rename?.trim()) return;
    try {
      setCurrent(await json('/conversations/' + current.id, 'PATCH', { title: rename.trim() }));
      setRename(null);
      await refreshHistory();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Rename failed');
    }
  }

  async function remove() {
    if (!current) return;
    try {
      await json('/conversations/' + current.id, 'DELETE');
      newChat();
      await refreshHistory();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Delete failed');
    } finally {
      setDeleting(false);
    }
  }

  async function copy(m: Message) {
    try {
      await navigator.clipboard.writeText(m.content);
      setCopied(m.id);
      setTimeout(() => setCopied(null), 1800);
    } catch {
      setError('Copy is unavailable in this browser.');
    }
  }

  async function saveScenario(e: FormEvent) {
    e.preventDefault();
    if (!amount || !Number.isFinite(Number(amount)) || Number(amount) < 0) {
      setScenarioError('Enter a valid non-negative number.');
      return;
    }
    setBusy(true);
    setScenarioError('');
    try {
      const aid = context.analysis_id || selectedAnalysis?.analysis_id;
      const base = sample
        ? await api('/api/samples/' + context.sample_slug).then((r) => r.json())
        : await api('/api/analyses/' + aid).then((r) => r.json());
      const profile = { ...base.business, assumptions: { ...(base.business.assumptions || {}) } };
      if (field === 'startup_budget') profile.startup_budget = Number(amount);
      else profile.assumptions[field] = Number(amount);
      const result = sample
        ? await api('/api/samples/' + context.sample_slug + '/scenarios', {
            method: 'POST',
            body: JSON.stringify({ business: profile, kind: 'what_if' }),
          }).then((r) => r.json())
        : await api('/api/analyses/' + aid + '/scenarios', {
            method: 'POST',
            body: JSON.stringify({ business: profile }),
          }).then((r) => r.json());
      setScenarioResult(
        sample
          ? 'Sample scenario preview completed. Original analysis stays unchanged.'
          : 'Saved scenario #' + result.id + ' is running. Open the analysis to view results.',
      );
      setScenario(false);
      setAmount('');
    } catch (e) {
      setScenarioError(e instanceof Error ? e.message : 'Could not create scenario');
    } finally {
      setBusy(false);
    }
  }

  const filteredHistory = history.filter((c) => {
    if (!historySearch.trim()) return true;
    const q = historySearch.toLowerCase();
    return c.title.toLowerCase().includes(q) || c.context_label.toLowerCase().includes(q);
  });

  const groupedHistory = filteredHistory.reduce<Record<string, Conversation[]>>((acc, item) => {
    const bucket = dateBucket(item.updated_at || item.created_at);
    if (!acc[bucket]) acc[bucket] = [];
    acc[bucket].push(item);
    return acc;
  }, {});

  const suggestions = key
    ? [
        'Explain the recommendation and key drivers',
        'What is the biggest financial or operational risk?',
        'How were market sizing and break-even calculated?',
        'What evidence would change this decision?',
      ]
    : [
        'Evaluate a new business idea',
        'Compare two business strategies',
        'Explain how to size TAM, SAM, and SOM',
        'Help me stress-test startup runway assumptions',
      ];

  const messages = current?.messages || [];

  return (
    <section className="claude-chat-shell" aria-label="Stratwise Chat workspace">
      {/* Left Conversation History Sidebar */}
      {sidebarOpen && (
        <aside className="claude-history-pane is-open">
          <div className="claude-history-header">
            <button type="button" className="claude-new-btn" disabled={busy} onClick={newChat}>
              <Plus size={15} />
              <span>New chat</span>
            </button>
          </div>
          <div className="claude-search-wrap">
            <Search size={13} />
            <input
              type="search"
              placeholder="Search chats..."
              aria-label="Search conversations"
              value={historySearch}
              onChange={(e) => setHistorySearch(e.target.value)}
            />
          </div>
          <div className="claude-thread-scroll">
            {loading ? (
              <p className="claude-history-empty">Loading conversations…</p>
            ) : filteredHistory.length ? (
              Object.entries(groupedHistory).map(([bucket, items]) => (
                <div className="claude-date-group" key={bucket}>
                  <div className="claude-date-label">{bucket}</div>
                  {items.map((c) => (
                    <button
                      type="button"
                      key={c.id}
                      disabled={busy}
                      className={'claude-thread-row ' + (current?.id === c.id ? 'active' : '')}
                      onClick={() => load(c.id).catch((e) => setError(e.message))}
                    >
                      <span className="claude-thread-name">{c.title}</span>
                      {c.context_label !== 'General discussion' && (
                        <span className="claude-thread-ctx">
                          {c.report_id ? 'Report' : c.sample_slug ? 'Sample' : 'Analysis'}
                        </span>
                      )}
                    </button>
                  ))}
                </div>
              ))
            ) : (
              <p className="claude-history-empty">
                {historySearch.trim()
                  ? 'No conversations match your search.'
                  : 'Your conversations will appear here once you send a message.'}
              </p>
            )}
          </div>
          <div className="claude-sidebar-foot">
            <div className="claude-model-pill">
              <Sparkles size={12} />
              <span>
                {isLocal
                  ? 'Demo sample mode'
                  : geminiConfigured
                    ? 'Gemini connected'
                    : 'Gemini API key missing'}
              </span>
            </div>
          </div>
        </aside>
      )}

      {/* Main Spacious Conversation Area */}
      <main className="claude-main-pane">
        <div className="claude-topbar">
          <div className="claude-topbar-left">
            <button
              type="button"
              className="claude-icon-btn"
              title={sidebarOpen ? 'Hide conversation sidebar' : 'Show conversation sidebar'}
              aria-label={sidebarOpen ? 'Hide conversation sidebar' : 'Show conversation sidebar'}
              onClick={() => setSidebarOpen((v) => !v)}
            >
              {sidebarOpen ? <PanelLeftClose size={16} /> : <PanelLeftOpen size={16} />}
            </button>
            {current && (
              rename !== null ? (
                <form className="inline-rename-form" onSubmit={saveTitle}>
                  <input
                    aria-label="Conversation name"
                    required
                    maxLength={160}
                    autoFocus
                    value={rename}
                    onChange={(e) => setRename(e.target.value)}
                  />
                  <button type="submit" className="btn-outline-xs">
                    Save
                  </button>
                  <button type="button" className="btn-outline-xs" onClick={() => setRename(null)}>
                    Cancel
                  </button>
                </form>
              ) : (
                <div className="claude-thread-heading">{current.title}</div>
              )
            )}
          </div>

          <div className="claude-topbar-actions">
            {key && (
              <>
                <button type="button" className="claude-subtle-btn" onClick={() => onOpenAnalysis(context)}>
                  <ArrowRight size={13} /> Open analysis
                </button>
                <button
                  type="button"
                  className="claude-subtle-btn"
                  disabled={busy}
                  onClick={() => {
                    setScenario((s) => !s);
                    setScenarioError('');
                  }}
                >
                  <FlaskConical size={13} /> Test what-if
                </button>
              </>
            )}
            {current && rename === null && (
              <>
                <button type="button" className="claude-subtle-btn" disabled={busy} onClick={() => setRename(current.title)}>
                  <Pencil size={13} /> Rename
                </button>
                {deleting ? (
                  <div className="delete-confirm-inline">
                    <span>Delete conversation?</span>
                    <button type="button" className="btn-danger-xs" onClick={remove}>
                      Confirm
                    </button>
                    <button type="button" className="claude-subtle-btn" onClick={() => setDeleting(false)}>
                      Cancel
                    </button>
                  </div>
                ) : (
                  <button type="button" className="claude-subtle-btn" disabled={busy} onClick={() => setDeleting(true)}>
                    <Trash2 size={13} /> Delete
                  </button>
                )}
              </>
            )}
          </div>
        </div>

        {scenario && (
          <form className="claude-scenario-bar" noValidate onSubmit={saveScenario}>
            <label>
              Assumption
              <select value={field} onChange={(e) => setField(e.target.value)}>
                {[
                  ['startup_budget', 'Startup budget (INR)'],
                  ['price_per_unit', 'Price per unit (INR)'],
                  ['expected_units_per_month', 'Monthly demand'],
                  ['fixed_monthly_costs', 'Monthly fixed costs (INR)'],
                ].map(([v, l]) => (
                  <option key={v} value={v}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
            <label>
              New value
              <input
                required
                type="number"
                min="0"
                step="any"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
            </label>
            <button type="submit" className="primary" disabled={busy}>
              {sample ? 'Preview scenario' : 'Save what-if'}
            </button>
            <button type="button" className="outline" onClick={() => setScenario(false)}>
              Cancel
            </button>
            <small>Original analysis stays unchanged.</small>
            {scenarioError && (
              <p className="field-error" role="alert">
                {scenarioError}
              </p>
            )}
          </form>
        )}

        {scenarioResult && (
          <div className="claude-status-bar" role="status">
            <span>{scenarioResult}</span>
            {key && (
              <button type="button" className="claude-subtle-btn" onClick={() => onOpenAnalysis(context)}>
                Open analysis <ArrowRight size={13} />
              </button>
            )}
          </div>
        )}

        {/* Conversation Canvas */}
        <div className="claude-scroll-area" aria-live="polite">
          {!messages.length && !streamingPrompt ? (
            <div className="claude-welcome-stage">
              <div className="claude-emblem" aria-hidden="true">
                <Sparkles size={19} />
              </div>
              <h1>What can I help you with?</h1>
              <p>
                {key
                  ? `Connected to ${label}. Ask about findings, financials, risks, or scenarios without altering saved data.`
                  : 'Discuss any business idea, ask strategy questions, or attach a saved analysis or report below.'}
              </p>
              <div className="claude-suggestion-row">
                {suggestions.map((s) => (
                  <button
                    type="button"
                    key={s}
                    className="claude-suggestion-pill"
                    onClick={() => setInput(s)}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="claude-reading-stream">
              {messages.map((m, idx) => {
                const isLastAssistant = m.role === 'assistant' && idx === messages.length - 1;
                return (
                  <article
                    className={'claude-turn chat-bubble ' + (m.role === 'user' ? 'is-user user' : 'is-assistant assistant')}
                    key={m.id}
                  >
                    {m.role === 'user' ? (
                      <div className="claude-user-pill">
                        <p>{m.content}</p>
                        {m.status === 'failed' && (
                          <div className="claude-inline-retry">
                            <span>{m.error}</span>
                            <button
                              type="button"
                              className="claude-subtle-btn"
                              disabled={busy}
                              onClick={() => send(m.content, m.request_id)}
                            >
                              <RefreshCw size={12} /> Retry
                            </button>
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="claude-assistant-turn">
                        <div className="claude-assistant-marker">
                          <span className="claude-s-badge">S</span>
                          <span className="claude-speaker-label">Stratwise</span>
                          {m.context_label && (
                            <span className="claude-subtle-meta">· {m.context_label}</span>
                          )}
                        </div>
                        <Markdown text={m.content} />
                        <div className="claude-turn-actions">
                          <button type="button" className="claude-micro-btn" onClick={() => copy(m)}>
                            {copied === m.id ? <Check size={13} /> : <Copy size={13} />}{' '}
                            {copied === m.id ? 'Copied' : 'Copy'}
                          </button>
                          {isLastAssistant && !busy && (
                            <button type="button" className="claude-micro-btn" onClick={regenerate}>
                              <RefreshCw size={13} /> Regenerate
                            </button>
                          )}
                        </div>
                      </div>
                    )}
                  </article>
                );
              })}

              {streamingPrompt && !messages.some((m) => m.status === 'pending' && m.content === streamingPrompt) && (
                <article className="claude-turn is-user chat-bubble user">
                  <div className="claude-user-pill">
                    <p>{streamingPrompt}</p>
                  </div>
                </article>
              )}

              {busy && (
                <article className="claude-turn is-assistant">
                  <div className="claude-assistant-turn">
                    <div className="claude-assistant-marker">
                      <span className="claude-s-badge">S</span>
                      <span className="claude-speaker-label">Stratwise</span>
                      <span className="claude-subtle-meta">· {isLocal ? 'Demo response' : 'Gemini streaming'}</span>
                    </div>
                    {streamingText ? (
                      <Markdown text={streamingText} />
                    ) : (
                      <div className="claude-streaming-state">Thinking…</div>
                    )}
                    <div>
                      <button
                        type="button"
                        className="claude-micro-btn"
                        onClick={() => abortRef.current?.abort()}
                      >
                        <Square size={12} /> Stop generating
                      </button>
                    </div>
                  </div>
                </article>
              )}

              {error && !busy && (
                <div className="claude-error-card" role="alert">
                  <AlertCircle size={16} />
                  <div className="claude-error-copy">
                    <strong>Unable to complete response</strong>
                    <p>{error}</p>
                  </div>
                  {pending.current && (
                    <button
                      type="button"
                      className="btn-outline-xs"
                      onClick={() => send(pending.current!.text, pending.current!.id)}
                    >
                      <RefreshCw size={12} /> Retry
                    </button>
                  )}
                </div>
              )}

              <div ref={bottom} />
            </div>
          )}
        </div>

        {/* Fixed Rounded Composer at Bottom */}
        <div className="claude-composer-dock">
          <form
            className="claude-composer-card chat-composer"
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
          >
            {(label || attachedDocs.length > 0) && (
              <div className="composer-context-row chat-context" style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                {label && (
                  <span className="claude-context-chip">
                    {context.report_id ? <FileSpreadsheet size={12} /> : <Briefcase size={12} />}
                    <span>
                      <b>{label}</b>
                    </span>
                    <button
                      type="button"
                      aria-label="Detach context"
                      disabled={busy}
                      onClick={() => changeContext('')}
                    >
                      <X size={12} />
                    </button>
                  </span>
                )}
                {attachedDocs.map((doc) => (
                  <span key={doc.id} className="claude-context-chip">
                    <FileSpreadsheet size={12} />
                    <span>
                      <b>{doc.filename || doc.title}</b>
                    </span>
                    <button
                      type="button"
                      aria-label={`Remove ${doc.filename || doc.title}`}
                      disabled={busy}
                      onClick={() => setAttachedDocs((prev) => prev.filter((d) => d.id !== doc.id))}
                    >
                      <X size={12} />
                    </button>
                  </span>
                ))}
              </div>
            )}

            {error && !messages.length && !streamingPrompt && (
              <p className="field-error" role="alert">
                {error}
              </p>
            )}

            <textarea
              aria-label="Chat message"
              placeholder={key ? `Ask about ${label}…` : 'Message Stratwise…'}
              rows={2}
              maxLength={4000}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  send();
                }
              }}
            />

            <div className="claude-composer-bar">
              <div className="attach-popover-anchor">
                <button
                  type="button"
                  className="claude-plus-btn"
                  title="Attach business, analysis, report, or sample context"
                  aria-label="Attach context"
                  aria-expanded={attachOpen}
                  disabled={busy || loading || uploadingDoc}
                  onClick={() => {
                    const next = !attachOpen;
                    setAttachOpen(next);
                    if (next) refreshSavedAssets();
                  }}
                >
                  <Plus size={15} />
                </button>
                <input
                  ref={docInputRef}
                  type="file"
                  accept=".pdf,.docx,.txt,.md,.csv,.xlsx,.json,.png,.jpg,.jpeg"
                  style={{ display: 'none' }}
                  onChange={handleDocUpload}
                />

                {attachOpen && (
                  <div className="attach-popover-menu" role="menu">
                    <div className="attach-menu-head">Documents for AI Analysis</div>
                    <button type="button" onClick={() => docInputRef.current?.click()} disabled={uploadingDoc}>
                      <FileSpreadsheet size={13} /> {uploadingDoc ? 'Uploading…' : 'Upload document (.pdf, .docx, .txt, .xlsx, image)'}
                    </button>
                    {savedAssets.slice(0, 6).map((a) => (
                      <button
                        type="button"
                        key={a.id}
                        onClick={() => {
                          setAttachedDocs((prev) => [...prev.filter((d) => d.id !== a.id), { id: a.id, title: a.title, filename: a.filename || a.title }].slice(-3));
                          setAttachOpen(false);
                        }}
                      >
                        <FileSpreadsheet size={13} /> {a.filename || a.title}
                      </button>
                    ))}
                    <div className="attach-menu-head" style={{ marginTop: 4 }}>Attach Context</div>
                    <button type="button" onClick={() => changeContext('')}>
                      <X size={13} /> General discussion (no attachment)
                    </button>
                    {contexts.analyses.map((a: Data) => (
                      <div key={a.analysis_id}>
                        <button type="button" onClick={() => changeContext('a:' + a.analysis_id)}>
                          <Briefcase size={13} /> {a.name} · Analysis #{a.analysis_id}
                        </button>
                        {a.reports?.map((r: Data) => (
                          <button type="button" key={r.id} onClick={() => changeContext('r:' + r.id)}>
                            <FileSpreadsheet size={13} /> {a.name} · {r.format.toUpperCase()} #{r.id}
                          </button>
                        ))}
                      </div>
                    ))}
                    {contexts.samples.length > 0 && (
                      <div className="attach-menu-head" style={{ marginTop: 4 }}>
                        Demo Samples
                      </div>
                    )}
                    {contexts.samples.map((s: Data) => (
                      <button type="button" key={s.slug} onClick={() => changeContext('s:' + s.slug)}>
                        <FileSpreadsheet size={13} /> {s.name} (DEMO)
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="claude-composer-right">
                <span className="claude-hint-text">Enter to send · Shift+Enter for new line</span>
                <button
                  type="submit"
                  className="claude-send-btn"
                  aria-label="Send message"
                  disabled={busy || loading || !input.trim()}
                >
                  <ArrowUp size={16} strokeWidth={2.3} />
                </button>
              </div>
            </div>
          </form>
        </div>
      </main>
    </section>
  );
}
