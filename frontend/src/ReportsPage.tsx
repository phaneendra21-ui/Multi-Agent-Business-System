import { useEffect, useState } from 'react';
import {
  Archive,
  ArchiveRestore,
  ArrowDownToLine,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FileText,
  LoaderCircle,
  MessageSquare,
  RotateCcw,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';

type AnyObj = Record<string, any>;
type PagedItem = {
  id: number;
  business_id: number;
  business: AnyObj;
  status: string;
  mode: string;
  result: AnyObj;
  error?: string;
  archived_at?: string | null;
  created_at: string;
  export_available?: boolean;
  report_count?: number;
  scenario_count?: number;
  followup_count?: number;
  chat_count?: number;
};

type PagedResponse = {
  items: PagedItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  industries: string[];
  counts: { total: number; active: number; archived: number; demo: number; gemini: number };
};

function decisionColor(v: string) {
  return v === 'PROCEED' ? 'green' : v === 'RECONSIDER' ? 'red' : 'amber';
}

export default function ReportsPage({
  api,
  downloadingKey,
  sampleLoading,
  onViewAnalysis,
  onChat,
  onDownload,
  onOpenSample,
  onDataChanged,
}: {
  api: (path: string, init?: RequestInit) => Promise<Response>;
  downloadingKey: string | null;
  sampleLoading: string | null;
  onViewAnalysis: (item: PagedItem) => void;
  onChat: (analysisId: number) => void;
  onDownload: (item: PagedItem, fmt: 'pdf' | 'docx') => void;
  onOpenSample: (slug: string) => void;
  onDataChanged: () => void;
}) {
  const [q, setQ] = useState('');
  const [debouncedQ, setDebouncedQ] = useState('');
  const [mode, setMode] = useState('');
  const [decision, setDecision] = useState('');
  const [industry, setIndustry] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [archived, setArchived] = useState<'active' | 'archived' | 'all'>('active');
  const [sort, setSort] = useState<'newest' | 'oldest' | 'name_asc' | 'name_desc'>('newest');
  const [page, setPage] = useState(1);
  const [groupRepeated, setGroupRepeated] = useState(false);
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>({});
  const [data, setData] = useState<PagedResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [actionBusy, setActionBusy] = useState<number | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<PagedItem | null>(null);
  const [reloadTick, setReloadTick] = useState(0);

  const hasFilters = Boolean(debouncedQ.trim() || mode || decision || industry || dateFrom || dateTo || archived !== 'active');

  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q), 200);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    const params = new URLSearchParams({
      status: 'completed',
      archived,
      sort,
      page: String(page),
      page_size: groupRepeated ? '50' : '12',
    });
    if (debouncedQ.trim()) params.set('q', debouncedQ.trim());
    if (mode) params.set('mode', mode);
    if (decision) params.set('decision', decision);
    if (industry) params.set('industry', industry);
    if (dateFrom) params.set('date_from', dateFrom);
    if (dateTo) params.set('date_to', dateTo);

    api('/api/analyses/paged?' + params.toString())
      .then((r) => r.json())
      .then((res: PagedResponse) => {
        if (!active) return;
        setData(res);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : 'Could not load reports');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [debouncedQ, mode, decision, industry, dateFrom, dateTo, archived, sort, page, groupRepeated, reloadTick]);

  function resetFilters() {
    setQ('');
    setMode('');
    setDecision('');
    setIndustry('');
    setDateFrom('');
    setDateTo('');
    setArchived('active');
    setSort('newest');
    setPage(1);
  }

  async function toggleArchive(item: PagedItem) {
    if (actionBusy) return;
    setActionBusy(item.id);
    setError('');
    try {
      const endpoint = item.archived_at ? 'unarchive' : 'archive';
      await api(`/api/analyses/${item.id}/${endpoint}`, { method: 'POST' });
      setReloadTick((t) => t + 1);
      onDataChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not update archive state');
    } finally {
      setActionBusy(null);
    }
  }

  async function deleteConfirmed(item: PagedItem) {
    if (actionBusy) return;
    setActionBusy(item.id);
    setError('');
    try {
      await api(`/api/analyses/${item.id}?confirm=true`, { method: 'DELETE' });
      setConfirmDelete(null);
      setReloadTick((t) => t + 1);
      onDataChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not delete report');
    } finally {
      setActionBusy(null);
    }
  }

  const items = data?.items || [];

  // Build grouped representation without mutating or deleting underlying rows.
  const groups: { title: string; lead: PagedItem; extras: PagedItem[] }[] = [];
  if (groupRepeated) {
    const map = new Map<string, PagedItem[]>();
    for (const item of items) {
      const title = (item.business?.name || `Analysis #${item.id}`).trim();
      const arr = map.get(title) || [];
      arr.push(item);
      map.set(title, arr);
    }
    for (const [title, list] of map.entries()) {
      groups.push({ title, lead: list[0], extras: list.slice(1) });
    }
  }

  function renderCard(a: PagedItem, extraBadge?: string) {
    const decisionText = a.result?.decision?.decision || 'Completed';
    const pdfBusy = downloadingKey === `${a.id}:pdf`;
    const docxBusy = downloadingKey === `${a.id}:docx`;
    const busyItem = actionBusy === a.id;
    return (
      <div className={`panel report-card ${a.archived_at ? 'archived-card' : ''}`} key={a.id}>
        <div className="report-card-top">
          <div className="report-symbol">
            <FileText size={20} />
          </div>
          <div className="report-badges">
            <span className="mode-chip">{a.mode === 'gemini' ? 'Live Gemini' : 'Demo mode'}</span>
            <span className={`decision-tag ${decisionColor(decisionText)}`}>{decisionText}</span>
          </div>
        </div>
        <h3>
          {a.business?.name || `Analysis #${a.id}`}
          {extraBadge && <span className="repeat-count-pill">{extraBadge}</span>}
        </h3>
        <p className="report-meta">
          {a.business?.industry || 'Unspecified industry'} · {new Date(a.created_at).toLocaleString()}
        </p>
        <p className="report-export-note">
          {a.export_available ? 'PDF & DOCX export ready' : 'Export unavailable'}
          {a.report_count ? ` · ${a.report_count} export(s)` : ''}
          {a.archived_at ? ' · Archived' : ''}
        </p>
        <div className="report-actions">
          <button type="button" className="outline" onClick={() => onViewAnalysis(a)}>
            View analysis
          </button>
          <button
            type="button"
            className="outline"
            title="Chat about this report"
            aria-label={`Chat about ${a.business?.name} report`}
            onClick={() => onChat(a.id)}
          >
            <MessageSquare size={15} /> Chat
          </button>
          <button
            type="button"
            className="icon-button"
            title="Download PDF"
            aria-label={`Download ${a.business?.name} PDF report`}
            disabled={Boolean(downloadingKey) || !a.export_available}
            onClick={() => onDownload(a, 'pdf')}
          >
            {pdfBusy ? <LoaderCircle size={17} className="spin" /> : <ArrowDownToLine size={17} />}
          </button>
          <button
            type="button"
            className="icon-button"
            title="Download DOCX"
            aria-label={`Download ${a.business?.name} DOCX report`}
            disabled={Boolean(downloadingKey) || !a.export_available}
            onClick={() => onDownload(a, 'docx')}
          >
            {docxBusy ? <LoaderCircle size={17} className="spin" /> : <FileText size={17} />}
          </button>
          <button
            type="button"
            className="icon-button"
            title={a.archived_at ? 'Restore from archive' : 'Archive report'}
            aria-label={a.archived_at ? `Restore ${a.business?.name}` : `Archive ${a.business?.name}`}
            disabled={busyItem}
            onClick={() => toggleArchive(a)}
          >
            {a.archived_at ? <ArchiveRestore size={16} /> : <Archive size={16} />}
          </button>
          <button
            type="button"
            className="icon-button"
            title="Delete permanently"
            aria-label={`Delete ${a.business?.name}`}
            disabled={busyItem}
            onClick={() => setConfirmDelete(a)}
          >
            <Trash2 size={16} />
          </button>
        </div>
      </div>
    );
  }

  return (
    <section className="list-page">
      <div className="page-intro">
        <div>
          <div className="eyebrow muted">OUTPUTS & HISTORY</div>
          <h1>Reports & guidance</h1>
          <p>Search, filter, group or archive completed analyses and download PDF or DOCX reports.</p>
        </div>
        {data && (
          <div className="history-summary-pills">
            <span className="mode-chip">{data.counts.active} active</span>
            {data.counts.archived > 0 && <span className="mode-chip">{data.counts.archived} archived</span>}
          </div>
        )}
      </div>

      <div className="panel reports-toolbar">
        <div className="searchbox">
          <Search size={15} />
          <input
            aria-label="Search reports"
            placeholder="Search business or industry..."
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              setPage(1);
            }}
          />
          {q && (
            <button
              type="button"
              className="search-clear"
              aria-label="Clear report search"
              onClick={() => {
                setQ('');
                setPage(1);
              }}
            >
              <X size={14} />
            </button>
          )}
        </div>
        <select
          aria-label="Filter by source mode"
          value={mode}
          onChange={(e) => {
            setMode(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All sources</option>
          <option value="gemini">Live Gemini</option>
          <option value="demo">Demo mode</option>
        </select>
        <select
          aria-label="Filter by decision"
          value={decision}
          onChange={(e) => {
            setDecision(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All decisions</option>
          <option value="PROCEED">PROCEED</option>
          <option value="PROCEED WITH CAUTION">PROCEED WITH CAUTION</option>
          <option value="RECONSIDER">RECONSIDER</option>
        </select>
        <select
          aria-label="Filter by industry"
          value={industry}
          onChange={(e) => {
            setIndustry(e.target.value);
            setPage(1);
          }}
        >
          <option value="">All industries</option>
          {(data?.industries || []).map((ind) => (
            <option key={ind} value={ind}>
              {ind}
            </option>
          ))}
        </select>
        <input
          type="date"
          aria-label="From date"
          value={dateFrom}
          onChange={(e) => {
            setDateFrom(e.target.value);
            setPage(1);
          }}
        />
        <input
          type="date"
          aria-label="To date"
          value={dateTo}
          onChange={(e) => {
            setDateTo(e.target.value);
            setPage(1);
          }}
        />
        <select
          aria-label="Filter archived"
          value={archived}
          onChange={(e) => {
            setArchived(e.target.value as 'active' | 'archived' | 'all');
            setPage(1);
          }}
        >
          <option value="active">Active only</option>
          <option value="archived">Archived only</option>
          <option value="all">All records</option>
        </select>
        <select
          aria-label="Sort reports"
          value={sort}
          onChange={(e) => {
            setSort(e.target.value as 'newest' | 'oldest' | 'name_asc' | 'name_desc');
            setPage(1);
          }}
        >
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="name_asc">Name A–Z</option>
          <option value="name_desc">Name Z–A</option>
        </select>
        <label className="group-toggle">
          <input
            type="checkbox"
            checked={groupRepeated}
            onChange={(e) => {
              setGroupRepeated(e.target.checked);
              setPage(1);
            }}
          />
          <span>Group repeated titles</span>
        </label>
        {hasFilters && (
          <button type="button" className="link-button" onClick={resetFilters}>
            <RotateCcw size={13} /> Reset
          </button>
        )}
      </div>

      {error && (
        <div className="alert" role="alert">
          <span>{error}</span>
          <button type="button" className="outline" onClick={() => setReloadTick((t) => t + 1)}>
            Retry
          </button>
        </div>
      )}

      {loading ? (
        <div className="panel empty-report">
          <LoaderCircle size={22} className="spin" />
          <p className="subtle-note">Loading reports…</p>
        </div>
      ) : !items.length ? (
        <div className="panel empty-report">
          <FileText size={22} />
          <p>
            {hasFilters
              ? 'No reports match the current search or filters.'
              : 'No completed reports yet. Complete an analysis to generate PDF and DOCX downloads.'}
          </p>
          {hasFilters ? (
            <button type="button" className="outline" onClick={resetFilters}>
              Reset filters
            </button>
          ) : (
            <button
              type="button"
              className="primary"
              disabled={Boolean(sampleLoading)}
              onClick={() => onOpenSample('campus-cart')}
            >
              {sampleLoading === 'campus-cart' ? <LoaderCircle size={16} className="spin" /> : <Sparkles size={16} />}{' '}
              Open sample analysis
            </button>
          )}
        </div>
      ) : groupRepeated ? (
        <div className="report-groups">
          {groups.map((g) => {
            const isOpen = Boolean(expandedGroups[g.title]);
            return (
              <div className="report-group" key={g.title}>
                <div className="report-grid">
                  {renderCard(g.lead, g.extras.length ? `${g.extras.length + 1} runs` : undefined)}
                </div>
                {g.extras.length > 0 && (
                  <div className="report-group-toggle">
                    <button
                      type="button"
                      className="link-button"
                      onClick={() => setExpandedGroups((prev) => ({ ...prev, [g.title]: !isOpen }))}
                    >
                      <ChevronDown size={14} className={isOpen ? 'rotated' : ''} />
                      {isOpen ? 'Hide' : 'Show'} {g.extras.length} earlier run(s) titled “{g.title}”
                    </button>
                    {isOpen && <div className="report-grid">{g.extras.map((ex) => renderCard(ex))}</div>}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="report-grid">{items.map((a) => renderCard(a))}</div>
      )}

      {data && data.total_pages > 1 && (
        <div className="pagination-bar">
          <span>
            Showing {(data.page - 1) * data.page_size + 1}–{Math.min(data.page * data.page_size, data.total)} of{' '}
            {data.total}
          </span>
          <div>
            <button
              type="button"
              className="outline"
              disabled={data.page <= 1 || loading}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft size={15} /> Previous
            </button>
            <span>
              Page {data.page} of {data.total_pages}
            </span>
            <button
              type="button"
              className="outline"
              disabled={data.page >= data.total_pages || loading}
              onClick={() => setPage((p) => Math.min(data.total_pages, p + 1))}
            >
              Next <ChevronRight size={15} />
            </button>
          </div>
        </div>
      )}

      {confirmDelete && (
        <div
          className="modal-backdrop"
          onMouseDown={(e) => e.target === e.currentTarget && !actionBusy && setConfirmDelete(null)}
        >
          <section className="modal workspace-dialog" role="dialog" aria-modal="true" aria-label="Confirm deletion">
            <div className="modal-head">
              <h2>Delete analysis permanently?</h2>
              <button
                type="button"
                className="icon-button"
                aria-label="Close"
                disabled={Boolean(actionBusy)}
                onClick={() => setConfirmDelete(null)}
              >
                <X size={18} />
              </button>
            </div>
            <p>
              <b>{confirmDelete.business?.name}</b> (Analysis #{confirmDelete.id}) will be permanently removed.
            </p>
            <p className="subtle-note">
              Linked records that will be deleted or unlinked: {confirmDelete.scenario_count ?? 0} scenarios,{' '}
              {confirmDelete.followup_count ?? 0} follow-ups, {confirmDelete.report_count ?? 0} report logs, and{' '}
              {confirmDelete.chat_count ?? 0} chat reference(s). Consider archiving instead to preserve history.
            </p>
            <div className="modal-actions">
              <button
                type="button"
                className="outline"
                disabled={Boolean(actionBusy)}
                onClick={() => setConfirmDelete(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="outline"
                disabled={Boolean(actionBusy)}
                onClick={async () => {
                  const target = confirmDelete;
                  setConfirmDelete(null);
                  await toggleArchive(target);
                }}
              >
                <Archive size={15} /> Archive instead
              </button>
              <button
                type="button"
                className="primary danger-btn"
                disabled={Boolean(actionBusy)}
                onClick={() => deleteConfirmed(confirmDelete)}
              >
                {actionBusy === confirmDelete.id ? <LoaderCircle size={15} className="spin" /> : null} Delete permanently
              </button>
            </div>
          </section>
        </div>
      )}
    </section>
  );
}
