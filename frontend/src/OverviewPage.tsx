import { lazy, Suspense, useEffect, useState } from 'react';
import {
  Activity,
  ArrowRight,
  BarChart3,
  Briefcase,
  CheckSquare,
  FileSpreadsheet,
  FolderArchive,
  GitBranch,
  Layers,
  Lightbulb,
  MessageSquare,
  Plus,
  Shield,
  TrendingUp,
  Wallet,
} from 'lucide-react';
import SampleGallery from './SampleGallery';
import { ApiFn, DataBadge, EmptyPanel, fmtCurrency, fmtDate } from './uiUtils';

const AnalysisSignalsChart = lazy(() => import('./AnalysisSignalsChart'));
type AnyObj = Record<string, any>;

export default function OverviewPage({
  api,
  analyses,
  chart,
  sampleCatalog,
  sampleLoading,
  onOpenSample,
  onQuickIdea,
  onNewAnalysis,
  onOpenAnalysis,
  onNavigate,
  onOpenDecisions,
}: {
  api: ApiFn;
  analyses: AnyObj[];
  chart: { name: string; market: number | null; risk: number | null }[];
  sampleCatalog: { slug: string; name: string; industry: string; description: string }[];
  sampleLoading: string | null;
  onOpenSample: (slug: string) => void;
  onQuickIdea: (idea: string) => void;
  onNewAnalysis: () => void;
  onOpenAnalysis: (a: AnyObj) => void;
  onNavigate: (page: string) => void;
  onOpenDecisions: () => void;
}) {
  const [ws, setWs] = useState<AnyObj | null>(null);

  useEffect(() => {
    api('/api/workspace/overview')
      .then((r) => r.json())
      .then(setWs)
      .catch(() => setWs(null));
  }, [analyses.length]);

  const counts = ws?.counts || {};
  const completed = analyses.filter((a) => a.status === 'completed');

  return (
    <section>
      <div className="sw-page-head">
        <div>
          <div className="eyebrow muted">STRATWISE / COMMAND CENTER</div>
          <h1>Workspace Overview</h1>
          <p>Real owner-scoped metrics across your businesses, Market Watch, analyses, financials, pipeline, and execution tasks.</p>
        </div>
        <div className="sw-head-actions">
          <button type="button" className="outline" onClick={() => onNavigate('Chat')}>
            <MessageSquare size={14} /> Open Chat
          </button>
          <button type="button" className="outline" onClick={() => onNavigate('Market Watch')}>
            <BarChart3 size={14} /> Market Watch
          </button>
          <button type="button" className="primary" onClick={onNewAnalysis}>
            <Plus size={14} /> New analysis
          </button>
        </div>
      </div>

      <div className="sw-kpi-grid">
        <button type="button" className="sw-kpi-card" style={{ textAlign: 'left', cursor: 'pointer' }} onClick={() => onNavigate('Businesses')}>
          <small><Briefcase size={13} /> Active businesses</small>
          <strong>{counts.businesses ?? '—'}</strong>
          <span>{counts.market_entities ?? 0} tracked market entities</span>
        </button>
        <button type="button" className="sw-kpi-card" style={{ textAlign: 'left', cursor: 'pointer' }} onClick={() => onNavigate('Analyses')}>
          <small><Layers size={13} /> Analyses & reports</small>
          <strong>{analyses.length}</strong>
          <span>{completed.length} completed · {counts.reports ?? 0} exports</span>
        </button>
        <button type="button" className="sw-kpi-card" style={{ textAlign: 'left', cursor: 'pointer' }} onClick={() => onNavigate('Revenue')}>
          <small><Wallet size={13} /> Recorded revenue</small>
          <strong>
            {ws?.revenue_summary?.has_entries
              ? fmtCurrency((ws.revenue_summary.actual_gross_revenue || 0) + (ws.revenue_summary.imported_gross_revenue || 0), ws.revenue_summary.currency)
              : 'Not configured'}
          </strong>
          <span>{ws?.revenue_summary?.has_entries ? 'Actual + imported entries only' : 'Add actuals in Revenue or Data Studio'}</span>
        </button>
        <button type="button" className="sw-kpi-card" style={{ textAlign: 'left', cursor: 'pointer' }} onClick={() => onNavigate('Action Center')}>
          <small><CheckSquare size={13} /> Open action items</small>
          <strong>{counts.tasks_open ?? '—'}</strong>
          <span>{counts.pipeline_open ?? 0} active pipeline · {counts.insights ?? 0} insights</span>
        </button>
      </div>

      <div className="sw-grid-2">
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>Analysis signals</h3>
              <p>Market attractiveness vs risk exposure across completed runs</p>
            </div>
            <button type="button" className="link-button" onClick={() => onNavigate('Analyses')}>View all <ArrowRight size={12} style={{ verticalAlign: 'middle' }} /></button>
          </div>
          {chart.length ? (
            <Suspense fallback={<div className="chart" />}>
              <AnalysisSignalsChart chart={chart} />
            </Suspense>
          ) : (
            <EmptyPanel icon={BarChart3} title="No completed analyses yet" text="Run a seven-agent analysis or open an illustrative sample below to view signal comparisons." />
          )}
        </div>

        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>Recent analyses</h3>
              <p>Latest decisions from your saved history</p>
            </div>
            <button type="button" className="link-button" onClick={() => onNavigate('Analyses')}>See all</button>
          </div>
          {analyses.length === 0 ? (
            <EmptyPanel icon={Activity} title="No analyses recorded" text="Click New analysis to start evaluating your first venture." />
          ) : (
            <div className="table-scroll" style={{ marginTop: 8 }}>
              <table>
                <thead><tr><th>Business</th><th>Mode</th><th>Decision</th><th>Status</th></tr></thead>
                <tbody>
                  {analyses.slice(0, 6).map((a) => (
                    <tr key={a.id} onClick={() => onOpenAnalysis(a)}>
                      <td><b>{a.business?.name}</b><small style={{ display: 'block', color: '#707882' }}>{fmtDate(a.created_at)}</small></td>
                      <td><DataBadge label={a.mode} /></td>
                      <td>{a.result?.decision?.decision || '—'}</td>
                      <td><DataBadge label={a.status} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      <div className="sw-grid-3">
        <div className="panel">
          <div className="panel-head">
            <h3>Market Watch & Signals</h3>
            <button type="button" className="link-button" onClick={() => onNavigate('Market Watch')}>Open</button>
          </div>
          <p className="subtle-note" style={{ margin: '6px 0 8px' }}>
            {counts.price_observations ?? 0} price obs · {counts.market_signals ?? 0} signals · {counts.opportunities ?? 0} opportunities · {counts.imports ?? 0} CSV/XLSX imports
          </p>
          {(ws?.recent_signals || []).length === 0 ? (
            <p className="subtle-note">No market signals collected yet.</p>
          ) : (
            <ul style={{ paddingLeft: 16, margin: 0, fontSize: 12, display: 'grid', gap: 5 }}>
              {ws?.recent_signals.map((s: AnyObj) => (
                <li key={s.id}>{s.title} <DataBadge label={s.data_class} /></li>
              ))}
            </ul>
          )}
        </div>

        <div className="panel">
          <div className="panel-head">
            <h3>Insights & Action Center</h3>
            <button type="button" className="link-button" onClick={() => onNavigate('Insights')}>Insights</button>
          </div>
          {(ws?.open_actions || []).length === 0 ? (
            <p className="subtle-note" style={{ marginTop: 10 }}>No open tasks yet. Convert opportunities or roadmap items into tasks.</p>
          ) : (
            <ul style={{ paddingLeft: 16, margin: '8px 0 0', fontSize: 12, display: 'grid', gap: 5 }}>
              {ws?.open_actions.map((t: AnyObj) => (
                <li key={t.id}><b>{t.title}</b> <DataBadge label={t.priority} /></li>
              ))}
            </ul>
          )}
        </div>

        <div className="panel">
          <div className="panel-head">
            <h3>Workspace coverage</h3>
            <button type="button" className="link-button" onClick={() => onNavigate('Security')}>Security</button>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 7, marginTop: 10, fontSize: 12 }}>
            <button type="button" className="outline" onClick={() => onNavigate('Network')}><GitBranch size={13} /> Network ({counts.relationships ?? 0})</button>
            <button type="button" className="outline" onClick={() => onNavigate('Performance')}><TrendingUp size={13} /> KPIs ({counts.kpis ?? 0})</button>
            <button type="button" className="outline" onClick={() => onNavigate('Pipeline')}><Lightbulb size={13} /> Pipeline ({counts.pipeline_open ?? 0})</button>
            <button type="button" className="outline" onClick={() => onNavigate('Assets')}><FolderArchive size={13} /> Assets ({counts.assets ?? 0})</button>
            <button type="button" className="outline" onClick={() => onNavigate('Reports')}><FileSpreadsheet size={13} /> Reports ({counts.reports ?? 0})</button>
            <button type="button" className="outline" onClick={() => onNavigate('Security')}><Shield size={13} /> Security</button>
          </div>
        </div>
      </div>

      <SampleGallery items={sampleCatalog} onOpen={onOpenSample} onQuick={onQuickIdea} loadingSlug={sampleLoading} />

      <div className="trust-note">
        Actual, observed, user-supplied, calculated, forecast, and illustrative demo values are labelled separately across every Stratwise module.
        <button type="button" onClick={onOpenDecisions}>
          How decisions work <ArrowRight size={13} />
        </button>
      </div>
    </section>
  );
}
