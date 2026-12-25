import { FormEvent, useEffect, useState } from 'react';
import {
  Archive,
  Calendar,
  CheckCircle2,
  ExternalLink,
  GitBranch,
  Link2,
  Mail,
  MapPin,
  Pencil,
  Phone,
  Plus,
  RotateCcw,
  Search,
  ShieldCheck,
  Trash2,
  User,
  X,
} from 'lucide-react';
import { ApiFn, DataBadge, EmptyPanel, fmtDate } from './uiUtils';

type AnyObj = Record<string, any>;

const REL_TYPES = [
  ['supplier', 'Supplier'],
  ['customer', 'Customer'],
  ['distributor', 'Distributor'],
  ['partner', 'Partner'],
  ['investor', 'Investor'],
  ['advisor', 'Advisor'],
  ['competitor', 'Competitor'],
  ['industry_org', 'Industry org'],
] as const;

const VERIFY_STATES = [
  ['unverified', 'Unverified'],
  ['pending_verification', 'Verification pending'],
  ['verified', 'Verified'],
  ['rejected', 'Rejected'],
] as const;

function verifyBadgeClass(status: string): 'observed' | 'demo' | 'user_supplied' {
  if (status === 'verified') return 'observed';
  if (status === 'pending_verification' || status === 'rejected') return 'demo';
  return 'user_supplied';
}

function emptyCreateForm(defaultBizId: number) {
  return {
    business_id: defaultBizId,
    entity_name: '',
    relationship_type: 'supplier',
    location: '',
    description: '',
    business_relevance: '',
    contact_person: '',
    contact_email: '',
    contact_phone: '',
    website: '',
    relationship_owner: '',
    follow_up_date: '',
    tags: '',
    notes: '',
    source_title: '',
    source_url: '',
    observed_date: '',
  };
}

export default function NetworkPage({ api, businesses }: { api: ApiFn; businesses: AnyObj[] }) {
  const [businessId, setBusinessId] = useState<string>('');
  const [typeFilter, setTypeFilter] = useState('');
  const [verifyFilter, setVerifyFilter] = useState('');
  const [locationFilter, setLocationFilter] = useState('');
  const [sortBy, setSortBy] = useState('newest');
  const [includeArchived, setIncludeArchived] = useState(false);
  const [q, setQ] = useState('');

  const [rows, setRows] = useState<AnyObj[]>([]);
  const [summary, setSummary] = useState<AnyObj>({
    total: 0,
    verified: 0,
    pending_verification: 0,
    unverified: 0,
    rejected: 0,
    archived: 0,
    by_type: [],
    by_business: [],
  });
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState(() => emptyCreateForm(businesses[0]?.id || 0));

  const [selected, setSelected] = useState<AnyObj | null>(null);
  const [linkOptions, setLinkOptions] = useState<{ analyses: AnyObj[]; signals: AnyObj[] }>({ analyses: [], signals: [] });
  const [editMode, setEditMode] = useState(false);
  const [editForm, setEditForm] = useState<AnyObj>({});

  const [verifyStatus, setVerifyStatus] = useState('unverified');
  const [verifyNotes, setVerifyNotes] = useState('');
  const [verifySource, setVerifySource] = useState('');

  const [linkAnalysisId, setLinkAnalysisId] = useState('');
  const [linkRec, setLinkRec] = useState('');
  const [linkSignalId, setLinkSignalId] = useState('');

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function load() {
    setError('');
    try {
      const p = new URLSearchParams();
      if (businessId) p.set('business_id', businessId);
      if (typeFilter) p.set('relationship_type', typeFilter);
      if (verifyFilter) p.set('verification_status', verifyFilter);
      if (locationFilter.trim()) p.set('location', locationFilter.trim());
      if (q.trim()) p.set('q', q.trim());
      if (includeArchived) p.set('include_archived', 'true');
      p.set('sort', sortBy);

      const sp = new URLSearchParams();
      if (businessId) sp.set('business_id', businessId);

      const [listData, sumData] = await Promise.all([
        api(`/api/growth/network?${p.toString()}`).then((r) => r.json()),
        api(`/api/growth/network/summary?${sp.toString()}`).then((r) => r.json()),
      ]);
      setRows(Array.isArray(listData) ? listData : []);
      setSummary(sumData || summary);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load network.');
    }
  }

  useEffect(() => {
    load();
  }, [businessId, typeFilter, verifyFilter, sortBy, includeArchived]);

  async function openDetail(row: AnyObj) {
    setError('');
    setNotice('');
    setEditMode(false);
    try {
      const [detail, opts] = await Promise.all([
        api(`/api/growth/network/${row.id}`).then((r) => r.json()),
        api(`/api/growth/network/options/${row.business_id}`).then((r) => r.json()),
      ]);
      setSelected(detail);
      setLinkOptions(opts || { analyses: [], signals: [] });
      setVerifyStatus(detail.verification_status === 'source_linked' ? 'pending_verification' : detail.verification_status || 'unverified');
      setVerifyNotes(detail.verification_notes || '');
      setVerifySource(detail.verification_source || '');
      setLinkAnalysisId(detail.linked_analysis_id ? String(detail.linked_analysis_id) : '');
      setLinkRec(detail.linked_recommendation || '');
      setLinkSignalId(detail.linked_market_signal_id ? String(detail.linked_market_signal_id) : '');
      setEditForm({
        entity_name: detail.entity_name || '',
        relationship_type: detail.relationship_type || 'supplier',
        location: detail.location || '',
        description: detail.description || '',
        business_relevance: detail.business_relevance || '',
        contact_person: detail.contact_person || '',
        contact_email: detail.contact_email || '',
        contact_phone: detail.contact_phone || '',
        website: detail.website || '',
        relationship_owner: detail.relationship_owner || '',
        follow_up_date: detail.follow_up_date || '',
        tags: (detail.tags || []).join(', '),
        notes: detail.notes || '',
        source_title: detail.source_title || '',
        source_url: detail.source_url || '',
        observed_date: detail.observed_date || '',
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load relationship details.');
    }
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const created = await api('/api/growth/network', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          business_id: Number(form.business_id || businesses[0]?.id),
          tags: form.tags.split(',').map((s) => s.trim()).filter(Boolean),
        }),
      }).then((r) => r.json());
      setForm(emptyCreateForm(Number(businessId) || businesses[0]?.id || 0));
      setShowAdd(false);
      setNotice(`Added '${created.entity_name}' as unverified. Verify explicitly after reviewing evidence.`);
      await load();
      await openDetail(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save relationship.');
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveEdit(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await api(`/api/growth/network/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          ...editForm,
          tags: String(editForm.tags || '').split(',').map((s) => s.trim()).filter(Boolean),
        }),
      }).then((r) => r.json());
      setSelected(updated);
      setEditMode(false);
      setNotice('Relationship details updated. Verification status was preserved.');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update relationship.');
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await api(`/api/growth/network/${selected.id}/verify`, {
        method: 'POST',
        body: JSON.stringify({
          verification_status: verifyStatus,
          verification_notes: verifyNotes,
          verification_source: verifySource,
        }),
      }).then((r) => r.json());
      setSelected(updated);
      setNotice(`Verification status updated to ${verifyStatus.replaceAll('_', ' ')}.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not update verification status.');
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveLinks(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await api(`/api/growth/network/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          linked_analysis_id: linkAnalysisId ? Number(linkAnalysisId) : 0,
          linked_recommendation: linkRec,
          linked_market_signal_id: linkSignalId ? Number(linkSignalId) : 0,
        }),
      }).then((r) => r.json());
      setSelected(updated);
      setNotice('Strategic associations saved.');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save strategic associations.');
    } finally {
      setBusy(false);
    }
  }

  async function handleArchiveToggle(rel: AnyObj) {
    setBusy(true);
    setError('');
    try {
      const action = rel.archived_at ? 'restore' : 'archive';
      const updated = await api(`/api/growth/network/${rel.id}/${action}`, { method: 'POST' }).then((r) => r.json());
      setSelected(updated);
      setNotice(rel.archived_at ? 'Relationship restored.' : 'Relationship archived.');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Archive action failed.');
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(rel: AnyObj) {
    if (!window.confirm(`Permanently delete '${rel.entity_name}'? Consider archiving instead if you want to preserve history.`)) return;
    setBusy(true);
    setError('');
    try {
      await api(`/api/growth/network/${rel.id}`, { method: 'DELETE' });
      if (selected?.id === rel.id) setSelected(null);
      setNotice(`Deleted '${rel.entity_name}'.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed.');
    } finally {
      setBusy(false);
    }
  }

  const chosenAnalysis = linkOptions.analyses.find((a) => String(a.id) === linkAnalysisId);

  return (
    <section>
      <div className="sw-page-head">
        <div>
          <div className="eyebrow muted">INTELLIGENCE &amp; GROWTH</div>
          <h1>Network</h1>
          <p>Business relationship intelligence, explicit verification tracking, follow-ups, and links to analyses &amp; Market Watch signals.</p>
        </div>
        <button
          type="button"
          className="primary"
          onClick={() => {
            setForm(emptyCreateForm(Number(businessId) || businesses[0]?.id || 0));
            setShowAdd((v) => !v);
          }}
          disabled={!businesses.length}
        >
          <Plus size={14} /> Add relationship
        </button>
      </div>

      {error && <div className="alert" role="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      {notice && <div className="sw-notice-ok"><span><CheckCircle2 size={14} style={{ verticalAlign: 'middle' }} /> {notice}</span><button type="button" className="link-button" onClick={() => setNotice('')}>Dismiss</button></div>}

      {/* Overview KPIs */}
      <div className="sw-kpi-grid">
        <div className="sw-kpi-card"><small>Total relationships</small><strong>{summary.total}</strong><span>{summary.archived > 0 ? `${summary.archived} archived` : 'Active relationships'}</span></div>
        <div className="sw-kpi-card"><small>Verified</small><strong style={{ color: '#1f7452' }}>{summary.verified}</strong><span>Explicitly verified records</span></div>
        <div className="sw-kpi-card"><small>Pending verification</small><strong style={{ color: '#9a5b00' }}>{summary.pending_verification}</strong><span>Awaiting evidence review</span></div>
        <div className="sw-kpi-card"><small>Unverified</small><strong>{summary.unverified}</strong><span>{summary.rejected > 0 ? `${summary.rejected} rejected` : 'Default state on creation'}</span></div>
      </div>

      {(summary.by_type?.length > 0 || summary.by_business?.length > 0) && (
        <div className="sw-grid-2" style={{ marginBottom: 14 }}>
          <div className="panel" style={{ padding: '10px 14px' }}>
            <small style={{ fontWeight: 600, color: '#616a74', display: 'block', marginBottom: 6 }}>RELATIONSHIPS BY TYPE</small>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {(summary.by_type || []).map((t: AnyObj) => (
                <span key={t.type} className="status completed" style={{ fontSize: 11 }}>{t.type.replaceAll('_', ' ')}: {t.count}</span>
              ))}
            </div>
          </div>
          <div className="panel" style={{ padding: '10px 14px' }}>
            <small style={{ fontWeight: 600, color: '#616a74', display: 'block', marginBottom: 6 }}>GROUPED BY BUSINESS</small>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {(summary.by_business || []).slice(0, 8).map((b: AnyObj) => (
                <span key={b.business} className="status queued" style={{ fontSize: 11 }}>{b.business}: {b.count}</span>
              ))}
            </div>
          </div>
        </div>
      )}

      {showAdd && (
        <form className="panel sw-form-grid" style={{ marginBottom: 14 }} onSubmit={handleCreate}>
          <label>Business *<select className="sw-select" value={form.business_id || businesses[0]?.id || ''} onChange={(e) => setForm({ ...form, business_id: Number(e.target.value) })}>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
          <label>Entity name *<input className="sw-input" value={form.entity_name} onChange={(e) => setForm({ ...form, entity_name: e.target.value })} required /></label>
          <label>Relationship type<select className="sw-select" value={form.relationship_type} onChange={(e) => setForm({ ...form, relationship_type: e.target.value })}>{REL_TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
          <label>Location<input className="sw-input" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} /></label>
          <label>Contact person<input className="sw-input" value={form.contact_person} onChange={(e) => setForm({ ...form, contact_person: e.target.value })} placeholder="Optional" /></label>
          <label>Contact email<input className="sw-input" type="email" value={form.contact_email} onChange={(e) => setForm({ ...form, contact_email: e.target.value })} placeholder="Optional" /></label>
          <label>Contact phone<input className="sw-input" value={form.contact_phone} onChange={(e) => setForm({ ...form, contact_phone: e.target.value })} placeholder="Optional" /></label>
          <label>Website<input className="sw-input" type="url" value={form.website} onChange={(e) => setForm({ ...form, website: e.target.value })} placeholder="https://..." /></label>
          <label>Internal owner<input className="sw-input" value={form.relationship_owner} onChange={(e) => setForm({ ...form, relationship_owner: e.target.value })} placeholder="Optional" /></label>
          <label>Follow-up date<input className="sw-input" type="date" value={form.follow_up_date} onChange={(e) => setForm({ ...form, follow_up_date: e.target.value })} /></label>
          <label>Source URL<input className="sw-input" type="url" value={form.source_url} onChange={(e) => setForm({ ...form, source_url: e.target.value })} placeholder="Optional" /></label>
          <label>Tags (comma-separated)<input className="sw-input" value={form.tags} onChange={(e) => setForm({ ...form, tags: e.target.value })} /></label>
          <label className="wide">Description<textarea className="sw-textarea" rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Who is this entity and what do they offer?" /></label>
          <label className="wide">Business relevance<textarea className="sw-textarea" rows={2} value={form.business_relevance} onChange={(e) => setForm({ ...form, business_relevance: e.target.value })} placeholder="How does this relationship support strategy, cost, or pilot execution?" /></label>
          <label className="wide">Notes<textarea className="sw-textarea" rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></label>
          <div className="wide" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <small className="subtle-note">New records are always saved as <b>Unverified</b>. Verification is an explicit review step.</small>
            <div style={{ display: 'flex', gap: 8 }}>
              <button type="button" className="outline" onClick={() => setShowAdd(false)}>Cancel</button>
              <button type="submit" className="primary" disabled={busy}>Save relationship</button>
            </div>
          </div>
        </form>
      )}

      {/* Search, Filter & Sort Bar */}
      <div className="sw-filter-bar">
        <select aria-label="Filter by business" value={businessId} onChange={(e) => setBusinessId(e.target.value)}><option value="">All businesses</option>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select>
        <select aria-label="Filter by relationship type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}><option value="">All types</option>{REL_TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <select aria-label="Filter by verification status" value={verifyFilter} onChange={(e) => setVerifyFilter(e.target.value)}><option value="">All statuses</option>{VERIFY_STATES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
        <input aria-label="Filter by location" className="sw-input" style={{ width: 130 }} placeholder="Location…" value={locationFilter} onChange={(e) => setLocationFilter(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load()} />
        <div className="searchbox" style={{ background: '#fff' }}>
          <Search size={14} />
          <input aria-label="Search relationships" type="search" placeholder="Search entity, contact, tags…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && load()} />
        </div>
        <select aria-label="Sort relationships" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
          <option value="name_asc">Name (A–Z)</option>
          <option value="follow_up">Follow-up date</option>
        </select>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12 }}>
          <input type="checkbox" checked={includeArchived} onChange={(e) => setIncludeArchived(e.target.checked)} /> Archived
        </label>
        <button type="button" className="outline" onClick={load}>Apply</button>
      </div>

      {/* Interactive Hub Map */}
      {rows.length > 0 && (
        <div className="sw-network-map" style={{ marginBottom: 14 }}>
          <div className="sw-node center">
            <b>{businessId ? businesses.find((b) => String(b.id) === businessId)?.name : 'Portfolio Hub'}</b>
            <small>{rows.length} shown</small>
          </div>
          {rows.slice(0, 12).map((r) => (
            <button
              type="button"
              className="sw-node"
              key={r.id}
              onClick={() => openDetail(r)}
              style={{
                textAlign: 'left',
                borderColor: selected?.id === r.id ? '#1d4ed8' : undefined,
                background: selected?.id === r.id ? '#f4f8ff' : '#fff',
              }}
            >
              <b>{r.entity_name}</b>
              <small style={{ color: '#707882' }}>{r.relationship_type.replaceAll('_', ' ')} · {r.verification_status.replaceAll('_', ' ')}</small>
            </button>
          ))}
        </div>
      )}

      {/* Main Table + Interactive Relationship Detail Panel */}
      <div className={`sw-net-layout ${selected ? 'has-detail' : ''}`}>
        <div className="panel table-panel" style={{ minWidth: 0 }}>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Entity</th>
                  <th>Business</th>
                  <th>Type</th>
                  <th>Location</th>
                  <th>Follow-up</th>
                  <th>Verification</th>
                  <th>Linked</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => openDetail(r)}
                    style={{ cursor: 'pointer', background: selected?.id === r.id ? '#f4f8ff' : undefined, opacity: r.archived_at ? 0.65 : 1 }}
                  >
                    <td>
                      <b>{r.entity_name}</b>
                      {r.contact_person && <small style={{ display: 'block', color: '#707882' }}>{r.contact_person}</small>}
                    </td>
                    <td>{r.business_name}</td>
                    <td><DataBadge label={r.relationship_type} /></td>
                    <td>{r.location || '—'}</td>
                    <td>{r.follow_up_date || '—'}</td>
                    <td><DataBadge label={r.verification_status} variant={verifyBadgeClass(r.verification_status)} /></td>
                    <td>{r.linked_analysis_id ? `Analysis #${r.linked_analysis_id}` : r.linked_market_signal_id ? `Signal #${r.linked_market_signal_id}` : '—'}</td>
                    <td onClick={(e) => e.stopPropagation()}>
                      <button type="button" className="icon-button" aria-label={`Delete ${r.entity_name}`} onClick={() => handleDelete(r)}><Trash2 size={14} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!rows.length && <EmptyPanel icon={GitBranch} title="No relationships match these filters" text="Add suppliers, partners, distributors, customers, or advisors linked to your businesses." />}
          </div>
        </div>

        {/* Relationship Intelligence Detail Drawer */}
        {selected && (
          <aside className="panel sw-net-detail" style={{ display: 'grid', gap: 14 }} aria-label="Relationship detail">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10 }}>
              <div style={{ minWidth: 0 }}>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 4 }}>
                  <DataBadge label={selected.relationship_type} />
                  <DataBadge label={selected.verification_status} variant={verifyBadgeClass(selected.verification_status)} />
                  {selected.archived_at && <DataBadge label="archived" variant="demo" />}
                </div>
                <h2 style={{ margin: 0, fontSize: 18 }}>{selected.entity_name}</h2>
                <small style={{ color: '#616a74' }}>{selected.business_name} · Origin: {selected.origin}</small>
              </div>
              <button type="button" className="icon-button" aria-label="Close detail" onClick={() => setSelected(null)}><X size={15} /></button>
            </div>

            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              <button type="button" className="outline" onClick={() => setEditMode((v) => !v)}><Pencil size={13} /> {editMode ? 'Cancel edit' : 'Edit details'}</button>
              <button type="button" className="outline" disabled={busy} onClick={() => handleArchiveToggle(selected)}>
                {selected.archived_at ? <><RotateCcw size={13} /> Restore</> : <><Archive size={13} /> Archive</>}
              </button>
              <button type="button" className="outline" disabled={busy} style={{ color: '#a32c2c' }} onClick={() => handleDelete(selected)}><Trash2 size={13} /> Delete</button>
            </div>

            {editMode ? (
              <form className="sw-form-grid" onSubmit={handleSaveEdit} style={{ borderTop: '1px solid #e4e8ea', paddingTop: 12 }}>
                <label>Entity name *<input className="sw-input" value={editForm.entity_name} onChange={(e) => setEditForm({ ...editForm, entity_name: e.target.value })} required /></label>
                <label>Type<select className="sw-select" value={editForm.relationship_type} onChange={(e) => setEditForm({ ...editForm, relationship_type: e.target.value })}>{REL_TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
                <label>Location<input className="sw-input" value={editForm.location} onChange={(e) => setEditForm({ ...editForm, location: e.target.value })} /></label>
                <label>Owner<input className="sw-input" value={editForm.relationship_owner} onChange={(e) => setEditForm({ ...editForm, relationship_owner: e.target.value })} /></label>
                <label>Contact person<input className="sw-input" value={editForm.contact_person} onChange={(e) => setEditForm({ ...editForm, contact_person: e.target.value })} /></label>
                <label>Email<input className="sw-input" type="email" value={editForm.contact_email} onChange={(e) => setEditForm({ ...editForm, contact_email: e.target.value })} /></label>
                <label>Phone<input className="sw-input" value={editForm.contact_phone} onChange={(e) => setEditForm({ ...editForm, contact_phone: e.target.value })} /></label>
                <label>Follow-up date<input className="sw-input" type="date" value={editForm.follow_up_date} onChange={(e) => setEditForm({ ...editForm, follow_up_date: e.target.value })} /></label>
                <label>Website<input className="sw-input" type="url" value={editForm.website} onChange={(e) => setEditForm({ ...editForm, website: e.target.value })} /></label>
                <label>Source URL<input className="sw-input" type="url" value={editForm.source_url} onChange={(e) => setEditForm({ ...editForm, source_url: e.target.value })} /></label>
                <label className="wide">Tags<input className="sw-input" value={editForm.tags} onChange={(e) => setEditForm({ ...editForm, tags: e.target.value })} /></label>
                <label className="wide">Description<textarea className="sw-textarea" rows={2} value={editForm.description} onChange={(e) => setEditForm({ ...editForm, description: e.target.value })} /></label>
                <label className="wide">Business relevance<textarea className="sw-textarea" rows={2} value={editForm.business_relevance} onChange={(e) => setEditForm({ ...editForm, business_relevance: e.target.value })} /></label>
                <label className="wide">Notes<textarea className="sw-textarea" rows={2} value={editForm.notes} onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })} /></label>
                <div className="wide" style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                  <button type="submit" className="primary" disabled={busy}>Save changes</button>
                </div>
              </form>
            ) : (
              <div style={{ display: 'grid', gap: 8, fontSize: 12.5, borderTop: '1px solid #e4e8ea', paddingTop: 12 }}>
                {selected.description && <p style={{ margin: 0 }}>{selected.description}</p>}
                {selected.business_relevance && <div><b>Business relevance:</b> <span style={{ color: '#424952' }}>{selected.business_relevance}</span></div>}
                <div style={{ display: 'grid', gap: 4, color: '#424952' }}>
                  <span><MapPin size={12} style={{ verticalAlign: 'middle' }} /> {selected.location || 'Location not specified'}</span>
                  <span><User size={12} style={{ verticalAlign: 'middle' }} /> Contact: {selected.contact_person || 'Not supplied'}{selected.relationship_owner ? ` · Owner: ${selected.relationship_owner}` : ''}</span>
                  {selected.contact_email && <span><Mail size={12} style={{ verticalAlign: 'middle' }} /> {selected.contact_email}</span>}
                  {selected.contact_phone && <span><Phone size={12} style={{ verticalAlign: 'middle' }} /> {selected.contact_phone}</span>}
                  <span><Calendar size={12} style={{ verticalAlign: 'middle' }} /> Follow-up: {selected.follow_up_date || 'Not scheduled'}</span>
                  {selected.website && <a href={selected.website} target="_blank" rel="noreferrer"><ExternalLink size={12} /> Website</a>}
                  {selected.source_url && <a href={selected.source_url} target="_blank" rel="noreferrer"><ExternalLink size={12} /> {selected.source_title || 'Source URL'}</a>}
                </div>
                {selected.tags?.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                    {selected.tags.map((t: string) => <span key={t} className="status queued" style={{ fontSize: 10 }}>{t}</span>)}
                  </div>
                )}
                {selected.notes && <div><b>Notes:</b> {selected.notes}</div>}
                <small style={{ color: '#707882' }}>
                  Created {selected.created_at ? fmtDate(selected.created_at) : '—'} · Updated {selected.updated_at ? fmtDate(selected.updated_at) : '—'}
                </small>
              </div>
            )}

            {/* Explicit Verification Panel */}
            <form onSubmit={handleVerify} style={{ borderTop: '1px solid #e4e8ea', paddingTop: 12, display: 'grid', gap: 8 }}>
              <b style={{ fontSize: 12.5, display: 'flex', alignItems: 'center', gap: 6 }}><ShieldCheck size={14} /> Verification status (explicit action)</b>
              <select aria-label="Verification status" className="sw-select" value={verifyStatus} onChange={(e) => setVerifyStatus(e.target.value)}>
                {VERIFY_STATES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
              <input className="sw-input" placeholder="Verification source (e.g. phone quote, GST lookup, URL)" value={verifySource} onChange={(e) => setVerifySource(e.target.value)} />
              <textarea className="sw-textarea" rows={2} placeholder="Verification notes & evidence reviewed…" value={verifyNotes} onChange={(e) => setVerifyNotes(e.target.value)} />
              {selected.verified_at && <small style={{ color: '#1f7452' }}>Verified on {fmtDate(selected.verified_at)}</small>}
              <button type="submit" className="outline" disabled={busy}>Update verification</button>
            </form>

            {/* Strategic Associations Panel */}
            <form onSubmit={handleSaveLinks} style={{ borderTop: '1px solid #e4e8ea', paddingTop: 12, display: 'grid', gap: 8 }}>
              <b style={{ fontSize: 12.5, display: 'flex', alignItems: 'center', gap: 6 }}><Link2 size={14} /> Strategic associations</b>
              {selected.linked_analysis_summary && (
                <small style={{ color: '#1f7452' }}>
                  Linked: Analysis #{selected.linked_analysis_summary.id} ({selected.linked_analysis_summary.decision})
                </small>
              )}
              {selected.linked_market_signal_summary && (
                <small style={{ color: '#1d4ed8' }}>
                  Linked signal: {selected.linked_market_signal_summary.title}
                </small>
              )}
              <select aria-label="Link to analysis" className="sw-select" value={linkAnalysisId} onChange={(e) => setLinkAnalysisId(e.target.value)}>
                <option value="">— No linked analysis —</option>
                {linkOptions.analyses.map((a) => (
                  <option key={a.id} value={a.id}>Analysis #{a.id} · {a.decision} ({a.mode})</option>
                ))}
              </select>
              {chosenAnalysis && (chosenAnalysis.priorities?.length > 0 || chosenAnalysis.requirements?.length > 0) && (
                <select aria-label="Pick recommendation or requirement" className="sw-select" value="" onChange={(e) => e.target.value && setLinkRec(e.target.value)}>
                  <option value="">Pick priority / requirement from Analysis #{chosenAnalysis.id}…</option>
                  {chosenAnalysis.priorities.map((p: string, i: number) => <option key={`p${i}`} value={p}>Priority: {p}</option>)}
                  {chosenAnalysis.requirements.map((req: string, i: number) => <option key={`r${i}`} value={req}>Requirement: {req}</option>)}
                </select>
              )}
              <input className="sw-input" placeholder="Linked recommendation / requirement text" value={linkRec} onChange={(e) => setLinkRec(e.target.value)} />
              <select aria-label="Link to Market Watch signal" className="sw-select" value={linkSignalId} onChange={(e) => setLinkSignalId(e.target.value)}>
                <option value="">— No linked Market Watch signal —</option>
                {linkOptions.signals.map((s) => (
                  <option key={s.id} value={s.id}>{s.title.slice(0, 75)}</option>
                ))}
              </select>
              <button type="submit" className="outline" disabled={busy}>Save associations</button>
            </form>
          </aside>
        )}
      </div>
    </section>
  );
}
