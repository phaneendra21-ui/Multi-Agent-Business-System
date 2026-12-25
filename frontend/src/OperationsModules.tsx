import { ChangeEvent, FormEvent, useEffect, useState } from 'react';
import {
  CheckSquare,
  Download,
  FolderArchive,
  Plus,
  Shield,
  Trash2,
  TrendingUp,
} from 'lucide-react';
import { ApiFn, DataBadge, EmptyPanel, apiUrl, fmtCurrency, fmtDate } from './uiUtils';

type AnyObj = Record<string, any>;
const STAGES = ['identified', 'contacted', 'evaluating', 'negotiating', 'won', 'lost'] as const;

export function PipelinePage({ api, businesses }: { api: ApiFn; businesses: AnyObj[] }) {
  const [items, setItems] = useState<AnyObj[]>([]);
  const [view, setView] = useState<'board' | 'table'>('board');
  const [filterBiz, setFilterBiz] = useState('');
  const [filterStage, setFilterStage] = useState('');
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState('');
  const [oppType, setOppType] = useState('partnership');
  const [bizId, setBizId] = useState('');
  const [estVal, setEstVal] = useState('');
  const [nextAction, setNextAction] = useState('');
  const [error, setError] = useState('');

  async function load() {
    try {
      const p = new URLSearchParams();
      if (filterBiz) p.set('business_id', filterBiz);
      if (filterStage) p.set('stage', filterStage);
      const q = p.toString();
      setItems(await api(`/api/ops/pipeline${q ? '?' + q : ''}`).then((r) => r.json()));
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load pipeline.'); }
  }
  useEffect(() => { load(); }, [filterBiz, filterStage]);

  async function create(e: FormEvent) {
    e.preventDefault();
    setError('');
    try {
      await api('/api/ops/pipeline', {
        method: 'POST',
        body: JSON.stringify({
          business_id: bizId ? Number(bizId) : null,
          name: name.trim(),
          opportunity_type: oppType,
          estimated_value: estVal ? Number(estVal) : null,
          next_action: nextAction.trim(),
        }),
      });
      setName(''); setEstVal(''); setNextAction(''); setShowAdd(false); load();
    } catch (err) { setError(err instanceof Error ? err.message : 'Could not create pipeline item.'); }
  }

  return (
    <section>
      <div className="sw-page-head">
        <div><div className="eyebrow muted">EXECUTION & GOVERNANCE</div><h1>Pipeline</h1><p>Business-development opportunities across customers, partnerships, suppliers, distribution, funding, and expansion.</p></div>
        <div className="sw-head-actions">
          <button type="button" className={`outline ${view === 'board' ? 'active' : ''}`} onClick={() => setView('board')}>Board</button>
          <button type="button" className={`outline ${view === 'table' ? 'active' : ''}`} onClick={() => setView('table')}>Table</button>
          <button type="button" className="primary" onClick={() => setShowAdd((v) => !v)}><Plus size={14} /> Add opportunity</button>
        </div>
      </div>
      {error && <div className="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      <div className="sw-filter-bar">
        <select aria-label="Filter pipeline by business" value={filterBiz} onChange={(e) => setFilterBiz(e.target.value)}><option value="">All businesses</option>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select>
        <select aria-label="Filter pipeline by stage" value={filterStage} onChange={(e) => setFilterStage(e.target.value)}><option value="">All stages</option>{STAGES.map((s) => <option key={s} value={s}>{s}</option>)}</select>
      </div>
      {showAdd && (
        <form className="panel sw-form-grid" style={{ marginBottom: 14 }} onSubmit={create}>
          <label>Name *<input className="sw-input" value={name} onChange={(e) => setName(e.target.value)} required /></label>
          <label>Type<select className="sw-select" value={oppType} onChange={(e) => setOppType(e.target.value)}><option value="customer">Customer / Prospect</option><option value="partnership">Partnership</option><option value="supplier">Supplier</option><option value="distribution">Distribution</option><option value="investor">Investor / Funding</option><option value="expansion">Expansion</option></select></label>
          <label>Business<select className="sw-select" value={bizId} onChange={(e) => setBizId(e.target.value)}><option value="">Workspace-wide</option>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
          <label>Estimated value (INR, optional)<input className="sw-input" type="number" min="0" value={estVal} onChange={(e) => setEstVal(e.target.value)} /></label>
          <label className="wide">Next action<input className="sw-input" value={nextAction} onChange={(e) => setNextAction(e.target.value)} /></label>
          <div className="wide" style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}><button type="button" className="outline" onClick={() => setShowAdd(false)}>Cancel</button><button type="submit" className="primary">Save</button></div>
        </form>
      )}
      {items.length === 0 ? <EmptyPanel icon={TrendingUp} title="Pipeline is empty" text="Track real partnerships, supplier negotiations, pilots, or funding leads without fake prospects." /> : view === 'board' ? (
        <div className="sw-kanban">
          {STAGES.map((stage) => {
            const colItems = items.filter((i) => i.stage === stage);
            return (
              <div className="sw-kanban-col" key={stage}>
                <header><span>{stage}</span><span>{colItems.length}</span></header>
                {colItems.map((i) => (
                  <div className="sw-kanban-card" key={i.id}>
                    <b>{i.name}</b>
                    <small>{i.opportunity_type} · {i.business_name}</small>
                    {i.estimated_value != null && <small>Est: {fmtCurrency(i.estimated_value, i.currency)}</small>}
                    <select className="sw-select" style={{ fontSize: 11, padding: 4 }} value={i.stage} onChange={async (e) => { await api(`/api/ops/pipeline/${i.id}`, { method: 'PATCH', body: JSON.stringify({ stage: e.target.value }) }); load(); }}>
                      {STAGES.map((s) => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      ) : (
        <div className="panel table-panel"><div className="table-scroll">
          <table>
            <thead><tr><th>Name</th><th>Type</th><th>Stage</th><th>Est. Value</th><th>Next Action</th><th>Task</th></tr></thead>
            <tbody>
              {items.map((i) => (
                <tr key={i.id}>
                  <td><b>{i.name}</b><small style={{ display: 'block', color: '#707882' }}>{i.business_name}</small></td>
                  <td>{i.opportunity_type}</td><td><DataBadge label={i.stage} /></td>
                  <td>{i.estimated_value != null ? `${fmtCurrency(i.estimated_value, i.currency)} (est.)` : '—'}</td>
                  <td>{i.next_action || '—'}{i.history?.length > 0 && <small style={{ display: 'block', color: '#707882' }}>Latest: {i.history[0].from_stage} → {i.history[0].to_stage}</small>}</td>
                  <td style={{ display: 'flex', gap: 6 }}>
                    <button type="button" className="outline" onClick={async () => { try { await api(`/api/ops/pipeline/${i.id}/create-task`, { method: 'POST' }); load(); } catch (err) { setError(err instanceof Error ? err.message : 'Task creation failed.'); } }}>{i.linked_task_id ? 'Linked' : 'Create task'}</button>
                    <button type="button" className="icon-button" aria-label={`Delete pipeline ${i.name}`} onClick={async () => { try { await api(`/api/ops/pipeline/${i.id}`, { method: 'DELETE' }); load(); } catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); } }}><Trash2 size={13} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div></div>
      )}
    </section>
  );
}

export function AssetsPage({ api, businesses }: { api: ApiFn; businesses: AnyObj[] }) {
  const [data, setData] = useState<AnyObj>({ assets: [], linked_reports: [] });
  const [title, setTitle] = useState('');
  const [bizId, setBizId] = useState('');
  const [note, setNote] = useState('');
  const [filePayload, setFilePayload] = useState<{ filename: string; content_base64: string } | null>(null);
  const [error, setError] = useState('');

  async function load() {
    setData(await api('/api/ops/assets').then((r) => r.json()));
  }
  useEffect(() => { load(); }, []);

  function onFile(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (!f) return;
    if (f.size > 8 * 1024 * 1024) { setError('Asset file exceeds 8 MB limit.'); return; }
    const reader = new FileReader();
    reader.onload = () => {
      const s = String(reader.result || '');
      setFilePayload({ filename: f.name, content_base64: s.slice(s.indexOf(',') + 1) });
      if (!title) setTitle(f.name);
    };
    reader.readAsDataURL(f);
  }

  return (
    <section>
      <div className="sw-page-head">
        <div><div className="eyebrow muted">EXECUTION & GOVERNANCE</div><h1>Assets</h1><p>Owner-scoped documents, notes, datasets, and linked PDF/DOCX reports stored outside public web roots.</p></div>
      </div>
      {error && <div className="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      <form className="panel sw-form-grid" style={{ marginBottom: 14 }} onSubmit={async (e) => {
        e.preventDefault(); setError('');
        try {
          await api('/api/ops/assets', { method: 'POST', body: JSON.stringify({ title: title.trim(), business_id: bizId ? Number(bizId) : null, content_text: note.trim(), filename: filePayload?.filename || '', content_base64: filePayload?.content_base64 || '' }) });
          setTitle(''); setNote(''); setFilePayload(null); load();
        } catch (err) { setError(err instanceof Error ? err.message : 'Upload failed.'); }
      }}>
        <h3 className="wide">Add note or upload document (.pdf, .docx, .csv, .xlsx, .txt, .md, .png, .jpg, max 8 MB)</h3>
        <label>Title *<input className="sw-input" value={title} onChange={(e) => setTitle(e.target.value)} required /></label>
        <label>Business<select className="sw-select" value={bizId} onChange={(e) => setBizId(e.target.value)}><option value="">Workspace-wide</option>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
        <label className="wide">Note / description<textarea className="sw-textarea" rows={2} value={note} onChange={(e) => setNote(e.target.value)} /></label>
        <label>Attach file (optional)<input className="sw-input" type="file" onChange={onFile} /></label>
        <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'flex-end' }}><button type="submit" className="primary">Save asset</button></div>
      </form>
      <div className="sw-grid-2">
        <div className="panel table-panel">
          <div className="table-toolbar"><b>Saved assets ({data.assets.length})</b></div>
          <div className="table-scroll">
            <table>
              <thead><tr><th>Title</th><th>Type</th><th>Business</th><th>Actions</th></tr></thead>
              <tbody>
                {data.assets.map((a: AnyObj) => (
                  <tr key={a.id}>
                    <td><b>{a.title}</b>{a.filename && <small style={{ display: 'block', color: '#707882' }}>{a.filename}</small>}</td>
                    <td><DataBadge label={a.asset_type} /></td><td>{a.business_name}</td>
                    <td style={{ display: 'flex', gap: 6 }}>
                      {a.has_file && <a className="outline" href={apiUrl(`/api/ops/assets/${a.id}/download`)} target="_blank" rel="noopener noreferrer" style={{ padding: '4px 8px' }}><Download size={13} /></a>}
                      <button type="button" className="icon-button" aria-label={`Delete ${a.title}`} onClick={async () => { await api(`/api/ops/assets/${a.id}`, { method: 'DELETE' }); load(); }}><Trash2 size={13} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!data.assets.length && <EmptyPanel icon={FolderArchive} title="No assets uploaded" text="Upload business quotes, specs, or notes securely above." />}
          </div>
        </div>
        <div className="panel table-panel">
          <div className="table-toolbar"><b>Linked exported reports ({data.linked_reports.length})</b></div>
          <div className="table-scroll">
            <table>
              <thead><tr><th>Business</th><th>Format</th><th>Date</th></tr></thead>
              <tbody>
                {data.linked_reports.map((r: AnyObj) => (
                  <tr key={r.id}><td><b>{r.business_name}</b></td><td><DataBadge label={String(r.format).toUpperCase()} /></td><td>{fmtDate(r.created_at)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </section>
  );
}

export function SecurityPage({ api }: { api: ApiFn }) {
  const [data, setData] = useState<AnyObj | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  async function load() {
    setData(await api('/api/ops/security/overview').then((r) => r.json()));
  }
  useEffect(() => { load(); }, []);

  const posture = data?.posture || {};
  if (!data && !error) {
    return (
      <section>
        <div className="sw-page-head">
          <div><div className="eyebrow muted">EXECUTION & GOVERNANCE</div><h1>Security</h1><p>Actual application security controls, active sessions, and audit events.</p></div>
        </div>
        <div className="panel">Loading security posture and active sessions…</div>
      </section>
    );
  }
  return (
    <section>
      <div className="sw-page-head">
        <div><div className="eyebrow muted">EXECUTION & GOVERNANCE</div><h1>Security</h1><p>Actual application security controls, active sessions, and audit events. Zero fake "100% secure" scores.</p></div>
      </div>
      {error && <div className="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      {notice && <div className="sw-notice-ok"><span>{notice}</span><button type="button" className="link-button" onClick={() => setNotice('')}>Dismiss</button></div>}
      <div className="sw-grid-2">
        <div className="panel">
          <h3><Shield size={15} style={{ verticalAlign: 'middle' }} /> Authentication & isolation posture</h3>
          <div className="profile-pairs" style={{ marginTop: 10 }}>
            <span>Password hashing</span><b>{posture.password_hashing || '—'}</b>
            <span>Session storage</span><b>{posture.session_storage || '—'}</b>
            <span>CSRF protection</span><b>{posture.csrf_protection || '—'}</b>
            <span>Cookie Secure flag</span><b>{posture.cookie_secure_flag ? 'Enabled (HTTPS)' : 'False (local HTTP mode)'}</b>
            <span>Registration</span><b>{posture.registration_open ? 'Open' : 'Closed'}</b>
            <span>AI rate limit</span><b>{posture.ai_rate_limiting ? `${posture.ai_rate_limit_per_minute}/min per user` : 'Disabled'}</b>
            <span>Data isolation</span><b>{posture.owner_isolation || '—'}</b>
          </div>
          <p className="subtle-note" style={{ marginTop: 10 }}>{posture.disclosure}</p>
        </div>
        <div className="panel">
          <h3>Active sessions ({(data?.active_sessions || []).length})</h3>
          <div className="table-scroll" style={{ marginTop: 10 }}>
            <table>
              <thead><tr><th>Session</th><th>Last seen</th><th>Expires</th><th /></tr></thead>
              <tbody>
                {(data?.active_sessions || []).map((s: AnyObj) => (
                  <tr key={s.id}>
                    <td>#{s.id} {s.is_current && <DataBadge label="current" variant="observed" />}</td>
                    <td>{fmtDate(s.last_seen_at)}</td>
                    <td>{fmtDate(s.expires_at)}</td>
                    <td>{!s.is_current ? <button type="button" className="outline" onClick={async () => { try { await api(`/api/ops/security/sessions/${s.id}/revoke`, { method: 'POST' }); setNotice(`Revoked session #${s.id}.`); load(); } catch (e) { setError(e instanceof Error ? e.message : 'Revoke failed.'); } }}>Revoke</button> : <span className="subtle-note">Current</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
      <div className="panel table-panel">
        <div className="table-toolbar"><b>Recent audit events</b></div>
        <div className="table-scroll">
          <table>
            <thead><tr><th>When</th><th>Event</th><th>Resource</th><th>Summary</th></tr></thead>
            <tbody>
              {(data?.audit_events || []).map((e: AnyObj) => (
                <tr key={e.id}><td>{fmtDate(e.created_at)}</td><td><DataBadge label={e.event_type} /></td><td>{e.resource_type || '—'}</td><td>{e.summary}</td></tr>
              ))}
            </tbody>
          </table>
          {!(data?.audit_events || []).length && <EmptyPanel icon={Shield} title="No audit events logged yet" text="Mutations such as archiving businesses, importing datasets, revoking sessions, or converting insights appear here." />}
        </div>
      </div>
    </section>
  );
}

export function ActionCenterPage({ api, businesses }: { api: ApiFn; businesses: AnyObj[] }) {
  const [data, setData] = useState<AnyObj>({ tasks: [], counts: { total: 0, not_started: 0, in_progress: 0, completed: 0, blocked: 0 } });
  const [statusFilter, setStatusFilter] = useState('');
  const [sourceFilter, setSourceFilter] = useState('');
  const [title, setTitle] = useState('');
  const [bizId, setBizId] = useState('');
  const [priority, setPriority] = useState('medium');
  const [due, setDue] = useState('');
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editNote, setEditNote] = useState('');
  const [editEvidence, setEditEvidence] = useState('');
  const [error, setError] = useState('');

  async function load() {
    try {
      const params = new URLSearchParams();
      if (statusFilter) params.set('status', statusFilter);
      if (sourceFilter) params.set('source_type', sourceFilter);
      const q = params.toString();
      setData(await api(`/api/ops/tasks${q ? '?' + q : ''}`).then((r) => r.json()));
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load tasks.'); }
  }
  useEffect(() => { load(); }, [statusFilter, sourceFilter]);

  return (
    <section>
      <div className="sw-page-head">
        <div><div className="eyebrow muted">EXECUTION & GOVERNANCE</div><h1>Action Center</h1><p>Unified tasks linked back to roadmaps, Market Watch opportunities, insights, and pipeline deals.</p></div>
      </div>
      {error && <div className="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      <div className="sw-kpi-grid">
        <div className="sw-kpi-card"><small>Total tasks</small><strong>{data.counts.total}</strong></div>
        <div className="sw-kpi-card"><small>Not started</small><strong>{data.counts.not_started}</strong></div>
        <div className="sw-kpi-card"><small>In progress</small><strong>{data.counts.in_progress}</strong></div>
        <div className="sw-kpi-card"><small>Completed</small><strong>{data.counts.completed}</strong></div>
      </div>
      <form className="panel sw-form-grid" style={{ marginBottom: 14 }} onSubmit={async (e) => {
        e.preventDefault();
        if (!title.trim()) return;
        setError('');
        try {
          await api('/api/ops/tasks', { method: 'POST', body: JSON.stringify({ title: title.trim(), business_id: bizId ? Number(bizId) : null, priority, due_date: due || null, source_type: 'manual' }) });
          setTitle(''); setDue(''); load();
        } catch (err) { setError(err instanceof Error ? err.message : 'Could not create task.'); }
      }}>
        <label>New task *<input className="sw-input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g., Visit 3 RT Nagar burger peers to verify counter prices" required /></label>
        <label>Business<select className="sw-select" value={bizId} onChange={(e) => setBizId(e.target.value)}><option value="">Workspace-wide</option>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
        <label>Priority<select className="sw-select" value={priority} onChange={(e) => setPriority(e.target.value)}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></label>
        <label>Due date<input className="sw-input" type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
        <div className="wide" style={{ display: 'flex', justifyContent: 'flex-end' }}><button type="submit" className="primary"><Plus size={14} /> Add task</button></div>
      </form>
      <div className="sw-filter-bar">
        <select aria-label="Filter tasks by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}><option value="">All statuses</option><option value="not_started">Not started</option><option value="in_progress">In progress</option><option value="completed">Completed</option><option value="blocked">Blocked</option></select>
        <select aria-label="Filter tasks by origin" value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}><option value="">All origins</option><option value="manual">Manual</option><option value="roadmap">Roadmap</option><option value="opportunity">Opportunity</option><option value="insight">Insight</option><option value="pipeline">Pipeline</option></select>
      </div>
      <div className="panel table-panel">
        <div className="table-scroll">
          <table>
            <thead><tr><th>Task</th><th>Origin</th><th>Priority</th><th>Due</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {data.tasks.map((t: AnyObj) => (
                <tr key={t.id}>
                  <td>
                    <b>{t.title}</b>
                    <small style={{ display: 'block', color: '#707882' }}>{t.business_name}{t.notes ? ` · ${t.notes}` : ''}</small>
                    {editingId === t.id && (
                      <div style={{ display: 'grid', gap: 6, marginTop: 6, minWidth: 260 }}>
                        <input className="sw-input" placeholder="Notes…" value={editNote} onChange={(e) => setEditNote(e.target.value)} />
                        <input className="sw-input" placeholder="Completion evidence / link…" value={editEvidence} onChange={(e) => setEditEvidence(e.target.value)} />
                        <div style={{ display: 'flex', gap: 6 }}>
                          <button type="button" className="primary" onClick={async () => {
                            try { await api(`/api/ops/tasks/${t.id}`, { method: 'PATCH', body: JSON.stringify({ notes: editNote, completion_evidence: editEvidence }) }); setEditingId(null); load(); }
                            catch (err) { setError(err instanceof Error ? err.message : 'Save failed.'); }
                          }}>Save</button>
                          <button type="button" className="outline" onClick={() => setEditingId(null)}>Cancel</button>
                        </div>
                      </div>
                    )}
                  </td>
                  <td><DataBadge label={t.source_type} /></td>
                  <td><DataBadge label={t.priority} /></td>
                  <td>{t.due_date || '—'}</td>
                  <td>
                    <select className="sw-select" style={{ fontSize: 11.5, padding: 4 }} value={t.status} onChange={async (e) => {
                      try { await api(`/api/ops/tasks/${t.id}`, { method: 'PATCH', body: JSON.stringify({ status: e.target.value }) }); load(); }
                      catch (err) { setError(err instanceof Error ? err.message : 'Status update failed.'); }
                    }}>
                      <option value="not_started">Not started</option><option value="in_progress">In progress</option><option value="completed">Completed</option><option value="blocked">Blocked</option>
                    </select>
                  </td>
                  <td style={{ display: 'flex', gap: 6 }}>
                    <button type="button" className="outline" style={{ padding: '4px 8px', fontSize: 11 }} onClick={() => { setEditingId(editingId === t.id ? null : t.id); setEditNote(t.notes || ''); setEditEvidence(t.completion_evidence || ''); }}>Notes</button>
                    <button type="button" className="icon-button" aria-label={`Delete ${t.title}`} onClick={async () => {
                      try { await api(`/api/ops/tasks/${t.id}`, { method: 'DELETE' }); load(); }
                      catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); }
                    }}><Trash2 size={13} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!data.tasks.length && <EmptyPanel icon={CheckSquare} title="No action items yet" text="Add tasks above or convert opportunities, insights, and pipeline items into executable tasks." />}
        </div>
      </div>
    </section>
  );
}
