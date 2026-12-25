import { FormEvent, useEffect, useState } from 'react';
import {
  Activity,
  CheckSquare,
  ExternalLink,
  FileSpreadsheet,
  GitBranch,
  Lightbulb,
  Plus,
  RefreshCw,
  Trash2,
  Wallet,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import DataStudioModal from './DataStudioModal';
export { default as NetworkPage } from './NetworkPage';
import { ApiFn, DataBadge, EmptyPanel, fmtCurrency } from './uiUtils';

type AnyObj = Record<string, any>;

export function InsightsPage({ api, businesses }: { api: ApiFn; businesses: AnyObj[] }) {
  const [businessId, setBusinessId] = useState<string>(businesses[0]?.id ? String(businesses[0].id) : '');
  const [statusFilter, setStatusFilter] = useState('');
  const [classFilter, setClassFilter] = useState('');
  const [rows, setRows] = useState<AnyObj[]>([]);
  const [showAdd, setShowAdd] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newSummary, setNewSummary] = useState('');
  const [newAction, setNewAction] = useState('');
  const [newClass, setNewClass] = useState('user_supplied');
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  async function load() {
    try {
      const p = new URLSearchParams();
      if (businessId) p.set('business_id', businessId);
      if (statusFilter) p.set('status', statusFilter);
      if (classFilter) p.set('data_class', classFilter);
      setRows(await api(`/api/growth/insights?${p.toString()}`).then((r) => r.json()));
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load insights.'); }
  }
  useEffect(() => { load(); }, [businessId, statusFilter, classFilter]);

  async function sync() {
    if (!businessId) return;
    setError('');
    try {
      const res = await api(`/api/growth/insights/sync/${businessId}`, { method: 'POST' }).then((r) => r.json());
      setNotice(`Synced ${res.added_insights} deduplicated insight(s) from analyses, missing financial checks, and Market Watch opportunities.`);
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : 'Sync failed.'); }
  }

  return (
    <section>
      <div className="sw-page-head">
        <div><div className="eyebrow muted">INTELLIGENCE & GROWTH</div><h1>Insights</h1><p>Consolidated, deduplicated findings separating observed facts, calculated checks, AI synthesis, and demo outputs.</p></div>
        <div className="sw-head-actions">
          <button type="button" className="outline" disabled={!businessId} onClick={() => setShowAdd((v) => !v)}><Plus size={14} /> Add insight</button>
          <button type="button" className="primary" disabled={!businessId} onClick={sync}><RefreshCw size={14} /> Sync from analyses & Market Watch</button>
        </div>
      </div>
      <div className="sw-filter-bar">
        <select aria-label="Filter insights by business" value={businessId} onChange={(e) => setBusinessId(e.target.value)}><option value="">All businesses</option>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select>
        <select aria-label="Filter insights by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}><option value="">All statuses</option><option value="new">New</option><option value="reviewed">Reviewed</option><option value="actioned">Actioned</option><option value="dismissed">Dismissed</option></select>
        <select aria-label="Filter insights by data class" value={classFilter} onChange={(e) => setClassFilter(e.target.value)}><option value="">All data classes</option><option value="observed">Observed</option><option value="calculated">Calculated</option><option value="ai_interpretation">AI interpretation</option><option value="user_supplied">User supplied</option><option value="demo">Demo</option></select>
      </div>
      {showAdd && (
        <form className="panel sw-form-grid" style={{ marginBottom: 14 }} onSubmit={async (e) => {
          e.preventDefault(); setError('');
          try {
            const res = await api('/api/growth/insights', { method: 'POST', body: JSON.stringify({ business_id: Number(businessId), title: newTitle.trim(), summary: newSummary.trim(), suggested_action: newAction.trim(), data_class: newClass }) }).then((r) => r.json());
            setNotice(res.duplicate ? 'Duplicate insight already exists.' : 'Added insight.');
            setNewTitle(''); setNewSummary(''); setNewAction(''); setShowAdd(false);
            await load();
          } catch (err) { setError(err instanceof Error ? err.message : 'Could not save insight.'); }
        }}>
          <h3 className="wide">Record manual insight</h3>
          <label>Title *<input className="sw-input" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} required /></label>
          <label>Data class<select className="sw-select" value={newClass} onChange={(e) => setNewClass(e.target.value)}><option value="user_supplied">User supplied</option><option value="observed">Observed</option><option value="calculated">Calculated</option><option value="estimated">Estimated</option></select></label>
          <label className="wide">Summary *<textarea className="sw-textarea" rows={2} value={newSummary} onChange={(e) => setNewSummary(e.target.value)} required /></label>
          <label className="wide">Suggested action<input className="sw-input" value={newAction} onChange={(e) => setNewAction(e.target.value)} /></label>
          <div className="wide" style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}><button type="button" className="outline" onClick={() => setShowAdd(false)}>Cancel</button><button type="submit" className="primary">Save insight</button></div>
        </form>
      )}
      {error && <div className="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      {notice && <div className="sw-notice-ok"><span>{notice}</span><button type="button" className="link-button" onClick={() => setNotice('')}>Dismiss</button></div>}
      {rows.length === 0 ? (
        <EmptyPanel icon={Lightbulb} title="No insights generated yet" text="Select a business and click Sync from analyses & Market Watch to pull deduplicated decision, financial, and market findings." />
      ) : (
        <div style={{ display: 'grid', gap: 10 }}>
          {rows.map((i) => (
            <article className="panel" key={i.id} style={{ display: 'grid', gap: 6 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                <b>{i.title}</b>
                <div style={{ display: 'flex', gap: 6 }}><DataBadge label={i.category} /><DataBadge label={i.data_class} /><DataBadge label={i.status} /></div>
              </div>
              <p style={{ margin: 0, fontSize: 12.5, color: '#394149' }}>{i.summary}</p>
              <div style={{ fontSize: 11.5, color: '#707882' }}><b>Evidence:</b> {i.evidence_summary || 'Manual entry'} · <b>Limitations:</b> {i.limitations || 'Verify before committing capital.'}</div>
              <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                <button type="button" className="outline" onClick={async () => {
                  try { await api(`/api/growth/insights/${i.id}`, { method: 'PATCH', body: JSON.stringify({ status: 'reviewed' }) }); load(); }
                  catch (err) { setError(err instanceof Error ? err.message : 'Update failed.'); }
                }}>Mark reviewed</button>
                <button type="button" className="outline" onClick={async () => {
                  try { await api(`/api/growth/insights/${i.id}`, { method: 'PATCH', body: JSON.stringify({ status: 'dismissed' }) }); load(); }
                  catch (err) { setError(err instanceof Error ? err.message : 'Update failed.'); }
                }}>Dismiss</button>
                <button type="button" className="primary" onClick={async () => {
                  try { await api(`/api/growth/insights/${i.id}/create-task`, { method: 'POST' }); setNotice('Insight converted to Action Center task.'); load(); }
                  catch (err) { setError(err instanceof Error ? err.message : 'Task creation failed.'); }
                }}>
                  <CheckSquare size={13} /> {i.linked_task_id ? 'Task created' : 'Create task'}
                </button>
                <button type="button" className="icon-button" aria-label={`Delete insight ${i.title}`} onClick={async () => {
                  try { await api(`/api/growth/insights/${i.id}`, { method: 'DELETE' }); load(); }
                  catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); }
                }}><Trash2 size={13} /></button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

export function PerformancePage({ api, businesses }: { api: ApiFn; businesses: AnyObj[] }) {
  const [businessId, setBusinessId] = useState<string>(businesses[0]?.id ? String(businesses[0].id) : '');
  const [kpis, setKpis] = useState<AnyObj[]>([]);
  const [kpiName, setKpiName] = useState('');
  const [kpiUnit, setKpiUnit] = useState('orders');
  const [kpiTarget, setKpiTarget] = useState('');
  const [entryKpiId, setEntryKpiId] = useState<number>(0);
  const [entryDate, setEntryDate] = useState(new Date().toISOString().slice(0, 10));
  const [entryVal, setEntryVal] = useState('');
  const [showStudio, setShowStudio] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    try {
      const p = businessId ? `?business_id=${businessId}` : '';
      const res = await api(`/api/growth/performance${p}`).then((r) => r.json());
      setKpis(res.kpis || []);
      if (res.kpis?.[0] && !entryKpiId) setEntryKpiId(res.kpis[0].id);
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load KPIs.'); }
  }
  useEffect(() => { load(); }, [businessId]);

  return (
    <section>
      <div className="sw-page-head">
        <div><div className="eyebrow muted">INTELLIGENCE & GROWTH</div><h1>Performance</h1><p>Business-specific KPIs comparing actual vs target vs period-over-period trends.</p></div>
        <div className="sw-head-actions">
          <select className="sw-select" value={businessId} onChange={(e) => setBusinessId(e.target.value)}>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select>
          <button type="button" className="outline" disabled={!businesses.length} onClick={() => setShowStudio(true)}><FileSpreadsheet size={14} /> Import CSV / XLSX</button>
        </div>
      </div>
      {error && <div className="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      <div className="sw-grid-2">
        <form className="panel sw-form-grid" onSubmit={async (e) => {
          e.preventDefault();
          if (!businessId || !kpiName.trim()) return;
          setError('');
          try {
            await api('/api/growth/performance/kpis', { method: 'POST', body: JSON.stringify({ business_id: Number(businessId), name: kpiName.trim(), unit: kpiUnit, target_value: kpiTarget ? Number(kpiTarget) : null }) });
            setKpiName(''); setKpiTarget(''); load();
          } catch (err) { setError(err instanceof Error ? err.message : 'Could not add KPI.'); }
        }}>
          <h3 className="wide">Define KPI</h3>
          <label>Name<input className="sw-input" value={kpiName} onChange={(e) => setKpiName(e.target.value)} placeholder="e.g., Monthly Orders" required /></label>
          <label>Unit<input className="sw-input" value={kpiUnit} onChange={(e) => setKpiUnit(e.target.value)} /></label>
          <label>Target (optional)<input className="sw-input" type="number" step="0.01" value={kpiTarget} onChange={(e) => setKpiTarget(e.target.value)} /></label>
          <div style={{ display: 'flex', alignItems: 'flex-end' }}><button type="submit" className="primary" disabled={!businessId}>Add KPI</button></div>
        </form>
        <form className="panel sw-form-grid" onSubmit={async (e) => {
          e.preventDefault();
          if (!entryKpiId || !entryVal) return;
          setError('');
          try {
            await api('/api/growth/performance/entries', { method: 'POST', body: JSON.stringify({ kpi_id: entryKpiId, period_date: entryDate, value: Number(entryVal), data_class: 'actual' }) });
            setEntryVal(''); load();
          } catch (err) { setError(err instanceof Error ? err.message : 'Could not log entry.'); }
        }}>
          <h3 className="wide">Record KPI entry</h3>
          <label>KPI<select className="sw-select" value={entryKpiId} onChange={(e) => setEntryKpiId(Number(e.target.value))}>{kpis.map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}</select></label>
          <label>Period date<input className="sw-input" type="date" value={entryDate} onChange={(e) => setEntryDate(e.target.value)} required /></label>
          <label>Actual value<input className="sw-input" type="number" step="0.01" value={entryVal} onChange={(e) => setEntryVal(e.target.value)} required /></label>
          <div style={{ display: 'flex', alignItems: 'flex-end' }}><button type="submit" className="primary" disabled={!kpis.length}>Log entry</button></div>
        </form>
      </div>
      {kpis.length === 0 ? <EmptyPanel icon={Activity} title="No KPIs tracked yet" text="Define a KPI above or import historical KPI data via Data Studio." /> : (
        <div className="sw-grid-2">
          {kpis.map((k) => (
            <div className="panel" key={k.id}>
              <div className="panel-head">
                <div><h3>{k.name}</h3><p>{k.unit} · {k.period_type} · Target: {k.target_value ?? 'Not set'}</p></div>
                {k.latest_data_class && <DataBadge label={k.latest_data_class} />}
              </div>
              <div style={{ fontSize: 22, fontWeight: 700, margin: '8px 0' }}>{k.latest_value ?? '—'} {k.pct_of_target != null && <span style={{ fontSize: 12, fontWeight: 500, color: '#586069' }}>({k.pct_of_target}% of target)</span>}</div>
              {k.entries.length > 0 && (
                <div style={{ height: 150 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={k.entries}><CartesianGrid strokeDasharray="3 3" stroke="#e4e8ea" /><XAxis dataKey="period_date" tick={{ fontSize: 10 }} /><YAxis tick={{ fontSize: 10 }} /><Tooltip /><Bar dataKey="value" fill="#5B9BD5" radius={[3, 3, 0, 0]} /></BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      {showStudio && (
        <DataStudioModal api={api} businesses={businesses} defaultBusinessId={Number(businessId) || null} defaultCategory="performance" onClose={() => setShowStudio(false)} onImported={load} />
      )}
    </section>
  );
}

export function RevenuePage({ api, businesses }: { api: ApiFn; businesses: AnyObj[] }) {
  const [businessId, setBusinessId] = useState<string>(businesses[0]?.id ? String(businesses[0].id) : '');
  const [data, setData] = useState<AnyObj | null>(null);
  const [pDate, setPDate] = useState(new Date().toISOString().slice(0, 10));
  const [gross, setGross] = useState('');
  const [varC, setVarC] = useState('');
  const [fixC, setFixC] = useState('');
  const [dClass, setDClass] = useState<'actual' | 'estimated' | 'forecast'>('actual');
  const [streamName, setStreamName] = useState('');
  const [streamPrice, setStreamPrice] = useState('');
  const [streamVar, setStreamVar] = useState('');
  const [showStudio, setShowStudio] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    try {
      const p = businessId ? `?business_id=${businessId}` : '';
      setData(await api(`/api/growth/revenue${p}`).then((r) => r.json()));
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not load revenue.'); }
  }
  useEffect(() => { load(); }, [businessId]);

  const sum = data?.summary || {};
  const actuals = data?.actuals || [];
  const streams = data?.streams || [];
  const det = data?.deterministic_model;

  return (
    <section>
      <div className="sw-page-head">
        <div><div className="eyebrow muted">INTELLIGENCE & GROWTH</div><h1>Revenue & Unit Economics</h1><p>Actual user-entered revenue kept strictly distinct from deterministic estimates and forecasts.</p></div>
        <div className="sw-head-actions">
          <select className="sw-select" value={businessId} onChange={(e) => setBusinessId(e.target.value)}>{businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select>
          <button type="button" className="outline" disabled={!businesses.length} onClick={() => setShowStudio(true)}><FileSpreadsheet size={14} /> Import CSV / XLSX</button>
        </div>
      </div>
      {error && <div className="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      <div className="sw-kpi-grid">
        <div className="sw-kpi-card"><small><Wallet size={13} /> Actual gross revenue</small><strong>{fmtCurrency(sum.actual_gross_revenue || 0)}</strong><span>Data class: actual</span></div>
        <div className="sw-kpi-card"><small>Imported gross revenue</small><strong>{fmtCurrency(sum.imported_gross_revenue || 0)}</strong><span>Data class: imported</span></div>
        <div className="sw-kpi-card"><small>Reported variable costs</small><strong>{sum.reported_variable_costs != null ? fmtCurrency(sum.reported_variable_costs) : '—'}</strong><span>Actual + imported</span></div>
        <div className="sw-kpi-card"><small>Reported fixed costs</small><strong>{sum.reported_fixed_costs != null ? fmtCurrency(sum.reported_fixed_costs) : '—'}</strong><span>Actual + imported</span></div>
      </div>
      <div className="sw-grid-2">
        <form className="panel sw-form-grid" onSubmit={async (e) => {
          e.preventDefault();
          if (!businessId || !gross) return;
          setError('');
          try {
            await api('/api/growth/revenue/actuals', { method: 'POST', body: JSON.stringify({ business_id: Number(businessId), period_date: pDate, gross_revenue: Number(gross), variable_costs: varC ? Number(varC) : null, fixed_costs: fixC ? Number(fixC) : null, data_class: dClass }) });
            setGross(''); setVarC(''); setFixC(''); load();
          } catch (err) { setError(err instanceof Error ? err.message : 'Could not save revenue entry.'); }
        }}>
          <h3 className="wide">Record revenue entry</h3>
          <label>Period date<input className="sw-input" type="date" value={pDate} onChange={(e) => setPDate(e.target.value)} required /></label>
          <label>Gross revenue (INR)<input className="sw-input" type="number" min="0" step="0.01" value={gross} onChange={(e) => setGross(e.target.value)} required /></label>
          <label>Variable costs (optional)<input className="sw-input" type="number" min="0" step="0.01" value={varC} onChange={(e) => setVarC(e.target.value)} /></label>
          <label>Fixed costs (optional)<input className="sw-input" type="number" min="0" step="0.01" value={fixC} onChange={(e) => setFixC(e.target.value)} /></label>
          <label>Data class<select className="sw-select" value={dClass} onChange={(e) => setDClass(e.target.value as any)}><option value="actual">Actual</option><option value="estimated">Estimated</option><option value="forecast">Forecast</option></select></label>
          <div style={{ display: 'flex', alignItems: 'flex-end' }}><button type="submit" className="primary" disabled={!businessId}>Save entry</button></div>
        </form>
        <form className="panel sw-form-grid" onSubmit={async (e) => {
          e.preventDefault();
          if (!businessId || !streamName.trim()) return;
          setError('');
          try {
            await api('/api/growth/revenue/streams', { method: 'POST', body: JSON.stringify({ business_id: Number(businessId), name: streamName.trim(), unit_price: streamPrice ? Number(streamPrice) : null, variable_cost_per_unit: streamVar ? Number(streamVar) : null }) });
            setStreamName(''); setStreamPrice(''); setStreamVar(''); load();
          } catch (err) { setError(err instanceof Error ? err.message : 'Could not save revenue stream.'); }
        }}>
          <h3 className="wide">Revenue streams ({streams.length})</h3>
          <label>Stream name<input className="sw-input" value={streamName} onChange={(e) => setStreamName(e.target.value)} placeholder="e.g., Direct Pickup Combos" required /></label>
          <label>Unit price (INR)<input className="sw-input" type="number" min="0" step="0.01" value={streamPrice} onChange={(e) => setStreamPrice(e.target.value)} /></label>
          <label>Variable cost / unit<input className="sw-input" type="number" min="0" step="0.01" value={streamVar} onChange={(e) => setStreamVar(e.target.value)} /></label>
          <div style={{ display: 'flex', alignItems: 'flex-end' }}><button type="submit" className="outline" disabled={!businessId}>Add stream</button></div>
          {streams.length > 0 && (
            <div className="wide" style={{ fontSize: 12, color: '#4e5660', borderTop: '1px solid #edf0f1', paddingTop: 8 }}>
              {streams.map((s: AnyObj) => (
                <div key={s.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '2px 0' }}>
                  <span><b>{s.name}</b></span>
                  <span>{s.unit_contribution != null ? `Contribution: ${fmtCurrency(s.unit_contribution, s.currency)}/unit` : 'Incomplete unit economics'}</span>
                </div>
              ))}
            </div>
          )}
        </form>
      </div>
      {det && (
        <div className="panel" style={{ marginBottom: 14, display: 'grid', gap: 10 }}>
          <div className="panel-head">
            <div><h3>Deterministic Assumption Model, Cash Runway & Sensitivity (Separate from Actuals)</h3><p>Calculated strictly from business profile assumptions via existing financial engine</p></div>
            <DataBadge label="calculated" />
          </div>
          {(det.missing_inputs || []).length > 0 ? (
            <div className="profile-pairs">
              <span>Status</span><b>Incomplete assumptions (never converted to zero)</b>
              <span>Missing inputs</span><b>{det.missing_inputs.join(', ')}</b>
            </div>
          ) : (
            <>
              <div className="sw-kpi-grid" style={{ marginBottom: 0 }}>
                <div className="sw-kpi-card"><small>Launch cash</small><strong>{fmtCurrency(det.runway?.launch_cash_inr)}</strong><span>{det.runway?.starting_cash_source || 'Derived from budget'}</span></div>
                <div className="sw-kpi-card"><small>Expected monthly net</small><strong>{fmtCurrency(det.expected_case?.monthly_net_profit)}</strong><span>Break-even: {det.expected_case?.break_even_units_per_month ?? '—'} units</span></div>
                <div className="sw-kpi-card"><small>Expected runway</small><strong>{det.runway?.expected?.runway_months != null ? `${det.runway.expected.runway_months} mo` : (det.runway?.expected?.status || '—')}</strong><span>{det.runway?.status}</span></div>
                <div className="sw-kpi-card"><small>Top profit driver</small><strong style={{ fontSize: 15 }}>{det.sensitivity?.top_profit_driver?.label || '—'}</strong><span>{det.sensitivity?.top_profit_driver?.ten_percent_swing_inr != null ? `±10% swing: ${fmtCurrency(det.sensitivity.top_profit_driver.ten_percent_swing_inr)}` : det.sensitivity?.status}</span></div>
              </div>
              {Array.isArray(det.cases) && det.cases.length > 0 && (
                <div className="table-scroll">
                  <table>
                    <thead><tr><th>Case</th><th>Units/mo</th><th>Monthly Revenue</th><th>Net Profit</th><th>Runway</th></tr></thead>
                    <tbody>
                      {det.cases.map((cs: AnyObj) => {
                        const rw = (det.runway?.cases || []).find((x: AnyObj) => x.case === cs.case);
                        return (
                          <tr key={cs.case}>
                            <td><b>{cs.case}</b></td>
                            <td>{cs.units_per_month ?? cs.expected_units_per_month ?? '—'}</td>
                            <td>{fmtCurrency(cs.monthly_revenue)}</td>
                            <td>{fmtCurrency(cs.monthly_net_profit)}</td>
                            <td>{rw?.runway_months != null ? `${rw.runway_months} months` : (rw?.status || 'Self-sustaining / N/A')}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
              {Array.isArray(det.sensitivity?.variables) && det.sensitivity.variables.length > 0 && (
                <div className="table-scroll">
                  <table>
                    <thead><tr><th>Sensitivity Variable</th><th>-20% Net Profit</th><th>-10% Net Profit</th><th>+10% Net Profit</th><th>+20% Net Profit</th></tr></thead>
                    <tbody>
                      {det.sensitivity.variables.slice(0, 6).map((sv: AnyObj) => {
                        const findDelta = (d: number) => (sv.scenarios || []).find((sc: AnyObj) => sc.delta_percent === d)?.monthly_net_profit;
                        return (
                          <tr key={sv.variable || sv.label}>
                            <td><b>{sv.label || sv.variable}</b></td>
                            <td>{fmtCurrency(findDelta(-20))}</td>
                            <td>{fmtCurrency(findDelta(-10))}</td>
                            <td>{fmtCurrency(findDelta(10))}</td>
                            <td>{fmtCurrency(findDelta(20))}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </div>
      )}
      <div className="panel table-panel">
        <div className="table-scroll">
          <table>
            <thead><tr><th>Date</th><th>Stream</th><th>Gross Revenue</th><th>Contribution Margin</th><th>Operating Result</th><th>Data Class</th><th /></tr></thead>
            <tbody>
              {actuals.map((r: AnyObj) => (
                <tr key={r.id}>
                  <td>{r.period_date}</td><td>{r.stream_name}</td><td><b>{fmtCurrency(r.gross_revenue, r.currency)}</b></td>
                  <td>{r.contribution_margin != null ? fmtCurrency(r.contribution_margin, r.currency) : '—'}</td>
                  <td>{r.operating_result != null ? fmtCurrency(r.operating_result, r.currency) : '—'}</td>
                  <td><DataBadge label={r.data_class} /></td>
                  <td><button type="button" className="icon-button" aria-label={`Delete revenue ${r.period_date}`} onClick={async () => { try { await api(`/api/growth/revenue/actuals/${r.id}`, { method: 'DELETE' }); load(); } catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); } }}><Trash2 size={13} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!actuals.length && <EmptyPanel icon={Wallet} title="No revenue actuals recorded" text="Enter actual monthly/weekly revenue above or import CSV/XLSX data via Data Studio. Estimates are never disguised as actuals." />}
        </div>
      </div>
      {showStudio && (
        <DataStudioModal api={api} businesses={businesses} defaultBusinessId={Number(businessId) || null} defaultCategory="revenue" onClose={() => setShowStudio(false)} onImported={load} />
      )}
    </section>
  );
}
