import { FormEvent, useEffect, useState } from 'react';
import { Check, LoaderCircle, Plus, RefreshCw, ShieldAlert } from 'lucide-react';

type AnyObj = Record<string, any>;
type Snapshot = {
  id: number;
  analysis_id: number;
  scope: string;
  status: string;
  market_sources: AnyObj[];
  competitor_sources: AnyObj[];
  diff_summary: AnyObj;
  impact_summary: AnyObj;
  error: string;
  created_at: string;
};
type ExecTask = {
  id: number;
  analysis_id: number;
  phase: string;
  title: string;
  milestone_detail: string;
  priority: 'high' | 'medium' | 'low';
  due_date: string | null;
  status: 'not_started' | 'in_progress' | 'blocked' | 'completed';
  notes: string;
  completion_evidence: string;
};
type ExecSummary = {
  total: number;
  completed: number;
  in_progress: number;
  blocked: number;
  not_started: number;
  overdue: number;
  completion_percent: number;
};

export default function ExecutionAndRefreshPanel({
  analysisId,
  isSample,
  tavilyConfigured,
  api,
  onReassessed,
}: {
  analysisId: number;
  isSample: boolean;
  tavilyConfigured: boolean;
  api: (path: string, init?: RequestInit) => Promise<Response>;
  onReassessed: () => void;
}) {
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [tasks, setTasks] = useState<ExecTask[]>([]);
  const [summary, setSummary] = useState<ExecSummary | null>(null);
  const [loading, setLoading] = useState(!isSample);
  const [scope, setScope] = useState<'both' | 'market' | 'competitor'>('both');
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [savingTaskId, setSavingTaskId] = useState<number | null>(null);
  const [dirtyTaskIds, setDirtyTaskIds] = useState<Record<number, boolean>>({});
  const [showAddTask, setShowAddTask] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newPhase, setNewPhase] = useState<'immediate' | 'short_term' | 'medium_term'>('immediate');
  const [newPriority, setNewPriority] = useState<'high' | 'medium' | 'low'>('medium');
  const [newDue, setNewDue] = useState('');
  const [showReassess, setShowReassess] = useState(false);
  const [reassessReason, setReassessReason] = useState('New market or competitor evidence');
  const [reassessNotes, setReassessNotes] = useState('');
  const [reassessing, setReassessing] = useState(false);

  useEffect(() => {
    if (isSample) return;
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([
      api(`/api/analyses/${analysisId}/intelligence-snapshots`).then((r) => r.json()),
      api(`/api/analyses/${analysisId}/execution`).then((r) => r.json()),
    ])
      .then(([snaps, execData]) => {
        if (!active) return;
        setSnapshots(snaps);
        setTasks(execData.tasks || []);
        setSummary(execData.summary || null);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : 'Could not load tracking data');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [analysisId, isSample]);

  if (isSample) {
    return (
      <section className="panel tracking-panel">
        <div className="panel-head">
          <div>
            <div className="eyebrow muted">CONTINUOUS INTELLIGENCE & EXECUTION</div>
            <h3>Intelligence refresh &amp; execution tracking</h3>
            <p>Demo samples are read-only snapshots. Create a saved analysis to refresh live evidence and track roadmap execution.</p>
          </div>
        </div>
      </section>
    );
  }

  async function triggerRefresh() {
    if (refreshing || !tavilyConfigured) return;
    setRefreshing(true);
    setError('');
    setNotice('');
    try {
      const snap: Snapshot = await api(`/api/analyses/${analysisId}/refresh-intelligence`, {
        method: 'POST',
        body: JSON.stringify({ scope }),
      }).then((r) => r.json());
      setSnapshots((prev) => [snap, ...prev]);
      setNotice('Intelligence snapshot saved. Original recommendation remains unchanged.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Intelligence refresh failed');
      try {
        const latest = await api(`/api/analyses/${analysisId}/intelligence-snapshots`).then((r) => r.json());
        setSnapshots(latest);
      } catch {
        /* preserve current UI */
      }
    } finally {
      setRefreshing(false);
    }
  }

  function updateLocalTask(id: number, patch: Partial<ExecTask>) {
    setTasks((prev) => prev.map((t) => (t.id === id ? { ...t, ...patch } : t)));
    setDirtyTaskIds((prev) => ({ ...prev, [id]: true }));
  }

  async function saveTask(task: ExecTask) {
    if (savingTaskId) return;
    setSavingTaskId(task.id);
    setError('');
    try {
      const res = await api(`/api/analyses/${analysisId}/execution/${task.id}`, {
        method: 'PATCH',
        body: JSON.stringify({
          status: task.status,
          priority: task.priority,
          due_date: task.due_date || null,
          notes: task.notes,
          completion_evidence: task.completion_evidence,
        }),
      }).then((r) => r.json());
      setTasks((prev) => prev.map((t) => (t.id === task.id ? res.task : t)));
      setSummary(res.summary);
      setDirtyTaskIds((prev) => ({ ...prev, [task.id]: false }));
      setNotice(`Saved milestone "${res.task.title}".`);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not update milestone');
    } finally {
      setSavingTaskId(null);
    }
  }

  async function addTask(e: FormEvent) {
    e.preventDefault();
    if (!newTitle.trim()) return;
    setError('');
    try {
      const res = await api(`/api/analyses/${analysisId}/execution`, {
        method: 'POST',
        body: JSON.stringify({
          phase: newPhase,
          title: newTitle.trim(),
          priority: newPriority,
          due_date: newDue || null,
        }),
      }).then((r) => r.json());
      setTasks((prev) => [...prev, res.task]);
      setSummary(res.summary);
      setNewTitle('');
      setNewDue('');
      setShowAddTask(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not add milestone');
    }
  }

  async function submitReassessment(e: FormEvent) {
    e.preventDefault();
    if (reassessing || reassessReason.trim().length < 3) return;
    setReassessing(true);
    setError('');
    setNotice('');
    try {
      const latestCompletedSnap = snapshots.find((s) => s.status === 'completed');
      const queued = await api(`/api/analyses/${analysisId}/reassess`, {
        method: 'POST',
        body: JSON.stringify({
          reason: reassessReason.trim(),
          notes: reassessNotes.trim(),
          snapshot_id: latestCompletedSnap?.id || null,
        }),
      }).then((r) => r.json());
      for (let i = 0; i < 60; i++) {
        await new Promise((r) => setTimeout(r, 600));
        const sc = await api(`/api/scenarios/${queued.id}`).then((r) => r.json());
        if (sc.status === 'completed' || sc.status === 'failed') {
          break;
        }
      }
      setShowReassess(false);
      setReassessNotes('');
      setNotice('Versioned reassessment saved in Scenario history. Original analysis remains unchanged.');
      onReassessed();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Reassessment failed');
    } finally {
      setReassessing(false);
    }
  }

  return (
    <section className="panel tracking-panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow muted">CONTINUOUS INTELLIGENCE &amp; EXECUTION</div>
          <h3>Intelligence refresh &amp; strategic execution</h3>
          <p>Trigger explicit research updates, review snapshot diffs and track roadmap milestones.</p>
        </div>
        <div className="tracking-head-actions">
          <select aria-label="Refresh scope" value={scope} onChange={(e) => setScope(e.target.value as 'both' | 'market' | 'competitor')}>
            <option value="both">Market &amp; Competitor</option>
            <option value="market">Market only</option>
            <option value="competitor">Competitor only</option>
          </select>
          <button
            type="button"
            className="outline"
            disabled={refreshing || !tavilyConfigured}
            title={tavilyConfigured ? 'Run live Tavily refresh' : 'Configure TAVILY_API_KEY on backend to enable live refresh'}
            onClick={triggerRefresh}
          >
            {refreshing ? <LoaderCircle size={14} className="spin" /> : <RefreshCw size={14} />} Refresh intelligence
          </button>
          <button type="button" className="outline" onClick={() => setShowReassess((v) => !v)}>
            Reassess decision
          </button>
        </div>
      </div>

      {!tavilyConfigured && (
        <p className="subtle-note">
          <ShieldAlert size={13} /> Live intelligence refresh is unavailable because TAVILY_API_KEY is not configured. No automated background monitoring runs.
        </p>
      )}
      {error && (
        <p className="field-error" role="alert">
          {error}
        </p>
      )}
      {notice && (
        <p className="account-success" role="status">
          <Check size={14} /> {notice}
        </p>
      )}

      {showReassess && (
        <form className="reassess-form" onSubmit={submitReassessment}>
          <label>
            Reassessment trigger
            <select value={reassessReason} onChange={(e) => setReassessReason(e.target.value)}>
              <option value="New market or competitor evidence">New market or competitor evidence</option>
              <option value="Changed pricing or cost assumptions">Changed pricing or cost assumptions</option>
              <option value="Changed customer demand">Changed customer demand</option>
              <option value="Milestone completion or delay">Milestone completion or delay</option>
              <option value="New operational constraints">New operational constraints</option>
            </select>
          </label>
          <label>
            Review notes (optional)
            <input
              value={reassessNotes}
              onChange={(e) => setReassessNotes(e.target.value)}
              placeholder="What changed since the original decision?"
            />
          </label>
          <div className="scenario-actions-buttons">
            <button type="button" className="outline" disabled={reassessing} onClick={() => setShowReassess(false)}>
              Cancel
            </button>
            <button type="submit" className="primary" disabled={reassessing}>
              {reassessing ? <LoaderCircle size={14} className="spin" /> : null} Save versioned reassessment
            </button>
          </div>
        </form>
      )}

      {snapshots.length > 0 && (
        <div className="snapshot-list">
          <h4>Intelligence snapshots ({snapshots.length})</h4>
          {snapshots.map((s) => (
            <article className="snapshot-card" key={s.id}>
              <div className="snapshot-head">
                <b>Snapshot #{s.id} · {s.scope}</b>
                <span className={`status ${s.status}`}><i />{s.status}</span>
                <small>{new Date(s.created_at).toLocaleString()}</small>
              </div>
              {s.error && <p className="field-error">{s.error}</p>}
              {s.status === 'completed' && (
                <>
                  <ul>
                    {(s.impact_summary?.notes || []).map((n: string, idx: number) => (
                      <li key={idx}>{n}</li>
                    ))}
                  </ul>
                  <small className="subtle-note">
                    Market sources: {s.market_sources.length} · Competitor sources: {s.competitor_sources.length}
                  </small>
                </>
              )}
            </article>
          ))}
        </div>
      )}

      <div className="execution-section">
        <div className="execution-head">
          <h4>Strategic execution milestones</h4>
          {summary && (
            <div className="execution-pills">
              <span className="mode-chip">{summary.completion_percent}% complete ({summary.completed}/{summary.total})</span>
              {summary.blocked > 0 && <span className="decision-tag red">{summary.blocked} blocked</span>}
              {summary.overdue > 0 && <span className="decision-tag amber">{summary.overdue} overdue</span>}
            </div>
          )}
          <button type="button" className="outline" onClick={() => setShowAddTask((v) => !v)}>
            <Plus size={14} /> Add milestone
          </button>
        </div>

        {showAddTask && (
          <form className="reassess-form" onSubmit={addTask}>
            <label>
              Milestone action
              <input required minLength={2} value={newTitle} onChange={(e) => setNewTitle(e.target.value)} placeholder="e.g. Confirm pilot supplier SLA" />
            </label>
            <label>
              Phase
              <select value={newPhase} onChange={(e) => setNewPhase(e.target.value as 'immediate' | 'short_term' | 'medium_term')}>
                <option value="immediate">Immediate</option>
                <option value="short_term">Short term</option>
                <option value="medium_term">Medium term</option>
              </select>
            </label>
            <label>
              Priority
              <select value={newPriority} onChange={(e) => setNewPriority(e.target.value as 'high' | 'medium' | 'low')}>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </label>
            <label>
              Due date
              <input type="date" value={newDue} onChange={(e) => setNewDue(e.target.value)} />
            </label>
            <button type="submit" className="primary">Add</button>
          </form>
        )}

        {loading ? (
          <p className="subtle-note">Loading execution milestones…</p>
        ) : (
          <div className="execution-list">
            {tasks.map((t) => (
              <div className="execution-row" key={t.id}>
                <div className="execution-row-main">
                  <div className="execution-row-tags">
                    <span className="mode-chip">{t.phase.replace('_', ' ')}</span>
                    {dirtyTaskIds[t.id] && <span className="decision-tag amber">Unsaved changes</span>}
                  </div>
                  <b>{t.title}</b>
                  {t.milestone_detail && <small>{t.milestone_detail}</small>}
                </div>
                <div className="execution-controls">
                  <select aria-label={`Status for ${t.title}`} value={t.status} onChange={(e) => updateLocalTask(t.id, { status: e.target.value as ExecTask['status'] })}>
                    <option value="not_started">Not started</option>
                    <option value="in_progress">In progress</option>
                    <option value="blocked">Blocked</option>
                    <option value="completed">Completed</option>
                  </select>
                  <select aria-label={`Priority for ${t.title}`} value={t.priority} onChange={(e) => updateLocalTask(t.id, { priority: e.target.value as ExecTask['priority'] })}>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                  <input type="date" aria-label={`Due date for ${t.title}`} value={t.due_date || ''} onChange={(e) => updateLocalTask(t.id, { due_date: e.target.value || null })} />
                  <input
                    aria-label={`Notes for ${t.title}`}
                    placeholder="Notes or completion evidence..."
                    value={t.notes}
                    onChange={(e) => updateLocalTask(t.id, { notes: e.target.value })}
                  />
                  <button type="button" className="outline" disabled={savingTaskId === t.id} onClick={() => saveTask(t)}>
                    {savingTaskId === t.id ? <LoaderCircle size={13} className="spin" /> : null} Save
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
