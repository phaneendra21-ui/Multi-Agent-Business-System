import { FormEvent, useEffect, useState } from 'react';
import {
  Archive,
  ArrowLeft,
  ArrowRight,
  BarChart3,
  Briefcase,
  CheckSquare,
  FileText,
  FolderArchive,
  GitBranch,
  Layers,
  Lightbulb,
  MessageSquare,
  Plus,
  RotateCcw,
  Search,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import { ApiFn, DataBadge, EmptyPanel, fmtCurrency, fmtDate } from './uiUtils';

type AnyObj = Record<string, any>;

const PROFILE_TABS = [
  ['overview', 'Overview', Briefcase],
  ['market', 'Market Watch', BarChart3],
  ['analyses', 'Analyses & Scenarios', Layers],
  ['financials', 'Financials & KPIs', Wallet],
  ['insights', 'Insights', Lightbulb],
  ['network', 'Network', GitBranch],
  ['execution', 'Pipeline & Actions', CheckSquare],
  ['assets', 'Assets & Reports', FolderArchive],
  ['chat', 'Chat', MessageSquare],
] as const;

export default function BusinessesPage({
  api,
  onNewAnalysis,
  onOpenMarketWatch,
  onOpenAnalysis,
  onOpenChat,
  onNavigate,
  onDataChanged,
}: {
  api: ApiFn;
  onNewAnalysis: (prefill?: AnyObj) => void;
  onOpenMarketWatch: (businessId: number) => void;
  onOpenAnalysis: (analysisId: number) => void;
  onOpenChat: (target: { analysis_id?: number; report_id?: number }) => void;
  onNavigate: (page: string) => void;
  onDataChanged: () => void;
}) {
  const [items, setItems] = useState<AnyObj[]>([]);
  const [industries, setIndustries] = useState<string[]>([]);
  const [counts, setCounts] = useState({ total: 0, active: 0, archived: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [q, setQ] = useState('');
  const [stageFilter, setStageFilter] = useState('');
  const [industryFilter, setIndustryFilter] = useState('');
  const [archivedFilter, setArchivedFilter] = useState<'active' | 'archived' | 'all'>('active');
  const [sortBy, setSortBy] = useState<'newest' | 'oldest' | 'name_asc' | 'name_desc'>('newest');

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<AnyObj | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [tab, setTab] = useState<string>('overview');

  const [showCreate, setShowCreate] = useState(false);
  const [showEditMeta, setShowEditMeta] = useState(false);
  const [editForm, setEditForm] = useState<AnyObj>({});
  const [newName, setNewName] = useState('');
  const [newIdea, setNewIdea] = useState('');
  const [newIndustry, setNewIndustry] = useState('');
  const [newLocation, setNewLocation] = useState('');
  const [newBudget, setNewBudget] = useState('');
  const [saving, setSaving] = useState(false);

  async function loadPortfolio() {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ archived: archivedFilter, sort: sortBy });
      if (q.trim()) params.set('q', q.trim());
      if (stageFilter) params.set('stage', stageFilter);
      if (industryFilter) params.set('industry', industryFilter);
      const data = await api(`/api/businesses/portfolio?${params.toString()}`).then((r) => r.json());
      setItems(data.items || []);
      setIndustries(data.industries || []);
      setCounts(data.counts || { total: 0, active: 0, archived: 0 });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load businesses.');
    } finally {
      setLoading(false);
    }
  }

  async function loadDetail(id: number) {
    setDetailLoading(true);
    setError('');
    try {
      const data = await api(`/api/businesses/${id}/detail`).then((r) => r.json());
      setDetail(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load business profile.');
    } finally {
      setDetailLoading(false);
    }
  }

  useEffect(() => {
    loadPortfolio();
  }, [archivedFilter, stageFilter, industryFilter, sortBy]);

  useEffect(() => {
    if (selectedId !== null) loadDetail(selectedId);
  }, [selectedId]);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (newName.trim().length < 2 || newIdea.trim().length < 12) {
      setError('Enter a business name (2+ chars) and idea description (12+ chars).');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const res = await api('/api/businesses', {
        method: 'POST',
        body: JSON.stringify({
          name: newName.trim(),
          idea: newIdea.trim(),
          industry: newIndustry.trim(),
          location: newLocation.trim(),
          startup_budget: newBudget.trim() ? Number(newBudget) : null,
        }),
      }).then((r) => r.json());
      setNewName('');
      setNewIdea('');
      setNewIndustry('');
      setNewLocation('');
      setNewBudget('');
      setShowCreate(false);
      setNotice(`Created "${res.name}".`);
      onDataChanged();
      await loadPortfolio();
      setSelectedId(res.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not create business.');
    } finally {
      setSaving(false);
    }
  }

  async function updateStage(id: number, stage: string) {
    setError('');
    try {
      await api(`/api/businesses/${id}/metadata`, { method: 'PATCH', body: JSON.stringify({ stage }) });
      setNotice(`Updated stage to ${stage}.`);
      await loadDetail(id);
      await loadPortfolio();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to update stage.');
    }
  }

  async function toggleArchive(b: AnyObj) {
    setError('');
    try {
      const action = b.archived_at ? 'restore' : 'archive';
      await api(`/api/businesses/${b.id}/${action}`, { method: 'POST' });
      setNotice(action === 'archive' ? `Archived "${b.name}".` : `Restored "${b.name}".`);
      if (selectedId === b.id) await loadDetail(b.id);
      await loadPortfolio();
      onDataChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Archive operation failed.');
    }
  }

  if (selectedId !== null && detail) {
    const b = detail.business;
    return (
      <section>
        <button type="button" className="back-link" onClick={() => { setSelectedId(null); setDetail(null); }}>
          <ArrowLeft size={13} style={{ verticalAlign: 'middle' }} /> Back to Business Portfolio
        </button>
        {error && <div className="alert" role="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
        {notice && <div className="sw-notice-ok"><span>{notice}</span><button type="button" className="link-button" onClick={() => setNotice('')}>Dismiss</button></div>}

        <div className="sw-page-head">
          <div>
            <div className="eyebrow muted">BUSINESS PROFILE</div>
            <h1>{b.name}</h1>
            <p>{b.industry || 'Industry not set'} · {b.location || 'Location not set'} · Stage: <b>{b.stage}</b> {b.archived_at ? '· Archived' : ''}</p>
          </div>
          <div className="sw-head-actions">
            <select
              className="sw-select"
              aria-label="Update business stage"
              value={b.stage}
              onChange={(e) => updateStage(b.id, e.target.value)}
            >
              <option value="idea">Stage: Idea</option>
              <option value="validating">Stage: Validating</option>
              <option value="pilot">Stage: Pilot</option>
              <option value="operating">Stage: Operating</option>
              <option value="scaling">Stage: Scaling</option>
              <option value="paused">Stage: Paused</option>
            </select>
            <button type="button" className="outline" onClick={() => {
              setEditForm({
                name: b.name || '',
                industry: b.industry || '',
                location: b.location || '',
                target_customers: b.target_customers || '',
                business_model: b.business_model || '',
                timeline: b.timeline || '',
                startup_budget: b.startup_budget ?? '',
                objectives: b.objectives || '',
                notes: b.notes || '',
              });
              setShowEditMeta((v) => !v);
            }}>
              Edit details
            </button>
            <button type="button" className="outline" onClick={() => onOpenMarketWatch(b.id)}>
              <BarChart3 size={14} /> Market Watch
            </button>
            <button type="button" className="outline" onClick={() => toggleArchive(b)}>
              {b.archived_at ? <RotateCcw size={14} /> : <Archive size={14} />}
              {b.archived_at ? 'Restore' : 'Archive'}
            </button>
            <button type="button" className="primary" onClick={() => onNewAnalysis(b)}>
              <Plus size={14} /> Run analysis
            </button>
          </div>
        </div>

        {showEditMeta && (
          <form className="panel sw-form-grid" style={{ marginBottom: 14 }} onSubmit={async (e) => {
            e.preventDefault();
            setError('');
            try {
              await api(`/api/businesses/${b.id}/metadata`, {
                method: 'PATCH',
                body: JSON.stringify({
                  name: editForm.name?.trim(),
                  industry: editForm.industry?.trim() || '',
                  location: editForm.location?.trim() || '',
                  target_customers: editForm.target_customers?.trim() || '',
                  business_model: editForm.business_model?.trim() || '',
                  timeline: editForm.timeline?.trim() || '',
                  startup_budget: editForm.startup_budget === '' ? null : Number(editForm.startup_budget),
                  objectives: editForm.objectives?.trim() || '',
                  notes: editForm.notes?.trim() || '',
                }),
              });
              setShowEditMeta(false);
              setNotice('Saved business details.');
              await loadDetail(b.id);
              await loadPortfolio();
              onDataChanged();
            } catch (err) {
              setError(err instanceof Error ? err.message : 'Could not update business details.');
            }
          }}>
            <h3 className="wide">Edit business profile</h3>
            <label>Business name *<input className="sw-input" value={editForm.name || ''} onChange={(e) => setEditForm({ ...editForm, name: e.target.value })} required /></label>
            <label>Industry<input className="sw-input" value={editForm.industry || ''} onChange={(e) => setEditForm({ ...editForm, industry: e.target.value })} /></label>
            <label>Location<input className="sw-input" value={editForm.location || ''} onChange={(e) => setEditForm({ ...editForm, location: e.target.value })} /></label>
            <label>Business model<input className="sw-input" value={editForm.business_model || ''} onChange={(e) => setEditForm({ ...editForm, business_model: e.target.value })} placeholder="e.g., D2C, B2B SaaS, Local QSR" /></label>
            <label>Startup budget (INR)<input className="sw-input" type="number" min="0" value={editForm.startup_budget ?? ''} onChange={(e) => setEditForm({ ...editForm, startup_budget: e.target.value })} /></label>
            <label>Timeline<input className="sw-input" value={editForm.timeline || ''} onChange={(e) => setEditForm({ ...editForm, timeline: e.target.value })} /></label>
            <label className="wide">Target customers<input className="sw-input" value={editForm.target_customers || ''} onChange={(e) => setEditForm({ ...editForm, target_customers: e.target.value })} /></label>
            <label className="wide">Objectives<textarea className="sw-textarea" rows={2} value={editForm.objectives || ''} onChange={(e) => setEditForm({ ...editForm, objectives: e.target.value })} /></label>
            <label className="wide">Notes<textarea className="sw-textarea" rows={2} value={editForm.notes || ''} onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })} /></label>
            <div className="wide" style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="outline" onClick={() => setShowEditMeta(false)}>Cancel</button>
              <button type="submit" className="primary">Save details</button>
            </div>
          </form>
        )}

        <div className="sw-tabs" role="tablist">
          {PROFILE_TABS.map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              className={`sw-tab ${tab === id ? 'active' : ''}`}
              onClick={() => setTab(id)}
            >
              <Icon size={14} /> {label}
            </button>
          ))}
        </div>

        {detailLoading ? (
          <div className="panel">Loading business profile…</div>
        ) : tab === 'overview' ? (
          <div className="sw-grid-2">
            <div className="panel">
              <h3>Business summary</h3>
              <p style={{ fontSize: 13, color: '#3b434c', lineHeight: 1.55 }}>{b.idea}</p>
              <div className="profile-pairs">
                <span>Target customers</span><b>{b.target_customers || 'Not specified'}</b>
                <span>Business model</span><b>{b.business_model || 'Not specified'}</b>
                <span>Startup budget</span><b>{fmtCurrency(b.startup_budget)}</b>
                <span>Timeline</span><b>{b.timeline || 'Not specified'}</b>
                <span>Objectives</span><b>{b.objectives || 'Not specified'}</b>
                <span>Notes</span><b>{b.notes || 'None'}</b>
              </div>
            </div>
            <div className="panel">
              <h3>Connected workspace records</h3>
              <div className="sw-kpi-grid" style={{ gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', marginTop: 10 }}>
                <div className="sw-kpi-card"><small>Analyses</small><strong>{detail.analyses.length}</strong><span>{detail.scenarios.length} saved scenarios</span></div>
                <div className="sw-kpi-card"><small>Market Watch</small><strong>{detail.market_entities.length}</strong><span>{detail.price_observations.length} price obs · {detail.opportunities.length} opps</span></div>
                <div className="sw-kpi-card"><small>Execution</small><strong>{detail.tasks.length}</strong><span>{detail.pipeline_items.length} pipeline items</span></div>
                <div className="sw-kpi-card"><small>Knowledge</small><strong>{detail.reports.length + detail.assets.length}</strong><span>{detail.reports.length} reports · {detail.assets.length} assets</span></div>
              </div>
            </div>
          </div>
        ) : tab === 'market' ? (
          <div className="panel">
            <div className="panel-head">
              <div><h3>Market entities & price observations</h3><p>Tracked entities and channel-separated prices linked to this business</p></div>
              <button type="button" className="primary" onClick={() => onOpenMarketWatch(b.id)}>Open full Market Watch</button>
            </div>
            {detail.market_entities.length === 0 ? (
              <EmptyPanel icon={BarChart3} title="No competitors or market entities yet" text="Open Market Watch to add competitors, import a CSV/XLSX dataset, or run Tavily discovery." action={<button type="button" className="outline" onClick={() => onOpenMarketWatch(b.id)}>Go to Market Watch</button>} />
            ) : (
              <div className="table-scroll" style={{ marginTop: 10 }}>
                <table>
                  <thead><tr><th>Entity</th><th>Class</th><th>Location</th><th>Data Class</th></tr></thead>
                  <tbody>
                    {detail.market_entities.map((e: AnyObj) => (
                      <tr key={e.id}><td><b>{e.name}</b></td><td><DataBadge label={e.entity_type} variant={e.entity_type === 'channel' ? 'channel' : ''} /></td><td>{e.location || '—'}</td><td><DataBadge label={e.data_class} /></td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ) : tab === 'analyses' ? (
          <div className="panel">
            <div className="panel-head">
              <div><h3>Analyses & scenarios</h3><p>Historical 7-agent runs for {b.name}</p></div>
              <button type="button" className="primary" onClick={() => onNewAnalysis(b)}>New analysis</button>
            </div>
            {detail.analyses.length === 0 ? (
              <EmptyPanel icon={Layers} title="No analyses linked" text="Start a seven-agent analysis using this business profile." />
            ) : (
              <div className="table-scroll" style={{ marginTop: 10 }}>
                <table>
                  <thead><tr><th>ID</th><th>Date</th><th>Mode</th><th>Decision</th><th>Status</th><th /></tr></thead>
                  <tbody>
                    {detail.analyses.map((a: AnyObj) => (
                      <tr key={a.id} onClick={() => onOpenAnalysis(a.id)}>
                        <td><b>#{a.id}</b></td><td>{fmtDate(a.created_at)}</td><td><DataBadge label={a.mode} /></td><td>{a.decision || '—'}</td><td><DataBadge label={a.status} /></td>
                        <td><button type="button" className="outline" onClick={(e) => { e.stopPropagation(); onOpenAnalysis(a.id); }}>Open</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        ) : tab === 'financials' ? (
          <div className="sw-grid-2">
            <div className="panel">
              <h3>Performance KPIs ({detail.kpis.length})</h3>
              {detail.kpis.length === 0 ? <EmptyPanel icon={TrendingUp} title="No KPIs defined" text="Add KPIs in Performance or import metrics via Data Studio." action={<button type="button" className="outline" onClick={() => onNavigate('Performance')}>Open Performance</button>} /> : (
                <ul style={{ paddingLeft: 18 }}>{detail.kpis.map((k: AnyObj) => <li key={k.id}><b>{k.name}</b> ({k.unit}, {k.period_type}) — Target: {k.target_value ?? 'Not set'}</li>)}</ul>
              )}
            </div>
            <div className="panel">
              <h3>Revenue streams & actuals</h3>
              {detail.revenue_actuals.length === 0 && detail.revenue_streams.length === 0 ? <EmptyPanel icon={Wallet} title="No revenue data recorded" text="Enter actual revenue or import historical CSV/XLSX data in Revenue." action={<button type="button" className="outline" onClick={() => onNavigate('Revenue')}>Open Revenue</button>} /> : (
                <div className="table-scroll"><table><thead><tr><th>Date</th><th>Gross Revenue</th><th>Data Class</th></tr></thead><tbody>{detail.revenue_actuals.map((rv: AnyObj) => <tr key={rv.id}><td>{rv.period_date}</td><td>{fmtCurrency(rv.gross_revenue, rv.currency)}</td><td><DataBadge label={rv.data_class} /></td></tr>)}</tbody></table></div>
              )}
            </div>
          </div>
        ) : tab === 'insights' ? (
          <div className="panel">
            <div className="panel-head"><h3>Business insights</h3><button type="button" className="outline" onClick={() => onNavigate('Insights')}>Open Insights workspace</button></div>
            {detail.insights.length === 0 ? <EmptyPanel icon={Lightbulb} title="No insights yet" text="Sync insights from completed analyses and Market Watch opportunities." /> : (
              <div className="table-scroll" style={{ marginTop: 10 }}><table><thead><tr><th>Title</th><th>Category</th><th>Data Class</th><th>Status</th></tr></thead><tbody>{detail.insights.map((i: AnyObj) => <tr key={i.id}><td><b>{i.title}</b></td><td>{i.category}</td><td><DataBadge label={i.data_class} /></td><td><DataBadge label={i.status} /></td></tr>)}</tbody></table></div>
            )}
          </div>
        ) : tab === 'network' ? (
          <div className="panel">
            <div className="panel-head"><h3>Ecosystem & relationships</h3><button type="button" className="outline" onClick={() => onNavigate('Network')}>Open Network</button></div>
            {detail.relationships.length === 0 ? <EmptyPanel icon={GitBranch} title="No relationships recorded" text="Add verified suppliers, partners, distributors, or advisors in Network." /> : (
              <div className="table-scroll" style={{ marginTop: 10 }}><table><thead><tr><th>Entity</th><th>Relationship</th><th>Origin</th><th>Verification</th></tr></thead><tbody>{detail.relationships.map((r: AnyObj) => <tr key={r.id}><td><b>{r.entity_name}</b></td><td>{r.relationship_type}</td><td>{r.origin}</td><td><DataBadge label={r.verification_status} /></td></tr>)}</tbody></table></div>
            )}
          </div>
        ) : tab === 'execution' ? (
          <div className="sw-grid-2">
            <div className="panel">
              <div className="panel-head"><h3>Action Center tasks ({detail.tasks.length})</h3><button type="button" className="outline" onClick={() => onNavigate('Action Center')}>Open</button></div>
              {detail.tasks.length === 0 ? <p className="subtle-note">No tasks yet.</p> : <ul style={{ paddingLeft: 18 }}>{detail.tasks.map((t: AnyObj) => <li key={t.id}><b>{t.title}</b> · <DataBadge label={t.status} /> · {t.source_type}</li>)}</ul>}
            </div>
            <div className="panel">
              <div className="panel-head"><h3>Pipeline items ({detail.pipeline_items.length})</h3><button type="button" className="outline" onClick={() => onNavigate('Pipeline')}>Open</button></div>
              {detail.pipeline_items.length === 0 ? <p className="subtle-note">No pipeline opportunities yet.</p> : <ul style={{ paddingLeft: 18 }}>{detail.pipeline_items.map((p: AnyObj) => <li key={p.id}><b>{p.name}</b> ({p.opportunity_type}) · <DataBadge label={p.stage} /></li>)}</ul>}
            </div>
          </div>
        ) : tab === 'assets' ? (
          <div className="sw-grid-2">
            <div className="panel">
              <div className="panel-head"><h3>Assets ({detail.assets.length})</h3><button type="button" className="outline" onClick={() => onNavigate('Assets')}>Open Assets</button></div>
              {detail.assets.length === 0 ? <p className="subtle-note">No uploaded assets or notes yet.</p> : <ul style={{ paddingLeft: 18 }}>{detail.assets.map((a: AnyObj) => <li key={a.id}><b>{a.title}</b> ({a.asset_type})</li>)}</ul>}
            </div>
            <div className="panel">
              <div className="panel-head"><h3>Exported reports ({detail.reports.length})</h3><button type="button" className="outline" onClick={() => onNavigate('Reports')}>Open Reports</button></div>
              {detail.reports.length === 0 ? <p className="subtle-note">No reports exported yet.</p> : <ul style={{ paddingLeft: 18 }}>{detail.reports.map((r: AnyObj) => <li key={r.id}><FileText size={12} /> Analysis #{r.analysis_id} · {String(r.format).toUpperCase()} · {fmtDate(r.created_at)}</li>)}</ul>}
            </div>
          </div>
        ) : (
          <div className="panel">
            <div className="panel-head">
              <h3>Conversations linked to {b.name}</h3>
              {detail.analyses[0] && (
                <button type="button" className="primary" onClick={() => onOpenChat({ analysis_id: detail.analyses[0].id })}>
                  <MessageSquare size={14} /> Chat with latest analysis
                </button>
              )}
            </div>
            {detail.conversations.length === 0 ? (
              <EmptyPanel icon={MessageSquare} title="No linked conversations yet" text="Start a general chat or attach one of this business's completed analyses discreetly inside the Chat composer." action={<button type="button" className="outline" onClick={() => onNavigate('Chat')}>Open Chat</button>} />
            ) : (
              <ul style={{ paddingLeft: 18 }}>{detail.conversations.map((c: AnyObj) => <li key={c.id}><b>{c.title}</b> · updated {fmtDate(c.updated_at)}</li>)}</ul>
            )}
          </div>
        )}
      </section>
    );
  }

  return (
    <section>
      <div className="sw-page-head">
        <div>
          <div className="eyebrow muted">CORE WORKSPACE / PORTFOLIO</div>
          <h1>Businesses</h1>
          <p>Central portfolio connecting analyses, Market Watch, financials, network, pipeline, assets, and execution tasks.</p>
        </div>
        <div className="sw-head-actions">
          <button type="button" className="primary" onClick={() => setShowCreate((v) => !v)}>
            <Plus size={15} /> New business
          </button>
        </div>
      </div>

      {error && <div className="alert" role="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      {notice && <div className="sw-notice-ok"><span>{notice}</span><button type="button" className="link-button" onClick={() => setNotice('')}>Dismiss</button></div>}

      {showCreate && (
        <form className="panel" style={{ marginBottom: 14 }} onSubmit={handleCreate}>
          <h3 style={{ marginBottom: 10 }}>Create business record</h3>
          <div className="sw-form-grid">
            <label>Business name *<input className="sw-input" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="e.g., Burger Shop — RT Nagar" required /></label>
            <label>Industry<input className="sw-input" value={newIndustry} onChange={(e) => setNewIndustry(e.target.value)} placeholder="e.g., Restaurant / QSR" /></label>
            <label>Location<input className="sw-input" value={newLocation} onChange={(e) => setNewLocation(e.target.value)} placeholder="e.g., RT Nagar, Bengaluru" /></label>
            <label>Startup budget (INR)<input className="sw-input" type="number" min="0" value={newBudget} onChange={(e) => setNewBudget(e.target.value)} placeholder="Optional" /></label>
            <label className="wide">Business idea / description *<textarea className="sw-textarea" rows={2} value={newIdea} onChange={(e) => setNewIdea(e.target.value)} placeholder="Describe the venture, offering, and target market (min 12 characters)..." required /></label>
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 10 }}>
            <button type="button" className="outline" onClick={() => setShowCreate(false)}>Cancel</button>
            <button type="submit" className="primary" disabled={saving}>{saving ? 'Saving…' : 'Save business'}</button>
          </div>
        </form>
      )}

      <div className="sw-kpi-grid">
        <div className="sw-kpi-card"><small><Briefcase size={13} /> Active businesses</small><strong>{counts.active}</strong><span>{counts.archived} archived</span></div>
        <div className="sw-kpi-card"><small><Layers size={13} /> Total linked analyses</small><strong>{items.reduce((s, x) => s + (x.analysis_count || 0), 0)}</strong><span>Across current filter</span></div>
        <div className="sw-kpi-card"><small><BarChart3 size={13} /> Tracked market entities</small><strong>{items.reduce((s, x) => s + (x.competitor_count || 0), 0)}</strong><span>Competitors, benchmarks & channels</span></div>
        <div className="sw-kpi-card"><small><CheckSquare size={13} /> Open action items</small><strong>{items.reduce((s, x) => s + (x.task_count || 0), 0)}</strong><span>Linked roadmap & opportunity tasks</span></div>
      </div>

      <div className="sw-filter-bar">
        <div className="searchbox" style={{ background: '#fff' }}>
          <Search size={14} />
          <input type="search" placeholder="Search businesses…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && loadPortfolio()} />
        </div>
        <button type="button" className="outline" onClick={loadPortfolio}>Search</button>
        <select aria-label="Filter by stage" value={stageFilter} onChange={(e) => setStageFilter(e.target.value)}>
          <option value="">All stages</option>
          <option value="idea">Idea</option>
          <option value="validating">Validating</option>
          <option value="pilot">Pilot</option>
          <option value="operating">Operating</option>
          <option value="scaling">Scaling</option>
          <option value="paused">Paused</option>
        </select>
        <select aria-label="Filter by industry" value={industryFilter} onChange={(e) => setIndustryFilter(e.target.value)}>
          <option value="">All industries</option>
          {industries.map((ind) => <option key={ind} value={ind}>{ind}</option>)}
        </select>
        <select aria-label="Filter by archive status" value={archivedFilter} onChange={(e) => setArchivedFilter(e.target.value as 'active' | 'archived' | 'all')}>
          <option value="active">Active</option>
          <option value="archived">Archived</option>
          <option value="all">All</option>
        </select>
        <select aria-label="Sort businesses" value={sortBy} onChange={(e) => setSortBy(e.target.value as any)}>
          <option value="newest">Sort: Newest</option>
          <option value="oldest">Sort: Oldest</option>
          <option value="name_asc">Sort: Name A–Z</option>
          <option value="name_desc">Sort: Name Z–A</option>
        </select>
      </div>

      {loading ? (
        <div className="panel">Loading business portfolio…</div>
      ) : items.length === 0 ? (
        <EmptyPanel
          icon={Briefcase}
          title="No businesses match this filter"
          text="Create a business record to organise Market Watch observations, analyses, revenue tracking, network relationships, and tasks in one place."
          action={<button type="button" className="primary" onClick={() => setShowCreate(true)}>Create business</button>}
        />
      ) : (
        <div className="sw-grid-3">
          {items.map((b) => (
            <div className={`sw-biz-card ${b.archived_at ? 'archived-card' : ''}`} key={b.id}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                <div>
                  <b style={{ fontSize: 14, color: '#161a1d' }}>{b.name}</b>
                  <div style={{ fontSize: 11.5, color: '#6b7280', marginTop: 2 }}>{b.industry || 'General'} · {b.location || 'Location unset'}</div>
                </div>
                <DataBadge label={b.stage || 'idea'} />
              </div>
              <p style={{ margin: 0, fontSize: 12, color: '#4e5660', lineHeight: 1.45, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
                {b.idea}
              </p>
              <div className="sw-biz-stats">
                <div><b>{b.analysis_count}</b><small>Analyses</small></div>
                <div><b>{b.competitor_count}</b><small>Entities</small></div>
                <div><b>{b.task_count}</b><small>Tasks</small></div>
                <div><b>{b.report_count}</b><small>Reports</small></div>
              </div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <span style={{ fontSize: 11, color: '#707882' }}>
                  {b.latest_decision ? `Latest: ${b.latest_decision}` : `Updated ${fmtDate(b.last_activity_at)}`}
                </span>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button type="button" className="outline" onClick={() => {
              setEditForm({
                name: b.name || '',
                industry: b.industry || '',
                location: b.location || '',
                target_customers: b.target_customers || '',
                business_model: b.business_model || '',
                timeline: b.timeline || '',
                startup_budget: b.startup_budget ?? '',
                objectives: b.objectives || '',
                notes: b.notes || '',
              });
              setShowEditMeta((v) => !v);
            }}>
              Edit details
            </button>
            <button type="button" className="outline" onClick={() => onOpenMarketWatch(b.id)}>Market Watch</button>
                  <button type="button" className="primary" onClick={() => { setTab('overview'); setSelectedId(b.id); }}>
                    Open <ArrowRight size={13} />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
