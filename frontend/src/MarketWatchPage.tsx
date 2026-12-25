import { FormEvent, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  CheckSquare,
  Download,
  ExternalLink,
  FileSpreadsheet,
  Globe,
  Lightbulb,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  TrendingUp,
} from 'lucide-react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { BrandMark } from './BrandMark';
import DataStudioModal from './DataStudioModal';
import { ApiFn, DataBadge, EmptyPanel, apiUrl, fmtCurrency, fmtDate } from './uiUtils';

type AnyObj = Record<string, any>;

const TABS = [
  ['overview', 'Competitive Insights'],
  ['pricing', 'Pricing Intelligence'],
  ['signals', 'Market Trends & Signals'],
  ['products', 'Products & Menu Breadth'],
  ['opportunities', 'Opportunity Finder'],
  ['register', 'Competitor Register'],
  ['forecasting', 'Forecasting'],
] as const;

export default function MarketWatchPage({
  api,
  businesses,
  initialBusinessId,
  tavilyConfigured,
  onNavigate,
}: {
  api: ApiFn;
  businesses: AnyObj[];
  initialBusinessId: number | null;
  tavilyConfigured: boolean;
  onNavigate: (page: string) => void;
}) {
  const [businessId, setBusinessId] = useState<number>(initialBusinessId || businesses[0]?.id || 0);
  const [tab, setTab] = useState<string>('overview');
  const [data, setData] = useState<AnyObj | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [channelFilter, setChannelFilter] = useState('');
  const [classFilter, setClassFilter] = useState('');
  const [dataClassFilter, setDataClassFilter] = useState('');
  const [q, setQ] = useState('');
  const [showStudio, setShowStudio] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  // Add entity form
  const [showAddEnt, setShowAddEnt] = useState(false);
  const [entName, setEntName] = useState('');
  const [entType, setEntType] = useState('direct');
  const [entLocation, setEntLocation] = useState('');
  const [entUrl, setEntUrl] = useState('');

  // Add price form
  const [showAddPrice, setShowAddPrice] = useState(false);
  const [prEntity, setPrEntity] = useState('');
  const [prProduct, setPrProduct] = useState('');
  const [prChannel, setPrChannel] = useState('in_store');
  const [prValue, setPrValue] = useState('');
  const [prDate, setPrDate] = useState(new Date().toISOString().slice(0, 10));

  // Add opportunity form
  const [showAddOpp, setShowAddOpp] = useState(false);
  const [oppTitle, setOppTitle] = useState('');
  const [oppSegment, setOppSegment] = useState('');
  const [oppRationale, setOppRationale] = useState('');
  const [oppUncertainty, setOppUncertainty] = useState('');

  // Forecasting state (Prompt 07)
  const [fcSources, setFcSources] = useState<AnyObj>({ revenue: [], kpi: [], price: [], search_interest: [] });
  const [fcType, setFcType] = useState<'revenue' | 'kpi' | 'price' | 'search_interest'>('revenue');
  const [fcRef, setFcRef] = useState('all');
  const [fcHorizon, setFcHorizon] = useState(3);
  const [fcResult, setFcResult] = useState<AnyObj | null>(null);
  const [fcBusy, setFcBusy] = useState(false);
  const [savedForecasts, setSavedForecasts] = useState<AnyObj[]>([]);

  useEffect(() => {
    if (initialBusinessId) setBusinessId(initialBusinessId);
    else if (!businessId && businesses[0]?.id) setBusinessId(businesses[0].id);
  }, [initialBusinessId, businesses]);

  async function loadMarket() {
    if (!businessId) return;
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (channelFilter) params.set('channel', channelFilter);
      if (classFilter) params.set('entity_type', classFilter);
      if (dataClassFilter) params.set('data_class', dataClassFilter);
      if (q.trim()) params.set('q', q.trim());
      const res = await api(`/api/market/businesses/${businessId}/overview?${params.toString()}`).then((r) => r.json());
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load Market Watch.');
    } finally {
      setLoading(false);
    }
  }

  async function loadForecastSources() {
    if (!businessId) return;
    try {
      const [res, runs] = await Promise.all([
        api(`/api/market/businesses/${businessId}/forecast-sources`).then((r) => r.json()),
        api(`/api/market/businesses/${businessId}/forecasts`).then((r) => r.json()),
      ]);
      setFcSources(res);
      setSavedForecasts(Array.isArray(runs) ? runs : []);
    } catch {
      // ignore
    }
  }

  useEffect(() => {
    loadMarket();
    loadForecastSources();
  }, [businessId, channelFilter, classFilter, dataClassFilter]);

  async function handleTavilyRefresh() {
    if (!businessId) return;
    setRefreshing(true);
    setError('');
    setNotice('');
    try {
      const res = await api(`/api/market/businesses/${businessId}/refresh-tavily`, { method: 'POST' }).then((r) => r.json());
      setNotice(`Added ${res.added_signals} web signal(s) (${res.deduplicated} deduplicated). ${res.note}`);
      await loadMarket();
      setTab('signals');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Tavily refresh failed.');
    } finally {
      setRefreshing(false);
    }
  }

  async function handleLoadDemoPilot() {
    if (!businessId) return;
    setError('');
    try {
      const res = await api(`/api/market/businesses/${businessId}/load-demo-pilot`, { method: 'POST' }).then((r) => r.json());
      setNotice(res.message);
      await loadMarket();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not load demo pilot.');
    }
  }

  async function handleAddEntity(e: FormEvent) {
    e.preventDefault();
    if (!entName.trim()) return;
    try {
      await api('/api/market/entities', {
        method: 'POST',
        body: JSON.stringify({
          business_id: businessId,
          name: entName.trim(),
          entity_type: entType,
          location: entLocation.trim(),
          website_url: entUrl.trim(),
          data_class: 'user_supplied',
        }),
      });
      setEntName('');
      setEntLocation('');
      setEntUrl('');
      setShowAddEnt(false);
      setNotice('Entity added to Competitor Register.');
      await loadMarket();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add entity.');
    }
  }

  async function handleAddPrice(e: FormEvent) {
    e.preventDefault();
    if (!prProduct.trim() || !prValue) return;
    try {
      await api('/api/market/prices', {
        method: 'POST',
        body: JSON.stringify({
          business_id: businessId,
          entity_name: prEntity.trim(),
          product_name: prProduct.trim(),
          channel: prChannel,
          currency: 'INR',
          price_value: Number(prValue),
          observed_date: prDate,
          data_class: 'user_supplied',
        }),
      });
      setPrProduct('');
      setPrValue('');
      setShowAddPrice(false);
      setNotice('Price observation recorded.');
      await loadMarket();
      await loadForecastSources();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add price observation.');
    }
  }

  async function handleOpportunityTask(oppId: number) {
    try {
      const res = await api(`/api/market/opportunities/${oppId}/create-task`, { method: 'POST' }).then((r) => r.json());
      setNotice(res.already_existed ? 'Task already exists in Action Center.' : `Created Action Center task: ${res.title}`);
      await loadMarket();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create task.');
    }
  }

  async function handleDeleteEntity(id: number) {
    try {
      await api(`/api/market/entities/${id}`, { method: 'DELETE' });
      await loadMarket();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not remove entity.');
    }
  }

  async function runForecast() {
    setFcBusy(true);
    setError('');
    try {
      const res = await api('/api/market/forecasts/run', {
        method: 'POST',
        body: JSON.stringify({ business_id: businessId, source_type: fcType, source_ref: fcRef, horizon: fcHorizon }),
      }).then((r) => r.json());
      setFcResult(res);
      if (res.status === 'completed') await loadForecastSources();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Forecast failed.');
    } finally {
      setFcBusy(false);
    }
  }

  const breadthData = useMemo(() => (data?.menu_breadth || []).slice(0, 8), [data]);
  const priceTrendData = useMemo(() => {
    const obs = data?.price_observations || [];
    const byDate: Record<string, AnyObj> = {};
    for (const p of obs) {
      if (!byDate[p.observed_date]) byDate[p.observed_date] = { date: p.observed_date };
      const k = p.channel;
      byDate[p.observed_date][k] = p.price_value;
    }
    return Object.values(byDate).sort((a, b) => a.date.localeCompare(b.date));
  }, [data]);

  const forecastChartData = useMemo(() => {
    if (!fcResult) return [];
    const hist = (fcResult.historical || []).map((pt: AnyObj) => ({
      date: pt.date,
      actual: pt.value,
      forecast: null,
      baseline: null,
      range: null,
    }));
    const fut = (fcResult.forecast || []).map((pt: AnyObj) => ({
      date: pt.date,
      actual: null,
      forecast: pt.value,
      baseline: pt.baseline_naive,
      range: [pt.lower_90, pt.upper_90],
    }));
    return [...hist, ...fut];
  }, [fcResult]);

  if (!businesses.length) {
    return (
      <section>
        <div className="sw-page-head">
          <div><div className="eyebrow muted">CORE WORKSPACE / INTELLIGENCE</div><h1>Market Watch</h1></div>
        </div>
        <EmptyPanel
          icon={BarChart3}
          title="Create a business first"
          text="Market Watch organizes competitors, channel pricing, web signals, menu breadth, opportunities, and forecasts around each business."
          action={<button type="button" className="primary" onClick={() => onNavigate('Businesses')}>Go to Businesses</button>}
        />
      </section>
    );
  }

  const summary = data?.summary || {};
  const availableRefs = fcSources[fcType] || [];

  return (
    <section>
      <div className="sw-page-head">
        <div>
          <div className="eyebrow muted">CORE WORKSPACE / COMPETITIVE INTELLIGENCE</div>
          <h1>Market Watch</h1>
          <p>Traceable competitors, channel-separated pricing (In-store, Zomato, Swiggy, Amazon, Flipkart), signals, opportunities, and validated forecasts.</p>
        </div>
        <div className="sw-head-actions">
          <button type="button" className="outline" onClick={() => setShowStudio(true)}>
            <FileSpreadsheet size={14} /> Import CSV / XLSX
          </button>
          <button type="button" className="outline" disabled={!tavilyConfigured || refreshing} onClick={handleTavilyRefresh} title={tavilyConfigured ? 'Fetch live web snippets via Tavily' : 'TAVILY_API_KEY not configured'}>
            <RefreshCw size={14} className={refreshing ? 'spin' : ''} /> {refreshing ? 'Refreshing…' : 'Live Tavily Refresh'}
          </button>
          {businessId > 0 && (
            <a className="outline" href={apiUrl(`/api/data-studio/export/prices-csv?business_id=${businessId}`)} style={{ textDecoration: 'none' }}>
              <Download size={14} /> Export CSV
            </a>
          )}
        </div>
      </div>

      {error && <div className="alert" role="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
      {notice && <div className="sw-notice-ok"><span>{notice}</span><button type="button" className="link-button" onClick={() => setNotice('')}>Dismiss</button></div>}

      <div className="sw-filter-bar">
        <select aria-label="Select business" value={businessId} onChange={(e) => setBusinessId(Number(e.target.value))}>
          {businesses.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}{b.location && !b.name.toLowerCase().includes(b.location.toLowerCase().split(',')[0].trim()) ? ` — ${b.location}` : ''}
            </option>
          ))}
        </select>
        <select aria-label="Filter by entity classification" value={classFilter} onChange={(e) => setClassFilter(e.target.value)}>
          <option value="">All classes</option>
          <option value="direct">Direct competitors</option>
          <option value="indirect">Indirect</option>
          <option value="substitute">Substitute / Adjacent</option>
          <option value="benchmark">National benchmark</option>
          <option value="channel">Delivery / Channel</option>
          <option value="platform">Marketplace platform</option>
        </select>
        <select aria-label="Filter by pricing channel" value={channelFilter} onChange={(e) => setChannelFilter(e.target.value)}>
          <option value="">All channels</option>
          <option value="in_store">In-store</option>
          <option value="first_party_app">First-party app</option>
          <option value="zomato">Zomato</option>
          <option value="swiggy">Swiggy</option>
          <option value="amazon">Amazon</option>
          <option value="flipkart">Flipkart</option>
          <option value="wholesale">Wholesale</option>
        </select>
        <select aria-label="Filter by provenance" value={dataClassFilter} onChange={(e) => setDataClassFilter(e.target.value)}>
          <option value="">All provenance</option>
          <option value="observed">Observed</option>
          <option value="imported">Imported</option>
          <option value="user_supplied">User supplied</option>
          <option value="demo">Demo / Illustrative</option>
        </select>
        <div className="searchbox" style={{ background: '#fff' }}>
          <Search size={14} />
          <input type="search" placeholder="Search brands, items…" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && loadMarket()} />
        </div>
        <button type="button" className="outline" onClick={loadMarket}>Apply</button>
        {summary.entity_count === 0 && (
          <button type="button" className="accent-btn" onClick={handleLoadDemoPilot}>
            <Sparkles size={13} /> Load illustrative pilot
          </button>
        )}
      </div>

      <div className="sw-tabs" role="tablist">
        {TABS.map(([id, label]) => {
          const count =
            id === 'pricing' ? summary.price_observation_count :
            id === 'signals' ? summary.signal_count :
            id === 'products' ? summary.product_count :
            id === 'opportunities' ? summary.opportunity_count :
            id === 'register' ? summary.entity_count :
            id === 'forecasting' ? savedForecasts.length :
            undefined;
          return (
            <button key={id} type="button" role="tab" aria-selected={tab === id} className={`sw-tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
              {label}{typeof count === 'number' && count > 0 ? ` (${count})` : ''}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="panel">Loading Market Watch intelligence…</div>
      ) : tab === 'overview' ? (
        <div className="sw-grid-2">
          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Competitor Menu / SKU Breadth</h3>
                <p>Count of distinct tracked items by brand (not bestseller ranking)</p>
              </div>
            </div>
            {breadthData.length === 0 ? (
              <EmptyPanel icon={BarChart3} title="No tracked menu / product items" text="Import products via Data Studio or load the clearly labelled illustrative pilot to preview brand comparison charts." />
            ) : (
              <div className="sw-chart-box">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={breadthData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e4e8ea" />
                    <XAxis dataKey="entity_name" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="total_items" name="Tracked items" fill="#F4C542" stroke="#d5a620" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Pricing Observations by Channel</h3>
                <p>{summary.distinct_price_dates > 1 ? `Dated series across ${summary.distinct_price_dates} date(s)` : 'Multiple dates required before establishing a trend'}</p>
              </div>
              <button type="button" className="link-button" onClick={() => setTab('pricing')}>Details</button>
            </div>
            {summary.distinct_price_dates < 2 ? (
              <EmptyPanel icon={TrendingUp} title="Single snapshot or no price history" text="At least two dated observations are required to plot price trends. Stratwise never invents intervening points." action={<button type="button" className="outline" onClick={() => { setTab('pricing'); setShowAddPrice(true); }}>Add observation</button>} />
            ) : (
              <div className="sw-chart-box">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={priceTrendData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e4e8ea" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="in_store" name="In-store" stroke="#F4C542" strokeWidth={2} connectNulls={false} />
                    <Line type="monotone" dataKey="zomato" name="Zomato" stroke="#C85278" strokeWidth={2} connectNulls={false} />
                    <Line type="monotone" dataKey="swiggy" name="Swiggy" stroke="#5B9BD5" strokeWidth={2} connectNulls={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Relative Search Interest (Index 0–100)</h3>
                <p>Strictly NOT market share or actual search volume</p>
              </div>
              <DataBadge label="user_supplied" />
            </div>
            {(data?.search_interest || []).length === 0 ? (
              <EmptyPanel icon={Search} title="Share of Search / Search Interest unavailable" text="Import a Google Trends CSV/XLSX export via Data Studio. Stratwise does not invent search shares from web snippets." action={<button type="button" className="outline" onClick={() => setShowStudio(true)}>Import Trends CSV</button>} />
            ) : (
              <div className="sw-chart-box">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data?.search_interest || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e4e8ea" />
                    <XAxis dataKey="period_date" tick={{ fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="interest_index" name="Relative index (0-100)" stroke="#5B9BD5" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="panel">
            <div className="panel-head">
              <div>
                <h3>Channel Price Matrix</h3>
                <p>In-store, Zomato, and Swiggy kept strictly separate</p>
              </div>
              <button type="button" className="link-button" onClick={() => setTab('pricing')}>Manage</button>
            </div>
            {(data?.price_matrix || []).length === 0 ? (
              <EmptyPanel icon={FileSpreadsheet} title="No price comparisons yet" text="Add observed prices or import a CSV/XLSX sheet." />
            ) : (
              <div className="table-scroll" style={{ marginTop: 8 }}>
                <table>
                  <thead><tr><th>Brand / Item</th><th>In-store</th><th>Zomato</th><th>Swiggy</th><th>Date</th></tr></thead>
                  <tbody>
                    {(data?.price_matrix || []).slice(0, 6).map((row: AnyObj, i: number) => (
                      <tr key={i}>
                        <td>
                          <BrandMark name={row.entity_name} size={14} />
                          <small style={{ display: 'block', color: '#707882', marginTop: 2 }}>{row.product_name}</small>
                        </td>
                        <td>{row.channels.in_store ? fmtCurrency(row.channels.in_store.price_value, row.currency) : '—'}</td>
                        <td>{row.channels.zomato ? fmtCurrency(row.channels.zomato.price_value, row.currency) : '—'}</td>
                        <td>{row.channels.swiggy ? fmtCurrency(row.channels.swiggy.price_value, row.currency) : '—'}</td>
                        <td>{row.latest_date}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      ) : tab === 'pricing' ? (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>Pricing Intelligence (Channel-Separated)</h3>
              <p>Observe and compare counter vs first-party app vs aggregator / marketplace pricing without conflating channels.</p>
            </div>
            <button type="button" className="primary" onClick={() => setShowAddPrice((v) => !v)}><Plus size={14} /> Add observation</button>
          </div>
          {showAddPrice && (
            <form className="sw-form-grid" style={{ marginTop: 12, padding: 12, background: '#f7f8f9', borderRadius: 8 }} onSubmit={handleAddPrice}>
              <label>Brand / Entity<input className="sw-input" value={prEntity} onChange={(e) => setPrEntity(e.target.value)} placeholder="e.g., Burger King" required /></label>
              <label>Product / Item<input className="sw-input" value={prProduct} onChange={(e) => setPrProduct(e.target.value)} placeholder="e.g., Crispy Veg Burger" required /></label>
              <label>Channel<select className="sw-select" value={prChannel} onChange={(e) => setPrChannel(e.target.value)}><option value="in_store">In-store</option><option value="first_party_app">First-party app</option><option value="zomato">Zomato</option><option value="swiggy">Swiggy</option><option value="amazon">Amazon</option><option value="flipkart">Flipkart</option><option value="wholesale">Wholesale</option></select></label>
              <label>Price (INR)<input className="sw-input" type="number" min="0.01" step="0.01" value={prValue} onChange={(e) => setPrValue(e.target.value)} required /></label>
              <label>Observed date<input className="sw-input" type="date" value={prDate} onChange={(e) => setPrDate(e.target.value)} required /></label>
              <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8 }}>
                <button type="submit" className="primary">Save observation</button>
                <button type="button" className="outline" onClick={() => setShowAddPrice(false)}>Cancel</button>
              </div>
            </form>
          )}
          <div className="table-scroll" style={{ marginTop: 12 }}>
            <table>
              <thead><tr><th>Entity</th><th>Product</th><th>Channel</th><th>Price</th><th>Observed</th><th>Provenance</th><th>Source</th><th /></tr></thead>
              <tbody>
                {(data?.price_observations || []).map((p: AnyObj) => (
                  <tr key={p.id}>
                    <td><BrandMark name={p.entity_name || '—'} size={14} /></td>
                    <td><b>{p.product_name}</b></td>
                    <td><DataBadge label={p.channel} variant="channel" /></td>
                    <td><b>{fmtCurrency(p.price_value, p.currency)}</b></td>
                    <td>{p.observed_date}</td>
                    <td><DataBadge label={p.data_class} /></td>
                    <td>{p.source_url ? <a href={p.source_url} target="_blank" rel="noopener noreferrer">Link <ExternalLink size={11} /></a> : (p.source_title || 'Manual')}</td>
                    <td><button type="button" className="icon-button" aria-label={`Delete price ${p.product_name}`} onClick={async () => { try { await api(`/api/market/prices/${p.id}`, { method: 'DELETE' }); await loadMarket(); await loadForecastSources(); } catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); } }}><Trash2 size={13} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!(data?.price_observations || []).length && <EmptyPanel icon={FileSpreadsheet} title="No price observations recorded" text="Record counter/app prices manually or import a CSV/XLSX dataset via Data Studio." />}
          </div>
        </div>
      ) : tab === 'signals' ? (
        <div className="panel">
          <div className="panel-head">
            <div><h3>Market Trends & Signals</h3><p>Retrieval date and publication date are stored separately; missing pub dates are never inferred.</p></div>
            <button type="button" className="outline" disabled={!tavilyConfigured || refreshing} onClick={handleTavilyRefresh}><Globe size={14} /> Fetch Tavily signals</button>
          </div>
          {(data?.signals || []).length === 0 ? (
            <EmptyPanel icon={Globe} title="No market signals yet" text="Click Live Tavily Refresh (when TAVILY_API_KEY is configured) or import news signals via Data Studio." />
          ) : (
            <div style={{ display: 'grid', gap: 10, marginTop: 12 }}>
              {(data?.signals || []).map((s: AnyObj) => (
                <article key={s.id} style={{ border: '1px solid #e4e8ea', borderRadius: 8, padding: 12 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                    <b>{s.title}</b>
                    <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}><DataBadge label={s.signal_type} /><DataBadge label={s.data_class} /><button type="button" className="icon-button" aria-label={`Delete signal ${s.title}`} onClick={async () => { try { await api(`/api/market/signals/${s.id}`, { method: 'DELETE' }); await loadMarket(); } catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); } }}><Trash2 size={13} /></button></div>
                  </div>
                  <p style={{ margin: '6px 0', fontSize: 12.5, color: '#4e5660' }}>{s.summary}</p>
                  <div style={{ fontSize: 11, color: '#707882', display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                    <span>Domain: {s.source_domain || '—'}</span>
                    <span>Published: {s.published_date || 'Not supplied'}</span>
                    <span>Retrieved: {fmtDate(s.retrieved_at)}</span>
                    {s.source_url && <a href={s.source_url} target="_blank" rel="noopener noreferrer">Source <ExternalLink size={11} /></a>}
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      ) : tab === 'products' ? (
        <div className="panel">
          <h3>Products / Menu Items Tracked ({(data?.products || []).length})</h3>
          <p className="subtle-note">Labelled strictly as tracked menu/SKU breadth — never called "bestsellers" without verified sales/ranking methodology.</p>
          <div className="table-scroll" style={{ marginTop: 10 }}>
            <table>
              <thead><tr><th>Entity</th><th>Item / SKU</th><th>Category</th><th>Data Class</th><th>Source</th><th /></tr></thead>
              <tbody>
                {(data?.products || []).map((p: AnyObj) => (
                  <tr key={p.id}><td><BrandMark name={p.entity_name || 'Unassigned'} size={14} /></td><td><b>{p.name}</b></td><td>{p.category || '—'}</td><td><DataBadge label={p.data_class} /></td><td>{p.source_ref || '—'}</td><td><button type="button" className="icon-button" aria-label={`Delete product ${p.name}`} onClick={async () => { try { await api(`/api/market/products/${p.id}`, { method: 'DELETE' }); await loadMarket(); } catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); } }}><Trash2 size={13} /></button></td></tr>
                ))}
              </tbody>
            </table>
            {!(data?.products || []).length && <EmptyPanel icon={BarChart3} title="No products or menu items tracked" text="Import products via Data Studio or load the illustrative pilot." />}
          </div>
        </div>
      ) : tab === 'opportunities' ? (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>Opportunity Finder</h3>
              <p>Evidence-backed gaps with explicit uncertainty disclosure. Converting an opportunity creates a linked task in Action Center without modifying original analyses.</p>
            </div>
            <button type="button" className="primary" onClick={() => setShowAddOpp((v) => !v)}><Plus size={14} /> Add opportunity</button>
          </div>
          {showAddOpp && (
            <form className="sw-form-grid" style={{ marginTop: 12, padding: 12, background: '#f7f8f9', borderRadius: 8 }} onSubmit={async (e) => {
              e.preventDefault();
              if (!oppTitle.trim()) return;
              setError('');
              try {
                await api('/api/market/opportunities', {
                  method: 'POST',
                  body: JSON.stringify({
                    business_id: businessId,
                    title: oppTitle.trim(),
                    segment: oppSegment.trim(),
                    rationale: oppRationale.trim(),
                    uncertainty: oppUncertainty.trim(),
                    data_class: 'user_supplied',
                  }),
                });
                setOppTitle(''); setOppSegment(''); setOppRationale(''); setOppUncertainty('');
                setShowAddOpp(false);
                setNotice('Opportunity saved to Opportunity Finder.');
                await loadMarket();
              } catch (err) {
                setError(err instanceof Error ? err.message : 'Could not save opportunity.');
              }
            }}>
              <label>Opportunity title *<input className="sw-input" value={oppTitle} onChange={(e) => setOppTitle(e.target.value)} placeholder="e.g., Direct WhatsApp pre-order combo" required /></label>
              <label>Target segment<input className="sw-input" value={oppSegment} onChange={(e) => setOppSegment(e.target.value)} placeholder="e.g., Nearby college hostels" /></label>
              <label className="wide">Rationale<textarea className="sw-textarea" rows={2} value={oppRationale} onChange={(e) => setOppRationale(e.target.value)} /></label>
              <label className="wide">Uncertainty / verification needed<input className="sw-input" value={oppUncertainty} onChange={(e) => setOppUncertainty(e.target.value)} placeholder="e.g., Validate repeat orders with 20 customers first" /></label>
              <div className="wide" style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className="outline" onClick={() => setShowAddOpp(false)}>Cancel</button>
                <button type="submit" className="primary">Save opportunity</button>
              </div>
            </form>
          )}
          <div style={{ display: 'grid', gap: 10, marginTop: 12 }}>
            {(data?.opportunities || []).length === 0 ? (
              <EmptyPanel icon={Lightbulb} title="No opportunities logged" text="Add an opportunity above or load the illustrative pilot to explore competitor-gap tracking." />
            ) : (
              (data?.opportunities || []).map((o: AnyObj) => (
                <article key={o.id} style={{ border: '1px solid #d2d8d6', borderRadius: 8, padding: 12, display: 'grid', gap: 6 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                    <b>{o.title}</b>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <DataBadge label={o.data_class} />
                      <DataBadge label={o.status} />
                    </div>
                  </div>
                  <div style={{ fontSize: 12, color: '#4e5660' }}><b>Segment:</b> {o.segment || 'Unspecified'} — {o.rationale}</div>
                  <div style={{ fontSize: 11.5, color: '#707882' }}><b>Evidence:</b> {o.evidence_summary || 'User hypothesis'} · <b>Uncertainty:</b> {o.uncertainty || 'Requires customer validation'}</div>
                  <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
                    <button type="button" className="outline" onClick={async () => {
                      setError('');
                      try { await api(`/api/market/opportunities/${o.id}`, { method: 'PATCH', body: JSON.stringify({ status: 'saved' }) }); await loadMarket(); }
                      catch (err) { setError(err instanceof Error ? err.message : 'Could not update opportunity.'); }
                    }}>Save</button>
                    <button type="button" className="outline" onClick={async () => {
                      setError('');
                      try { await api(`/api/market/opportunities/${o.id}`, { method: 'PATCH', body: JSON.stringify({ status: 'dismissed' }) }); await loadMarket(); }
                      catch (err) { setError(err instanceof Error ? err.message : 'Could not update opportunity.'); }
                    }}>Dismiss</button>
                    <button type="button" className="primary" onClick={() => handleOpportunityTask(o.id)}>
                      <CheckSquare size={13} /> {o.linked_task_id ? 'Open / Already in Action Center' : 'Create Action Item'}
                    </button>
                    <button type="button" className="icon-button" aria-label={`Delete opportunity ${o.title}`} onClick={async () => {
                      setError('');
                      try { await api(`/api/market/opportunities/${o.id}`, { method: 'DELETE' }); await loadMarket(); }
                      catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); }
                    }}><Trash2 size={13} /></button>
                  </div>
                </article>
              ))
            )}
          </div>
        </div>
      ) : tab === 'register' ? (
        <div className="panel">
          <div className="panel-head">
            <div><h3>Competitor Register</h3><p>Direct/indirect competitors, national benchmarks, substitutes, and delivery/marketplace channels kept strictly distinct.</p></div>
            <button type="button" className="primary" onClick={() => setShowAddEnt((v) => !v)}><Plus size={14} /> Add entity</button>
          </div>
          {showAddEnt && (
            <form className="sw-form-grid" style={{ marginTop: 12, padding: 12, background: '#f7f8f9', borderRadius: 8 }} onSubmit={handleAddEntity}>
              <label>Entity name *<input className="sw-input" value={entName} onChange={(e) => setEntName(e.target.value)} placeholder="e.g., McDonald's or Zomato" required /></label>
              <label>Classification<select className="sw-select" value={entType} onChange={(e) => setEntType(e.target.value)}><option value="direct">Direct competitor</option><option value="indirect">Indirect competitor</option><option value="substitute">Substitute / Adjacent</option><option value="benchmark">National benchmark</option><option value="channel">Delivery / Channel (e.g., Zomato/Swiggy)</option><option value="platform">Marketplace platform (e.g., Amazon/Flipkart)</option><option value="supplier">Supplier</option></select></label>
              <label>Location<input className="sw-input" value={entLocation} onChange={(e) => setEntLocation(e.target.value)} placeholder="e.g., RT Nagar, Bengaluru" /></label>
              <label>Website URL<input className="sw-input" type="url" value={entUrl} onChange={(e) => setEntUrl(e.target.value)} placeholder="https://…" /></label>
              <div className="wide" style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                <button type="button" className="outline" onClick={() => setShowAddEnt(false)}>Cancel</button>
                <button type="submit" className="primary">Save entity</button>
              </div>
            </form>
          )}
          <div className="table-scroll" style={{ marginTop: 12 }}>
            <table>
              <thead><tr><th>Brand / Entity</th><th>Class</th><th>Location</th><th>Verification</th><th>Data Class</th><th /></tr></thead>
              <tbody>
                {(data?.entities || []).map((e: AnyObj) => (
                  <tr key={e.id}>
                    <td><BrandMark name={e.name} brandKey={e.brand_key} size={15} /><small style={{ display: 'block', color: '#707882', marginTop: 2 }}>{e.description}</small></td>
                    <td><DataBadge label={e.entity_type} variant={e.entity_type === 'channel' || e.entity_type === 'platform' ? 'channel' : ''} /></td>
                    <td>{e.location || '—'}</td>
                    <td><DataBadge label={e.verification_status} /></td>
                    <td><DataBadge label={e.data_class} /></td>
                    <td><button type="button" className="icon-button" aria-label={`Remove ${e.name}`} onClick={() => handleDeleteEntity(e.id)}><Trash2 size={14} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {!(data?.entities || []).length && <EmptyPanel icon={BarChart3} title="Competitor register is empty" text="Add verified competitors or delivery channels manually, import CSV/XLSX, or click Load illustrative pilot." />}
          </div>
        </div>
      ) : (
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3>Predictive Intelligence & Statistical Forecasting</h3>
              <p>Chronological validation comparing naive, moving average, SES, Holt linear, and seasonal-naive baselines. Returns honest "insufficient data" when history is too sparse.</p>
            </div>
          </div>
          <div className="sw-filter-bar" style={{ marginTop: 12 }}>
            <select aria-label="Forecast source type" value={fcType} onChange={(e) => { const t = e.target.value as any; setFcType(t); setFcRef(fcSources[t]?.[0]?.ref || 'all'); setFcResult(null); }}>
              <option value="revenue">Gross Revenue Actuals</option>
              <option value="kpi">Performance KPI</option>
              <option value="price">Price History (Product + Channel)</option>
              <option value="search_interest">Relative Search Interest</option>
            </select>
            <select aria-label="Forecast series" value={fcRef} onChange={(e) => setFcRef(e.target.value)}>
              {availableRefs.length === 0 ? <option value="">No recorded series</option> : availableRefs.map((s: AnyObj) => <option key={s.ref} value={s.ref}>{s.label} ({s.count} pts)</option>)}
            </select>
            <select aria-label="Forecast horizon" value={fcHorizon} onChange={(e) => setFcHorizon(Number(e.target.value))}>
              <option value={3}>Horizon: 3 periods</option>
              <option value={6}>Horizon: 6 periods</option>
              <option value={12}>Horizon: 12 periods</option>
            </select>
            <button type="button" className="primary" disabled={fcBusy || !availableRefs.length} onClick={runForecast}>
              {fcBusy ? 'Evaluating…' : 'Run validated forecast'}
            </button>
          </div>

          {fcResult?.status === 'insufficient_data' ? (
            <div style={{ display: 'grid', gap: 10, marginTop: 8 }}>
              <div className="demo-callout">
                <AlertTriangle size={16} />
                <span><b>Insufficient data ({fcResult.row_count}/{fcResult.minimum_required} observations):</b> {fcResult.reason}</span>
              </div>
              {fcResult.descriptive_summary && (
                <div className="sw-kpi-grid">
                  <div className="sw-kpi-card"><small>Observations</small><strong>{fcResult.descriptive_summary.count}</strong><span>{fcResult.descriptive_summary.first_date} → {fcResult.descriptive_summary.last_date}</span></div>
                  <div className="sw-kpi-card"><small>Observed mean</small><strong>{fcResult.descriptive_summary.mean}</strong><span>{fcResult.unit} (descriptive only)</span></div>
                  <div className="sw-kpi-card"><small>Min / Max</small><strong>{fcResult.descriptive_summary.min} / {fcResult.descriptive_summary.max}</strong><span>Not a forecast</span></div>
                  <div className="sw-kpi-card"><small>Engine version</small><strong style={{ fontSize: 13 }}>{fcResult.engine_version}</strong><span>{fmtDate(fcResult.generated_at)}</span></div>
                </div>
              )}
            </div>
          ) : fcResult?.status === 'completed' ? (
            <div style={{ display: 'grid', gap: 14 }}>
              <div className="sw-kpi-grid">
                <div className="sw-kpi-card"><small>Selected model</small><strong style={{ fontSize: 15 }}>{fcResult.selected_model_label}</strong><span>{fcResult.frequency} · {fcResult.row_count} pts</span></div>
                <div className="sw-kpi-card"><small>Validation MAE</small><strong>{fcResult.mae}</strong><span>Holdout: {fcResult.validation_period}</span></div>
                <div className="sw-kpi-card"><small>Validation RMSE</small><strong>{fcResult.rmse}</strong><span>Naive baseline: {fcResult.baseline_naive_rmse}</span></div>
                <div className="sw-kpi-card"><small>Beats baseline?</small><strong>{fcResult.beats_baseline ? 'Yes' : 'No (equal/worse)'}</strong><span>Training: {fcResult.training_period}</span></div>
              </div>
              <div className="sw-chart-box" style={{ height: 270 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={forecastChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e4e8ea" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Area type="monotone" dataKey="range" name="90% residual interval" fill="#5B9BD5" fillOpacity={0.16} stroke="none" />
                    <Line type="monotone" dataKey="actual" name="Historical observed" stroke="#161a1d" strokeWidth={2} />
                    <Line type="monotone" dataKey="forecast" name="Statistical forecast" stroke="#C85278" strokeWidth={2} strokeDasharray="5 4" />
                    <Line type="monotone" dataKey="baseline" name="Naive baseline" stroke="#F4C542" strokeWidth={1.5} strokeDasharray="2 3" />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
              <div className="table-scroll">
                <table>
                  <thead><tr><th>Model</th><th>MAE</th><th>RMSE</th></tr></thead>
                  <tbody>
                    {fcResult.baseline_comparison.map((m: AnyObj) => (
                      <tr key={m.model_key}><td><b>{m.model_label}</b></td><td>{m.mae}</td><td>{m.rmse}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: '#586069' }}>
                {fcResult.limitations.map((lim: string, i: number) => <li key={i}>{lim}</li>)}
              </ul>
            </div>
          ) : (
            <EmptyPanel icon={TrendingUp} title="Ready to validate time-series history" text="Select a revenue, KPI, price, or search-interest series with at least 6 dated observations. New ventures without history should use assumption-based scenario planning." />
          )}

          {savedForecasts.length > 0 && (
            <div style={{ marginTop: 18, borderTop: '1px solid #e4e8ea', paddingTop: 14 }}>
              <h4 style={{ margin: '0 0 8px', fontSize: 13 }}>Saved Forecast Runs ({savedForecasts.length})</h4>
              <div className="table-scroll">
                <table>
                  <thead><tr><th>Metric</th><th>Model</th><th>Horizon</th><th>MAE / RMSE</th><th>Created</th><th>Actions</th></tr></thead>
                  <tbody>
                    {savedForecasts.map((run) => (
                      <tr key={run.id}>
                        <td><b>{run.metric_label}</b> <small style={{ display: 'block', color: '#707882' }}>{run.engine_version} · {run.row_count} pts</small></td>
                        <td>{run.selected_model}</td>
                        <td>{run.horizon}</td>
                        <td>{run.mae} / {run.rmse}</td>
                        <td>{fmtDate(run.created_at)}</td>
                        <td style={{ display: 'flex', gap: 6 }}>
                          <button type="button" className="outline" style={{ padding: '4px 8px', fontSize: 11 }} onClick={() => setFcResult(run.result)}>Load</button>
                          <button type="button" className="icon-button" aria-label={`Delete forecast ${run.id}`} onClick={async () => {
                            try { await api(`/api/market/forecasts/${run.id}`, { method: 'DELETE' }); await loadForecastSources(); }
                            catch (err) { setError(err instanceof Error ? err.message : 'Delete failed.'); }
                          }}><Trash2 size={13} /></button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {showStudio && (
        <DataStudioModal
          api={api}
          businesses={businesses}
          defaultBusinessId={businessId}
          defaultCategory={tab === 'pricing' ? 'prices' : tab === 'products' ? 'products' : tab === 'signals' ? 'signals' : 'prices'}
          onClose={() => setShowStudio(false)}
          onImported={() => {
            loadMarket();
            loadForecastSources();
          }}
        />
      )}
    </section>
  );
}
