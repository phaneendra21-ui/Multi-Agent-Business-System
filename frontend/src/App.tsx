import { MarketSizingFields, MarketSizingPanel, validateMarketSizing } from './MarketSizing';
import { FormEvent, lazy, Suspense, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  BarChart3,
  Briefcase,
  BriefcaseBusiness,
  Check,
  CheckSquare,
  ChevronDown,
  CircleHelp,
  Clock3,
  Compass,
  FileSpreadsheet,
  FileText,
  FolderArchive,
  GitBranch,
  Layers,
  LayoutDashboard,
  Lightbulb,
  LoaderCircle,
  Menu,
  MessageSquare,
  Plus,
  Search,
  Shield,
  ShieldAlert,
  Sparkles,
  Target,
  TrendingUp,
  Wallet,
  X,
} from 'lucide-react';
import SampleGallery from './SampleGallery';
import AgentOutput from './AgentOutput';
import AuthScreen, { AuthUser, SessionInfo } from './AuthScreen';
import AccountModal, { AccountTab } from './AccountModal';
import ChatWorkspace, { ChatTarget } from './ChatWorkspace';
import ReportsPage from './ReportsPage';
import ExecutionAndRefreshPanel from './ExecutionAndRefreshPanel';
import OverviewPage from './OverviewPage';
import BusinessesPage from './BusinessesPage';
import MarketWatchPage from './MarketWatchPage';
import { InsightsPage, NetworkPage, PerformancePage, RevenuePage } from './GrowthModules';
import { ActionCenterPage, AssetsPage, PipelinePage, SecurityPage } from './OperationsModules';

const AnalysisSignalsChart = lazy(() => import('./AnalysisSignalsChart'));

const API = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
type AnyObj = Record<string, any>;
type Analysis = {
  id: number;
  slug?: string;
  business: AnyObj;
  status: string;
  mode: string;
  result: AnyObj;
  archived_at?: string | null;
  created_at: string;
  error?: string;
};
type ScenarioRecord = {
  id: number;
  analysis_id: number;
  status: string;
  kind?: string;
  label?: string;
  business_profile: AnyObj;
  changed_fields: string[];
  affected_agents: string[];
  mode: string;
  result: AnyObj;
  error?: string;
  created_at?: string;
};
type FollowupRecord = {
  id: number;
  scenario_id?: number | null;
  question: string;
  answer: string;
  created_at: string;
};

const blankBusiness: AnyObj = {
  name: '',
  idea: '',
  industry: '',
  location: '',
  target_customers: '',
  startup_budget: null,
  objectives: '',
  timeline: '',
  context: '',
  assumptions: {},
  market_sizing: null,
};

const financialFields: [string, string][] = [
  ['price_per_unit', 'Average revenue per unit / month (INR)'],
  ['expected_units_per_month', 'Expected monthly demand (units)'],
  ['downside_units_per_month', 'Downside monthly demand (units)'],
  ['upside_units_per_month', 'Upside monthly demand (units)'],
  ['fixed_monthly_costs', 'Fixed operating costs / month (INR)'],
  ['variable_cost_per_unit', 'Variable cost per unit (INR)'],
  ['marketing_budget_monthly', 'Marketing budget / month (INR)'],
];

const capitalFields: [string, string][] = [
  ['setup_capex', 'One-time setup / registration costs (INR)'],
  ['equipment_inventory', 'Initial equipment & inventory (INR)'],
  ['deposits_prelaunch', 'Deposits & pre-launch costs (INR)'],
  ['working_capital_reserve', 'Working capital reserve (INR)'],
  ['contingency_buffer', 'Contingency buffer (INR)'],
  ['available_starting_cash', 'Available starting cash (INR, overrides budget for runway)'],
];

const samples: AnyObj[] = [
  {
    name: 'CampusCart',
    idea: 'An online grocery delivery startup for university students, combining budget-aware weekly baskets, scheduled campus delivery and a low-waste packaging option.',
    industry: 'Grocery & retail',
    location: 'Pune, India',
    target_customers: 'University students living on or near campus',
    startup_budget: 850000,
    objectives: 'Run a campus pilot, prove repeat purchase and reach positive contribution margin.',
    timeline: 'Six-month pilot',
    context: 'Start with one campus and a small local supplier network.',
  },
  {
    name: 'LearnLoop AI',
    idea: 'An AI-powered education platform that gives secondary school students adaptive practice, teacher dashboards and curriculum-aligned progress insights.',
    industry: 'Education technology',
    location: 'Bengaluru, India',
    target_customers: 'Secondary school students, parents and teachers',
    startup_budget: 1800000,
    objectives: 'Validate learning outcomes and school willingness to pay with a small cohort.',
    timeline: 'Nine-month pilot',
    context: 'Protect student data and keep teachers in control of learning plans.',
  },
  {
    name: 'TerraForm Pack',
    idea: 'A sustainable packaging manufacturer producing compostable molded-fiber food containers for regional restaurants and specialty food brands.',
    industry: 'Sustainable manufacturing',
    location: 'Pune, India',
    target_customers: 'Restaurants, food brands and regional distributors',
    startup_budget: 6000000,
    objectives: 'Validate product performance, buyer demand and production economics before equipment expansion.',
    timeline: 'Twelve-month feasibility phase',
    context: 'Confirm material certifications, sourcing and pilot production capacity.',
  },
];

const agentMeta: [string, string, string][] = [
  ['intake', 'Business intake', 'Normalizes the venture profile and flags missing inputs.'],
  ['market', 'Market research', 'Frames customer needs, opportunity and evidence gaps.'],
  ['competitor', 'Competitor landscape', 'Maps direct substitutes and differentiation.'],
  ['technology', 'Technology feasibility', 'Plans the delivery path, dependencies and complexity.'],
  ['finance', 'Financial analysis', 'Calculates unit economics from stated inputs.'],
  ['risk', 'Risk assessment', 'Scores key risks and practical mitigations.'],
  ['strategy', 'Strategy synthesis', 'Combines findings into an explainable decision.'],
];

const navGroups = [
  {
    label: 'Core Workspace',
    items: [
      ['Overview', LayoutDashboard],
      ['Businesses', Briefcase],
      ['Market Watch', BarChart3],
      ['Analyses', Layers],
      ['Chat', MessageSquare],
    ],
  },
  {
    label: 'Intelligence & Growth',
    items: [
      ['Insights', Lightbulb],
      ['Network', GitBranch],
      ['Performance', Activity],
      ['Revenue', Wallet],
      ['Pipeline', TrendingUp],
    ],
  },
  {
    label: 'Execution & Governance',
    items: [
      ['Action Center', CheckSquare],
      ['Reports', FileSpreadsheet],
      ['Assets', FolderArchive],
      ['Security', Shield],
    ],
  },
] as const;

function money(v: any) {
  return typeof v === 'number'
    ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(v)
    : 'Not provided';
}

function decisionColor(v: string) {
  return v === 'PROCEED' ? 'green' : v === 'RECONSIDER' ? 'red' : 'amber';
}

function asArray(v: any): any[] {
  return Array.isArray(v) ? v : v == null ? [] : [String(v)];
}

function extractErrorDetail(body: any, status: number): string {
  const detail = body?.detail;
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((item: any) => {
        if (typeof item === 'string') return item;
        const msg = item?.msg ? String(item.msg) : '';
        const loc = Array.isArray(item?.loc) ? item.loc.slice(1).join('.') : '';
        return loc && msg ? `${loc}: ${msg}` : msg || JSON.stringify(item);
      })
      .join('; ');
  }
  if (detail && typeof detail === 'object') return JSON.stringify(detail);
  return `Request failed (${status})`;
}

function cloneBusiness(b: AnyObj): AnyObj {
  return {
    name: b?.name ?? '',
    idea: b?.idea ?? '',
    industry: b?.industry ?? '',
    location: b?.location ?? '',
    target_customers: b?.target_customers ?? '',
    startup_budget: b?.startup_budget ?? null,
    objectives: b?.objectives ?? '',
    timeline: b?.timeline ?? '',
    context: b?.context ?? '',
    assumptions: { ...(b?.assumptions || {}) },
    market_sizing: b?.market_sizing
      ? {
          ...b.market_sizing,
          references: Array.isArray(b.market_sizing.references)
            ? b.market_sizing.references.map((r: AnyObj) => ({ ...r }))
            : [],
        }
      : null,
  };
}

function validateBusinessInput(b: AnyObj): { message: string; isSizing: boolean } {
  if (String(b.name || '').trim().length < 2) {
    return { message: 'Business name must be at least 2 characters.', isSizing: false };
  }
  if (String(b.idea || '').trim().length < 12) {
    return { message: 'Business idea must be at least 12 characters.', isSizing: false };
  }
  if (b.startup_budget !== null && b.startup_budget !== undefined && b.startup_budget !== '') {
    const budget = Number(b.startup_budget);
    if (!Number.isFinite(budget) || budget < 0) {
      return { message: 'Startup budget must be 0 or greater.', isSizing: false };
    }
  }
  const low = b.assumptions?.downside_units_per_month;
  const expected = b.assumptions?.expected_units_per_month;
  const high = b.assumptions?.upside_units_per_month;
  if (low != null && expected != null && Number(low) > Number(expected)) {
    return { message: 'Downside monthly demand must not exceed expected monthly demand.', isSizing: false };
  }
  if (high != null && expected != null && Number(high) < Number(expected)) {
    return { message: 'Upside monthly demand must not be below expected monthly demand.', isSizing: false };
  }
  const sizingError = validateMarketSizing(b.market_sizing);
  if (sizingError) {
    return { message: sizingError, isSizing: true };
  }
  return { message: '', isSizing: false };
}

function App() {
  const [page, setPage] = useState(() => (window.location.hash.startsWith('#chat') ? 'Chat' : 'Overview'));
  const [authChecking, setAuthChecking] = useState(true);
  const [sessionInfo, setSessionInfo] = useState<SessionInfo>({
    authenticated: false,
    needs_setup: false,
    allow_registration: true,
    user: null,
    csrf_token: null,
    reason: null,
  });
  const csrfTokenRef = useRef<string>('');
  const [businesses, setBusinesses] = useState<AnyObj[]>([]);
  const [navFilter, setNavFilter] = useState('');
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [marketBizId, setMarketBizId] = useState<number | null>(null);
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [selected, setSelected] = useState<Analysis | null>(null);
  const [health, setHealth] = useState<AnyObj | null>(null);
  const [busy, setBusy] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [mode, setMode] = useState<'demo' | 'gemini'>('demo');
  const [error, setError] = useState('');
  const [formError, setFormError] = useState('');
  const [query, setQuery] = useState('');
  const [analysesArchiveFilter, setAnalysesArchiveFilter] = useState<'active' | 'archived' | 'all'>('active');
  const [analysesModeFilter, setAnalysesModeFilter] = useState<'' | 'demo' | 'gemini'>('');
  const [loading, setLoading] = useState(true);
  const [intakeView, setIntakeView] = useState<'guided' | 'form' | 'review'>('guided');
  const [intakeKey, setIntakeKey] = useState(0);
  const [modalSizingSignal, setModalSizingSignal] = useState(0);
  const [scenarios, setScenarios] = useState<ScenarioRecord[]>([]);
  const [followups, setFollowups] = useState<FollowupRecord[]>([]);
  const [extrasLoading, setExtrasLoading] = useState(false);
  const [sampleLoading, setSampleLoading] = useState<string | null>(null);
  const [downloadingKey, setDownloadingKey] = useState<string | null>(null);
  const [form, setForm] = useState<AnyObj>(() => cloneBusiness(blankBusiness));
  const [workspaceMenu, setWorkspaceMenu] = useState(false);
  const [workspacePanel, setWorkspacePanel] = useState<'details' | 'guide' | 'decisions' | null>(null);
  const [accountTab, setAccountTab] = useState<AccountTab | null>(null);
  const [chatTarget, setChatTarget] = useState<ChatTarget | null>(null);
  const [legacyStatus, setLegacyStatus] = useState<{
    eligible: boolean;
    unclaimed: { businesses: number; analyses: number; reports: number; conversations: number; total: number };
    can_revert_last_claim: boolean;
  } | null>(null);
  const [claimingLegacy, setClaimingLegacy] = useState(false);

  const menuRef = useRef<HTMLDivElement>(null);
  const avatarBtnRef = useRef<HTMLButtonElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const alertRef = useRef<HTMLDivElement>(null);
  const selectedKeyRef = useRef('');
  selectedKeyRef.current = selected ? (selected.slug ? 's:' + selected.slug : 'a:' + selected.id) : '';

  useEffect(() => {
    if (!workspaceMenu && !workspacePanel && !showForm && !accountTab) return;
    function key(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        if (workspaceMenu) {
          setWorkspaceMenu(false);
          avatarBtnRef.current?.focus();
        } else if (accountTab) {
          setAccountTab(null);
        } else if (workspacePanel) {
          setWorkspacePanel(null);
        } else if (showForm && !busy) {
          setShowForm(false);
        }
      }
    }
    function outside(e: MouseEvent) {
      if (workspaceMenu && menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setWorkspaceMenu(false);
      }
    }
    window.addEventListener('keydown', key);
    window.addEventListener('mousedown', outside);
    return () => {
      window.removeEventListener('keydown', key);
      window.removeEventListener('mousedown', outside);
    };
  }, [workspaceMenu, workspacePanel, showForm, busy, accountTab]);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [page, selected?.id, selected?.slug]);

  useEffect(() => {
    if (page !== 'Chat' && window.location.hash.startsWith('#chat')) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
  }, [page]);

  useEffect(() => {
    if (error && !showForm) {
      alertRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }, [error, showForm]);

  const pendingRequest = useRef<{ signature: string; id: string } | null>(null);
  const [sampleCatalog, setSampleCatalog] = useState<{ slug: string; name: string; industry: string; description: string }[]>([]);
  const [quickIntake, setQuickIntake] = useState(false);
  const sampleSessions = useRef<Record<string, { scenarios: ScenarioRecord[]; followups: FollowupRecord[] }>>({});

  function rememberSample(slug: string, items: Partial<{ scenarios: ScenarioRecord[]; followups: FollowupRecord[] }>) {
    const previous = sampleSessions.current[slug];
    sampleSessions.current[slug] = {
      scenarios: items.scenarios ?? previous?.scenarios ?? [],
      followups: items.followups ?? previous?.followups ?? [],
    };
  }

  async function api(path: string, init?: RequestInit) {
    const method = (init?.method || 'GET').toUpperCase();
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...((init?.headers as Record<string, string>) || {}),
    };
    if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method) && csrfTokenRef.current) {
      headers['X-CSRF-Token'] = csrfTokenRef.current;
    }
    const res = await fetch(API + path, {
      credentials: 'include',
      ...init,
      headers,
    });
    if (
      res.status === 401 &&
      !path.startsWith('/api/auth/login') &&
      !path.startsWith('/api/auth/register') &&
      !path.startsWith('/api/auth/session')
    ) {
      csrfTokenRef.current = '';
      setSessionInfo((prev) => ({ ...prev, authenticated: false, user: null, csrf_token: null, reason: 'expired' }));
      setWorkspaceMenu(false);
      setWorkspacePanel(null);
      setShowForm(false);
    }
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(extractErrorDetail(body, res.status));
    }
    return res;
  }

  async function checkSession() {
    setAuthChecking(true);
    try {
      const data: SessionInfo = await api('/api/auth/session').then((r) => r.json());
      csrfTokenRef.current = data.csrf_token || '';
      setSessionInfo(data);
    } catch {
      csrfTokenRef.current = '';
      setSessionInfo({
        authenticated: false,
        needs_setup: false,
        allow_registration: true,
        user: null,
        csrf_token: null,
        reason: null,
      });
    } finally {
      setAuthChecking(false);
    }
  }

  function handleAuthenticated(user: AuthUser, csrfToken: string) {
    csrfTokenRef.current = csrfToken;
    setSessionInfo((prev) => ({
      ...prev,
      authenticated: true,
      needs_setup: false,
      user,
      csrf_token: csrfToken,
      reason: null,
    }));
    setError('');
    setSelected(null);
    setPage('Overview');
  }

  async function signOut() {
    setWorkspaceMenu(false);
    setWorkspacePanel(null);
    try {
      await api('/api/auth/logout', { method: 'POST' });
    } catch {
      // Clear local session state even if server already expired the session.
    }
    csrfTokenRef.current = '';
    setBusinesses([]);
    setAnalyses([]);
    setSelected(null);
    setScenarios([]);
    setFollowups([]);
    setSampleCatalog([]);
    setLegacyStatus(null);
    setSessionInfo((prev) => ({ ...prev, authenticated: false, user: null, csrf_token: null, reason: null }));
  }

  async function loadLegacyStatus() {
    try {
      const status = await api('/api/account/legacy-records').then((r) => r.json());
      setLegacyStatus(status);
    } catch {
      setLegacyStatus(null);
    }
  }

  async function claimLegacyRecords() {
    if (claimingLegacy) return;
    setClaimingLegacy(true);
    setError('');
    try {
      await api('/api/account/legacy-records/claim', { method: 'POST' });
      await Promise.all([refresh(), loadLegacyStatus()]);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not claim legacy records');
    } finally {
      setClaimingLegacy(false);
    }
  }

  function openChat(target: ChatTarget | null = null) {
    setChatTarget(target);
    setSelected(null);
    setPage('Chat');
    setWorkspaceMenu(false);
  }

  async function openAnalysisFromChat(target: ChatTarget) {
    if (target.sample_slug) {
      setPage('Overview');
      await openSample(target.sample_slug);
      return;
    }
    let aid = target.analysis_id;
    if (!aid && target.report_id) {
      try {
        const reportsList = await api('/api/reports').then((r) => r.json());
        const match = reportsList.find((r: AnyObj) => r.id === target.report_id);
        aid = match?.analysis_id;
      } catch {
        aid = undefined;
      }
    }
    if (aid) {
      const local = analyses.find((a) => a.id === aid);
      if (local) {
        setPage('Analyses');
        setSelected(local);
        return;
      }
      try {
        const fetched = await api(`/api/analyses/${aid}`).then((r) => r.json());
        setPage('Analyses');
        setSelected(fetched);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Could not open analysis');
      }
    }
  }

  async function openSample(slug: string) {
    if (sampleLoading) return;
    setSampleLoading(slug);
    setError('');
    setWorkspaceMenu(false);
    try {
      const a: Analysis & { scenarios: ScenarioRecord[]; followups: FollowupRecord[] } = await api('/api/samples/' + slug).then((r) =>
        r.json(),
      );
      const session = sampleSessions.current[slug] || { scenarios: a.scenarios, followups: a.followups };
      rememberSample(slug, session);
      setScenarios(session.scenarios);
      setFollowups(session.followups);
      setSelected(a);
      setExtrasLoading(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not open sample');
    } finally {
      setSampleLoading(null);
    }
  }

  function openNewAnalysisModal() {
    const preferredMode =
      sessionInfo.user?.preferences?.default_analysis_mode === 'gemini' && health?.gemini_configured ? 'gemini' : 'demo';
    setForm(cloneBusiness(blankBusiness));
    setQuickIntake(false);
    setIntakeView('guided');
    setIntakeKey((k) => k + 1);
    setMode(preferredMode);
    setError('');
    setFormError('');
    setModalSizingSignal(0);
    setWorkspaceMenu(false);
    setShowForm(true);
  }

  function beginQuick(idea: string) {
    const target = idea.match(/\bfor\s+(.+?)(?=\s+in\s+|\s+that\b|\s+who\b|[.,;!?]|$)/i)?.[1]?.trim();
    const location = idea.match(/\bin\s+([A-Z][\p{L} .'-]*?)(?=\s+(?:that|which|with|and|who|to|for)\b|[.,;!?]|$)/u)?.[1]?.trim();
    setForm({ ...cloneBusiness(blankBusiness), idea, target_customers: target || '', location: location || '' });
    setQuickIntake(true);
    setIntakeView('guided');
    setIntakeKey((k) => k + 1);
    setMode(health?.gemini_configured ? 'gemini' : 'demo');
    setError('');
    setFormError('');
    setModalSizingSignal(0);
    setWorkspaceMenu(false);
    setShowForm(true);
  }

  async function refresh() {
    try {
      const [b, a, h] = await Promise.all([
        api('/api/businesses').then((r) => r.json()),
        api('/api/analyses').then((r) => r.json()),
        api('/api/health').then((r) => r.json()),
      ]);
      setBusinesses(b);
      setAnalyses(a);
      setHealth(h);
      setError('');
      setSelected((current) =>
        current && !current.slug ? a.find((x: Analysis) => x.id === current.id) || current : current,
      );
    } catch (e) {
      setHealth(null);
      setError(e instanceof Error ? e.message : 'Could not connect to backend');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    checkSession();
  }, []);

  useEffect(() => {
    if (!sessionInfo.authenticated) return;
    setLoading(true);
    refresh();
    loadLegacyStatus();
    api('/api/samples')
      .then((r) => r.json())
      .then(setSampleCatalog)
      .catch(() => {});
  }, [sessionInfo.authenticated]);

  useEffect(() => {
    if (!sessionInfo.authenticated) return;
    if (analyses.some((a) => a.status === 'queued' || a.status === 'running')) {
      const t = setInterval(refresh, 1800);
      return () => clearInterval(t);
    }
  }, [analyses, sessionInfo.authenticated]);

  const activeAnalyses = analyses.filter((a) => !a.archived_at);
  const completed = activeAnalyses.filter((a) => a.status === 'completed');
  const recent = activeAnalyses.slice(0, 6);
  const filtered = analyses.filter((a) => {
    if (analysesArchiveFilter === 'active' && a.archived_at) return false;
    if (analysesArchiveFilter === 'archived' && !a.archived_at) return false;
    if (analysesModeFilter && a.mode !== analysesModeFilter) return false;
    return (a.business?.name || '').toLowerCase().includes(query.toLowerCase());
  });
  const chart = useMemo(
    () =>
      completed
        .slice(0, 7)
        .reverse()
        .map((a, i) => ({
          name: `Run ${i + 1}`,
          market: a.result?.agents?.market?.score ?? null,
          risk: asArray(a.result?.agents?.risk?.risks).reduce((n: number, r: AnyObj) => n + (r.severity || 0), 0),
        })),
    [completed],
  );

  async function startAnalysis(values: AnyObj = form, analysisMode: 'demo' | 'gemini' = mode, fromModal = true) {
    if (busy) return;
    if (fromModal) {
      const validation = validateBusinessInput(values);
      if (validation.message) {
        setFormError(validation.message);
        if (validation.isSizing) setModalSizingSignal((n) => n + 1);
        return;
      }
    }
    setBusy(true);
    setError('');
    setFormError('');
    const signature = JSON.stringify({ business: values, mode: analysisMode });
    if (!pendingRequest.current || pendingRequest.current.signature !== signature) {
      pendingRequest.current = { signature, id: crypto.randomUUID() };
    }
    try {
      const res = await api('/api/analyses', {
        method: 'POST',
        body: JSON.stringify({ ...JSON.parse(signature), request_id: pendingRequest.current.id }),
      });
      const data = await res.json();
      pendingRequest.current = null;
      setShowForm(false);
      setScenarios([]);
      setFollowups([]);
      setSelected({
        id: data.id,
        business: cloneBusiness(values),
        status: data.status,
        mode: analysisMode,
        result: {},
        created_at: new Date().toISOString(),
      });
      await refresh();
    } catch (e) {
      const message = e instanceof Error ? e.message : 'Could not start analysis';
      if (fromModal) setFormError(message);
      else setError(message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (!selected) {
      setScenarios([]);
      setFollowups([]);
      setExtrasLoading(false);
      return;
    }
    if (selected.slug) return;
    if (selected.status !== 'completed') {
      setScenarios([]);
      setFollowups([]);
      setExtrasLoading(false);
      return;
    }
    let active = true;
    setScenarios([]);
    setFollowups([]);
    setExtrasLoading(true);
    Promise.all([
      api(`/api/analyses/${selected.id}/scenarios`).then((r) => r.json()),
      api(`/api/analyses/${selected.id}/followups`).then((r) => r.json()),
    ])
      .then(([s, f]) => {
        if (!active) return;
        setScenarios(s);
        setFollowups(f);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : 'Could not load saved follow-ups');
      })
      .finally(() => {
        if (active) setExtrasLoading(false);
      });
    return () => {
      active = false;
    };
  }, [selected?.id, selected?.status, selected?.slug]);

  async function askFollowup(question: string, scenario_id?: number) {
    if (selected?.slug) {
      const scenario = scenarios.find((s) => s.id === scenario_id);
      const answer = await api('/api/samples/' + selected.slug + '/followups', {
        method: 'POST',
        body: JSON.stringify({ question, business: scenario?.business_profile || null }),
      }).then((r) => r.json());
      const turn = {
        ...answer,
        id: Math.max(0, ...followups.map((t) => t.id)) + 1,
        scenario_id: scenario_id || null,
        created_at: new Date().toISOString(),
      };
      const next = [...followups, turn];
      setFollowups(next);
      rememberSample(selected.slug, { followups: next });
      return turn;
    }
    const res = await api(`/api/analyses/${selected!.id}/followups`, {
      method: 'POST',
      body: JSON.stringify({ question, scenario_id: scenario_id || null }),
    });
    const turn = await res.json();
    setFollowups((current) => [...current, turn]);
    return turn;
  }

  async function runScenario(profile: AnyObj, kind: 'what_if' | 'strategy' = 'what_if', label = '') {
    if (selected?.slug) {
      const item = await api('/api/samples/' + selected.slug + '/scenarios', {
        method: 'POST',
        body: JSON.stringify({ business: profile, kind, label }),
      }).then((r) => r.json());
      const scenario = { ...item, id: Math.max(0, ...scenarios.map((s) => s.id)) + 1, analysis_id: selected.id };
      const next = [scenario, ...scenarios];
      setScenarios(next);
      rememberSample(selected.slug, { scenarios: next });
      return scenario;
    }
    const targetKey = 'a:' + selected!.id;
    const path =
      kind === 'strategy' ? `/api/analyses/${selected!.id}/strategies` : `/api/analyses/${selected!.id}/scenarios`;
    const res = await api(path, {
      method: 'POST',
      body: JSON.stringify(kind === 'strategy' ? { label, business: profile } : { business: profile }),
    });
    const queued = await res.json();
    if (selectedKeyRef.current === targetKey) {
      setScenarios((current) => [
        {
          ...queued,
          business_profile: profile,
          changed_fields: queued.changed_fields,
          affected_agents: queued.affected_agents,
          result: {},
        },
        ...current,
      ]);
    }
    for (let n = 0; n < 90; n++) {
      await new Promise((r) => setTimeout(r, 1000));
      const scenario = await api(`/api/scenarios/${queued.id}`).then((r) => r.json());
      if (selectedKeyRef.current === targetKey) {
        setScenarios((current) => current.map((item) => (item.id === scenario.id ? scenario : item)));
      }
      if (['completed', 'failed'].includes(scenario.status)) {
        if (scenario.status === 'failed') {
          throw new Error(scenario.error || 'Scenario analysis failed');
        }
        return scenario;
      }
    }
    throw new Error('The reassessment is still running. It remains saved in the analysis history.');
  }

  async function download(a: Analysis, format: 'pdf' | 'docx') {
    const key = `${a.slug || a.id}:${format}`;
    if (downloadingKey) return;
    setDownloadingKey(key);
    setError('');
    try {
      const res = a.slug
        ? await api(`/api/samples/${a.slug}/report/${format}`, {
            method: 'POST',
            body: JSON.stringify({
              scenarios: scenarios.map((s) => ({
                business: s.business_profile,
                kind: s.kind || 'what_if',
                label: s.label || '',
              })),
            }),
          })
        : await api(`/api/analyses/${a.id}/report/${format}`);
      const url = URL.createObjectURL(await res.blob());
      const el = document.createElement('a');
      el.href = url;
      el.download = a.slug ? `${a.slug}-demo.${format}` : `business-analysis-${a.id}.${format}`;
      el.style.display = 'none';
      document.body.appendChild(el);
      el.click();
      el.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Download failed');
    } finally {
      setDownloadingKey(null);
    }
  }

  if (authChecking) {
    return (
      <div className="auth-loading">
        <LoaderCircle size={22} className="spin" />
        <span>Checking Stratwise session…</span>
      </div>
    );
  }

  if (!sessionInfo.authenticated || !sessionInfo.user) {
    return <AuthScreen session={sessionInfo} api={api} onAuthenticated={handleAuthenticated} />;
  }

  const currentUser = sessionInfo.user;
  const userInitial = (currentUser.display_name || currentUser.email || 'U').trim().charAt(0).toUpperCase();

  return (
    <div className="app-shell">
      {mobileNavOpen && <div className="sidebar-backdrop" onClick={() => setMobileNavOpen(false)} />}
      <aside className={`sidebar ${mobileNavOpen ? 'mobile-open' : ''}`}>
        <div className="brand">
          <div className="brandmark">
            <Compass size={17} />
          </div>
          <div>
            <strong>Stratwise</strong>
            <span>DECISION INTELLIGENCE</span>
          </div>
        </div>
        <div className="sidebar-search">
          <Search size={13} />
          <input
            aria-label="Filter navigation"
            placeholder="Search workspace…"
            value={navFilter}
            onChange={(e) => setNavFilter(e.target.value)}
          />
        </div>
        <nav aria-label="Main navigation">
          {navGroups.map((group) => {
            const visible = group.items.filter(([name]) =>
              !navFilter.trim() || name.toLowerCase().includes(navFilter.trim().toLowerCase()),
            );
            if (!visible.length) return null;
            return (
              <div className="nav-group" key={group.label}>
                <div className="nav-group-label">{group.label}</div>
                {visible.map(([name, Icon]) => (
                  <button
                    type="button"
                    className={`nav-item ${page === name ? 'active' : ''}`}
                    key={name}
                    title={name}
                    aria-label={name}
                    onClick={() => {
                      setWorkspaceMenu(false);
                      setMobileNavOpen(false);
                      setPage(name);
                      setSelected(null);
                      setChatTarget(null);
                    }}
                  >
                    <Icon size={15} />
                    {name}
                    {name === 'Analyses' && analyses.length > 0 && <span className="nav-count">{analyses.length}</span>}
                    {name === 'Businesses' && businesses.length > 0 && <span className="nav-count">{businesses.length}</span>}
                    {name === 'Chat' && <span className="nav-ai-badge">AI</span>}
                  </button>
                ))}
              </div>
            );
          })}
        </nav>
        <div className="side-bottom">
          <button
            type="button"
            className="side-help"
            onClick={() => {
              setWorkspaceMenu(false);
              setWorkspacePanel('guide');
            }}
          >
            <CircleHelp size={17} />
            <div>
              <b>Need a hand?</b>
              <small>See setup & API guide</small>
            </div>
            <ChevronDown size={14} />
          </button>
          <button
            type="button"
            className="profile"
            aria-haspopup="dialog"
            onClick={() => {
              setWorkspaceMenu(false);
              setAccountTab('profile');
            }}
          >
            <div className="avatar">{userInitial}</div>
            <div>
              <b>{currentUser.display_name}</b>
              <small>{currentUser.email}</small>
            </div>
            <Menu size={17} />
          </button>
        </div>
      </aside>
      <main className="main">
        {page !== 'Chat' && (
          <header className="topbar">
          <div className="crumb">
            <button
              type="button"
              className="mobile-menu-trigger"
              aria-label="Toggle navigation menu"
              onClick={() => setMobileNavOpen((v) => !v)}
            >
              <Menu size={16} />
            </button>
            <span>Workspace</span>
            <span>/</span>
            <b>{selected ? selected.business?.name : page}</b>
          </div>
          <div className="top-actions">
            <div className={`connection ${health ? 'connected' : ''}`}>
              <span />
              {health ? 'Backend connected' : loading ? 'Connecting…' : 'Backend offline'}
            </div>
            <button
              type="button"
              className="icon-button"
              title="Search analyses"
              aria-label="Search analyses"
              onClick={() => {
                setWorkspaceMenu(false);
                setPage('Analyses');
                setSelected(null);
                setTimeout(() => searchInputRef.current?.focus(), 0);
              }}
            >
              <Search size={18} />
            </button>
            <div className="workspace-menu-wrap" ref={menuRef}>
              <button
                ref={avatarBtnRef}
                type="button"
                className="top-avatar"
                aria-label="Account menu"
                aria-haspopup="menu"
                aria-expanded={workspaceMenu}
                onClick={() => setWorkspaceMenu((open) => !open)}
              >
                {userInitial}
              </button>
              {workspaceMenu && (
                <div className="workspace-menu" role="menu" aria-label="Account menu">
                  <b>{currentUser.display_name}</b>
                  <small className="workspace-menu-status">{currentUser.email}</small>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setWorkspaceMenu(false);
                      setAccountTab('profile');
                    }}
                  >
                    My Profile
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setWorkspaceMenu(false);
                      setAccountTab('settings');
                    }}
                  >
                    Account Settings
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setWorkspaceMenu(false);
                      setAccountTab('password');
                    }}
                  >
                    Change Password
                  </button>
                  <button type="button" role="menuitem" onClick={signOut}>
                    Sign Out
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
        )}
        <div className={page === 'Chat' ? 'content chat-content' : 'content'}>
          {workspacePanel && (
            <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && setWorkspacePanel(null)}>
              <section
                className="modal workspace-dialog"
                role="dialog"
                aria-modal="true"
                aria-label={
                  workspacePanel === 'details'
                    ? 'Workspace details'
                    : workspacePanel === 'decisions'
                      ? 'How decisions work'
                      : 'Setup guide'
                }
              >
                <div className="modal-head">
                  <h2>
                    {workspacePanel === 'details'
                      ? 'Workspace details'
                      : workspacePanel === 'decisions'
                        ? 'How decisions work'
                        : 'Setup & API guide'}
                  </h2>
                  <button type="button" className="icon-button" aria-label="Close" onClick={() => setWorkspacePanel(null)}>
                    <X size={18} />
                  </button>
                </div>
                {workspacePanel === 'details' ? (
                  <>
                    <p>
                      <b>{currentUser.display_name}</b> · {currentUser.email}
                    </p>
                    <p>
                      Signed in to your Stratwise workspace. Analysis records are stored by the configured backend.
                    </p>
                    <button
                      type="button"
                      className="outline"
                      onClick={() => {
                        setWorkspacePanel(null);
                        setSelected(null);
                        setPage('Analyses');
                      }}
                    >
                      View analysis history
                    </button>
                  </>
                ) : workspacePanel === 'decisions' ? (
                  <>
                    <p>
                      The intake agent records the business profile. Market, competitor, technology, finance and risk
                      specialists assess it in parallel. Strategy combines their findings into a recommendation.
                    </p>
                    <p>
                      Review the evidence and assumptions before acting. Demo findings are illustrative. A
                      recommendation is decision support, not a guarantee.
                    </p>
                    <button type="button" className="outline" onClick={() => setWorkspacePanel(null)}>
                      Close explanation
                    </button>
                  </>
                ) : (
                  <>
                    <p>Start the FastAPI backend and Vite frontend using the commands in README.md.</p>
                    <p>
                      Open a sample from Overview to explore offline. For live analysis, configure the backend
                      environment and restart the server.
                    </p>
                    <p>Use the backend’s /docs page for interactive API documentation.</p>
                    <button type="button" className="outline" onClick={() => setWorkspacePanel(null)}>
                      Close guide
                    </button>
                  </>
                )}
              </section>
            </div>
          )}
          {error && (
            <div className="alert" role="alert" ref={alertRef}>
              <span>{error}</span>
              <button type="button" className="outline" onClick={() => refresh()}>
                Refresh workspace
              </button>
              <button type="button" onClick={() => setError('')} aria-label="Dismiss">
                <X size={16} />
              </button>
            </div>
          )}
          {legacyStatus?.eligible && legacyStatus.unclaimed.total > 0 && !selected && (
            <div className="legacy-banner" role="status">
              <span>
                <b>Pre-authentication records preserved:</b> {legacyStatus.unclaimed.analyses} analyses and{' '}
                {legacyStatus.unclaimed.businesses} businesses have no assigned owner and remain hidden until claimed.
              </span>
              <button type="button" className="outline" disabled={claimingLegacy} onClick={claimLegacyRecords}>
                {claimingLegacy ? <LoaderCircle size={14} className="spin" /> : null} Claim legacy records
              </button>
            </div>
          )}
          {selected ? (
            <AnalysisView
              key={selected.slug ? 'sample:' + selected.slug : 'analysis:' + selected.id}
              a={selected}
              backLabel={page}
              busy={busy}
              downloadingKey={downloadingKey}
              onBack={() => setSelected(null)}
              onRefreshStatus={refresh}
              onEdit={() => {
                setForm(cloneBusiness(selected.business));
                setMode(selected.mode === 'gemini' ? 'gemini' : 'demo');
                setQuickIntake(false);
                setIntakeView('review');
                setIntakeKey((k) => k + 1);
                setError('');
                setFormError('');
                setModalSizingSignal(0);
                setShowForm(true);
              }}
              onRetry={() => startAnalysis(selected.business, selected.mode === 'gemini' ? 'gemini' : 'demo', false)}
              onDownload={download}
              onChat={(item) => openChat(item.slug ? { sample_slug: item.slug } : { analysis_id: item.id })}
              tavilyConfigured={Boolean(health?.tavily_configured)}
              api={api}
              onRefreshScenarios={() => {
                if (selected && !selected.slug) {
                  api(`/api/analyses/${selected.id}/scenarios`)
                    .then((r) => r.json())
                    .then(setScenarios)
                    .catch(() => {});
                }
              }}
              scenarios={scenarios}
              followups={followups}
              extrasLoading={extrasLoading}
              onAsk={askFollowup}
              onScenario={runScenario}
            />
          ) : page === 'Overview' ? (
            <OverviewPage
              api={api}
              analyses={analyses}
              chart={chart}
              sampleCatalog={sampleCatalog}
              sampleLoading={sampleLoading}
              onOpenSample={openSample}
              onQuickIdea={beginQuick}
              onNewAnalysis={openNewAnalysisModal}
              onOpenAnalysis={(a) => setSelected(a as Analysis)}
              onNavigate={(dest) => { setSelected(null); setPage(dest); }}
              onOpenDecisions={() => setWorkspacePanel('decisions')}
            />
          ) : page === 'Businesses' ? (
            <BusinessesPage
              api={api}
              onNewAnalysis={(prefill) => {
                if (prefill) {
                  setForm(cloneBusiness(prefill));
                  setQuickIntake(false);
                  setIntakeView('review');
                  setIntakeKey((k) => k + 1);
                  setMode(health?.gemini_configured ? 'gemini' : 'demo');
                  setError('');
                  setFormError('');
                  setShowForm(true);
                } else {
                  openNewAnalysisModal();
                }
              }}
              onOpenMarketWatch={(bid) => { setMarketBizId(bid); setSelected(null); setPage('Market Watch'); }}
              onOpenAnalysis={(aid) => openAnalysisFromChat({ analysis_id: aid })}
              onOpenChat={(target) => openChat(target)}
              onNavigate={(dest) => { setSelected(null); setPage(dest); }}
              onDataChanged={refresh}
            />
          ) : page === 'Market Watch' ? (
            <MarketWatchPage
              api={api}
              businesses={businesses}
              initialBusinessId={marketBizId}
              tavilyConfigured={Boolean(health?.tavily_configured)}
              onNavigate={(dest) => { setSelected(null); setPage(dest); }}
            />
          ) : page === 'Insights' ? (
            <InsightsPage api={api} businesses={businesses} />
          ) : page === 'Network' ? (
            <NetworkPage api={api} businesses={businesses} />
          ) : page === 'Performance' ? (
            <PerformancePage api={api} businesses={businesses} />
          ) : page === 'Revenue' ? (
            <RevenuePage api={api} businesses={businesses} />
          ) : page === 'Pipeline' ? (
            <PipelinePage api={api} businesses={businesses} />
          ) : page === 'Action Center' ? (
            <ActionCenterPage api={api} businesses={businesses} />
          ) : page === 'Assets' ? (
            <AssetsPage api={api} businesses={businesses} />
          ) : page === 'Security' ? (
            <SecurityPage api={api} />
          ) : page === 'Analyses' ? (
            <section className="list-page">
              <div className="page-intro">
                <div>
                  <div className="eyebrow muted">WORKSPACE / HISTORY</div>
                  <h1>Business analyses</h1>
                  <p>Review decisions, track agent runs and reopen completed work.</p>
                </div>
                <button type="button" className="primary" onClick={openNewAnalysisModal}>
                  <Plus size={17} /> New analysis
                </button>
              </div>
              <div className="panel table-panel">
                <div className="table-toolbar">
                  <div className="searchbox">
                    <Search size={16} />
                    <input
                      ref={searchInputRef}
                      aria-label="Search businesses"
                      placeholder="Search businesses..."
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                    />
                    {query && (
                      <button
                        type="button"
                        className="search-clear"
                        aria-label="Clear search"
                        onClick={() => setQuery('')}
                      >
                        <X size={14} />
                      </button>
                    )}
                  </div>
                  <div className="analyses-filters">
                    <select
                      aria-label="Filter analyses by source"
                      value={analysesModeFilter}
                      onChange={(e) => setAnalysesModeFilter(e.target.value as '' | 'demo' | 'gemini')}
                    >
                      <option value="">All sources</option>
                      <option value="gemini">Live Gemini</option>
                      <option value="demo">Demo mode</option>
                    </select>
                    <select
                      aria-label="Filter analyses by archive state"
                      value={analysesArchiveFilter}
                      onChange={(e) => setAnalysesArchiveFilter(e.target.value as 'active' | 'archived' | 'all')}
                    >
                      <option value="active">Active</option>
                      <option value="archived">Archived</option>
                      <option value="all">All</option>
                    </select>
                    <span>{filtered.length} records</span>
                  </div>
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>BUSINESS</th>
                        <th>INDUSTRY</th>
                        <th>DATE</th>
                        <th>MODE</th>
                        <th>DECISION</th>
                        <th>STATUS</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {filtered.map((a) => (
                        <tr key={a.id} onClick={() => setSelected(a)}>
                          <td>
                            <b>{a.business?.name}</b>
                            <small>{a.business?.location || 'Location not specified'}</small>
                          </td>
                          <td>{a.business?.industry || '—'}</td>
                          <td>{new Date(a.created_at).toLocaleDateString()}</td>
                          <td>
                            <span className="mode-chip">{a.mode}</span>
                          </td>
                          <td>
                            {a.result?.decision?.decision ? (
                              <span className={`decision-tag ${decisionColor(a.result.decision.decision)}`}>
                                {a.result.decision.decision}
                              </span>
                            ) : (
                              '—'
                            )}
                          </td>
                          <td>
                            <Status status={a.status} />
                          </td>
                          <td>
                            <button
                              type="button"
                              className="icon-button"
                              aria-label={`Open ${a.business?.name} analysis`}
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelected(a);
                              }}
                            >
                              <ArrowRight size={16} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!filtered.length && (
                    <Empty
                      icon={BriefcaseBusiness}
                      text={
                        query.trim()
                          ? `No analyses match "${query.trim()}". Clear the search to view all records.`
                          : 'No matching analyses. Try a sample analysis to get started.'
                      }
                    />
                  )}
                </div>
              </div>
            </section>
          ) : page === 'Chat' ? (
            <ChatWorkspace
              api={api}
              target={chatTarget}
              geminiConfigured={Boolean(health?.gemini_configured)}
              onOpenAnalysis={openAnalysisFromChat}
              onClearTarget={() => setChatTarget(null)}
            />
          ) : (
            <ReportsPage
              api={api}
              downloadingKey={downloadingKey}
              sampleLoading={sampleLoading}
              onViewAnalysis={(item) => setSelected(item)}
              onChat={(analysisId) => openChat({ analysis_id: analysisId })}
              onDownload={download}
              onOpenSample={openSample}
              onDataChanged={refresh}
            />
          )}
        </div>
      </main>
      {accountTab && (
        <AccountModal
          tab={accountTab}
          user={currentUser}
          geminiConfigured={Boolean(health?.gemini_configured)}
          canRevertLegacy={Boolean(legacyStatus?.can_revert_last_claim)}
          api={api}
          onTabChange={setAccountTab}
          onUserUpdated={(updated) => setSessionInfo((prev) => ({ ...prev, user: updated }))}
          onLegacyChanged={() => {
            refresh();
            loadLegacyStatus();
          }}
          onClose={() => setAccountTab(null)}
        />
      )}
      {showForm && (
        <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && !busy && setShowForm(false)}>
          <div className="modal" role="dialog" aria-modal="true" aria-label="New business review">
            <div className="modal-head">
              <div>
                <div className="eyebrow muted">NEW BUSINESS REVIEW</div>
                <h2>Tell us about the idea</h2>
                <div className="intake-switch">
                  <button
                    type="button"
                    className={intakeView === 'guided' ? 'active' : ''}
                    onClick={() => setIntakeView('guided')}
                  >
                    Guided intake
                  </button>
                  <button
                    type="button"
                    className={intakeView !== 'guided' ? 'active' : ''}
                    onClick={() => setIntakeView('form')}
                  >
                    Use form
                  </button>
                </div>
              </div>
              <button
                type="button"
                className="icon-button"
                aria-label="Close"
                disabled={busy}
                onClick={() => setShowForm(false)}
              >
                <X size={18} />
              </button>
            </div>
            {intakeView !== 'form' && (
              <GuidedIntake
                key={intakeKey}
                initial={form}
                quick={quickIntake}
                inReview={intakeView === 'review'}
                onDone={(values) => {
                  setForm(values);
                  setIntakeView('review');
                }}
              />
            )}
            {intakeView === 'review' && (
              <div className="intake-review">
                <b>Review your business profile</b>
                <span>Check or edit the captured details before launching the seven-agent analysis.</span>
              </div>
            )}
            {intakeView !== 'guided' && (
              <form
                noValidate
                onSubmit={(e) => {
                  e.preventDefault();
                  startAnalysis();
                }}
              >
                {formError && (
                  <p className="field-error" role="alert">
                    {formError}
                  </p>
                )}
                <div className="form-grid">
                  <label className="wide">
                    Load a demo scenario
                    <select
                      value={samples.findIndex((s) => s.name === form.name)}
                      onChange={(e) => {
                        setFormError('');
                        const chosen = samples[Number(e.target.value)];
                        if (chosen) setForm(cloneBusiness(chosen));
                        else setForm(cloneBusiness(blankBusiness));
                      }}
                    >
                      <option value="-1">Custom business idea</option>
                      {samples.map((s, i) => (
                        <option value={i} key={s.name}>
                          {s.name} — {s.industry}
                        </option>
                      ))}
                    </select>
                  </label>
                  {[
                    ['name', 'Business name'],
                    ['industry', 'Industry'],
                    ['location', 'Location'],
                    ['target_customers', 'Target customers'],
                    ['timeline', 'Expected timeline'],
                  ].map(([key, label]) => (
                    <label key={key}>
                      {label}
                      <input
                        required={key === 'name'}
                        minLength={key === 'name' ? 2 : undefined}
                        value={form[key] || ''}
                        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                      />
                    </label>
                  ))}
                  <label>
                    Startup budget (INR)
                    <input
                      type="number"
                      min="0"
                      value={form.startup_budget ?? ''}
                      onChange={(e) =>
                        setForm({ ...form, startup_budget: e.target.value === '' ? null : Number(e.target.value) })
                      }
                    />
                  </label>
                  <div className="financial-input-intro">
                    <b>Optional inputs for deterministic financial analysis</b>
                    <small>
                      Enter your own pricing, demand and cost assumptions. Leave any unknown value blank; no values will
                      be invented.
                    </small>
                  </div>
                  <MarketSizingFields
                    value={form.market_sizing}
                    openSignal={modalSizingSignal}
                    onChange={(market_sizing) => setForm({ ...form, market_sizing })}
                  />
                  {financialFields.map(([key, label]) => (
                    <label key={key}>
                      {label}
                      <input
                        type="number"
                        min="0"
                        step="any"
                        value={form.assumptions?.[key] ?? ''}
                        onChange={(e) =>
                          setForm({
                            ...form,
                            assumptions: {
                              ...(form.assumptions || {}),
                              [key]: e.target.value === '' ? null : Number(e.target.value),
                            },
                          })
                        }
                      />
                    </label>
                  ))}
                  <label>
                    Sales channel
                    <input
                      value={form.assumptions?.sales_channel || ''}
                      onChange={(e) =>
                        setForm({
                          ...form,
                          assumptions: { ...(form.assumptions || {}), sales_channel: e.target.value },
                        })
                      }
                      placeholder="Online, retail, subscription…"
                    />
                  </label>
                  <label>
                    Operating / delivery model
                    <input
                      value={form.assumptions?.operating_model || ''}
                      onChange={(e) =>
                        setForm({
                          ...form,
                          assumptions: { ...(form.assumptions || {}), operating_model: e.target.value },
                        })
                      }
                      placeholder="Direct, partner, storefront…"
                    />
                  </label>
                  <details className="market-editor wide">
                    <summary>
                      Startup capital breakdown <small>Optional</small>
                    </summary>
                    <p>Itemize pre-launch capex and reserves to separate launch outflows from monthly runway.</p>
                    <div className="form-grid">
                      {capitalFields.map(([key, label]) => (
                        <label key={key}>
                          {label}
                          <input
                            type="number"
                            min="0"
                            step="any"
                            value={form.assumptions?.[key] ?? ''}
                            onChange={(e) =>
                              setForm({
                                ...form,
                                assumptions: {
                                  ...(form.assumptions || {}),
                                  [key]: e.target.value === '' ? null : Number(e.target.value),
                                },
                              })
                            }
                          />
                        </label>
                      ))}
                    </div>
                  </details>
                  <label className="wide">
                    Business idea
                    <textarea
                      required
                      minLength={12}
                      rows={3}
                      value={form.idea || ''}
                      onChange={(e) => setForm({ ...form, idea: e.target.value })}
                    />
                  </label>
                  <label className="wide">
                    Objectives & context
                    <textarea
                      rows={2}
                      value={form.objectives || ''}
                      onChange={(e) => setForm({ ...form, objectives: e.target.value })}
                    />
                  </label>
                  <label className="wide">
                    Available resources & context
                    <textarea
                      rows={2}
                      value={form.context || ''}
                      onChange={(e) => setForm({ ...form, context: e.target.value })}
                    />
                  </label>
                </div>
                <div className="mode-select">
                  <div>
                    <b>Analysis mode</b>
                    <small>
                      {mode === 'demo'
                        ? 'Deterministic sample insights; no credentials needed.'
                        : 'Gemini API; key stays on the backend.'}
                    </small>
                  </div>
                  <select value={mode} onChange={(e) => setMode(e.target.value as 'demo' | 'gemini')}>
                    <option value="demo">Demo mode</option>
                    <option value="gemini" disabled={!health?.gemini_configured}>
                      Gemini{!health?.gemini_configured ? ' (server key required)' : ''}
                    </option>
                  </select>
                </div>
                {formError && (
                  <p className="field-error" role="alert">
                    {formError}
                  </p>
                )}
                <div className="modal-actions">
                  <button type="button" className="outline" disabled={busy} onClick={() => setShowForm(false)}>
                    Cancel
                  </button>
                  <button type="submit" className="primary" disabled={busy}>
                    {busy ? (
                      <>
                        <LoaderCircle size={16} className="spin" /> Running agents
                      </>
                    ) : (
                      <>
                        <Sparkles size={16} /> Start analysis
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function GuidedIntake({
  initial,
  onDone,
  quick = false,
  inReview = false,
}: {
  initial: AnyObj;
  onDone: (v: AnyObj) => void;
  quick?: boolean;
  inReview?: boolean;
}) {
  const allQuestions: [string, string, string][] = [
    ['idea', 'Describe the product or service and the problem it solves.', 'Business idea'],
    ['name', 'What name should we use for this business?', 'Business or working name'],
    ['industry', 'What type of business is it, and which industry does it serve?', 'Business type and industry'],
    ['target_customers', 'Who are the first customers you want to serve?', 'Target customers'],
    ['startup_budget', 'What approximate startup budget is available? You can answer “not sure”.', 'INR amount or not sure'],
    ['location', 'Where will the business operate or which market will it serve?', 'City, region or online market'],
    ['objectives', 'What would you like the business to achieve first?', 'Initial objective'],
    ['context', 'What resources are already available (team, equipment, suppliers or partners)?', 'Resources or not sure'],
  ];
  const questions = quick
    ? allQuestions.filter((q) => ['name', 'target_customers', 'location'].includes(q[0]))
    : allQuestions;
  const [profile, setProfile] = useState<AnyObj>(initial);
  const [done, setDone] = useState<string[]>([]);
  const [messages, setMessages] = useState<{ role: string; text: string }[]>([]);
  const [answer, setAnswer] = useState('');
  const [error, setError] = useState('');
  const current = questions.find((q) => !done.includes(q[0]) && !String(profile[q[0]] ?? '').trim());

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!current) return;
    const value = answer.trim();
    if (!value) {
      setError('Add a response, or enter “Not sure” to continue.');
      return;
    }
    let parsed: any = value;
    if (current[0] === 'startup_budget' && /^(not sure|unknown|n\/a|none)$/i.test(value)) parsed = null;
    if (current[0] === 'idea' && value.length < 12) {
      setError('Please describe the idea in at least 12 characters.');
      return;
    }
    if (current[0] === 'name' && value.length < 2) {
      setError('Please enter a business name of at least 2 characters.');
      return;
    }
    if (current[0] === 'startup_budget' && !/^(not sure|unknown|n\/a|none)$/i.test(value)) {
      const amount = value.replace(/^INR\s*/i, '').replace(/[₹,\s]/g, '');
      const n = Number(amount);
      if (!/^\d+(?:\.\d+)?$/.test(amount) || !Number.isFinite(n) || n < 0) {
        setError('Enter a non-negative INR amount or “not sure”.');
        return;
      }
      parsed = n;
    }
    const next = { ...profile, [current[0]]: parsed };
    const transcript = [...messages, { role: 'assistant', text: current[1] }, { role: 'user', text: value }];
    const nextDone = [...done, current[0]];
    setProfile(next);
    setMessages(transcript);
    setDone(nextDone);
    setAnswer('');
    setError('');
    if (!questions.some((q) => !nextDone.includes(q[0]) && !String(next[q[0]] ?? '').trim())) {
      onDone(next);
    }
  }

  return (
    <div className="guided-intake">
      <div className="intake-intro">
        <b>Business intake conversation</b>
        <span>
          A focused set of questions builds the profile the seven agents will review. You can edit every answer before
          analysis.
        </span>
      </div>
      <div className="conversation-log" aria-live="polite">
        {messages.length ? (
          messages.map((m, i) => (
            <div className={`intake-message ${m.role}`} key={i}>
              <small>{m.role === 'assistant' ? 'STRATWISE INTAKE' : 'YOU'}</small>
              <p>{m.text}</p>
            </div>
          ))
        ) : (
          <div className="intake-message assistant">
            <small>STRATWISE INTAKE</small>
            <p>{current?.[1] || 'Review your business profile.'}</p>
          </div>
        )}
        {!current && !inReview && (
          <div className="intake-message assistant">
            <small>PROFILE READY</small>
            <p>Review the captured business details and edit anything that needs correction.</p>
            <button type="button" className="outline" onClick={() => onDone(profile)}>
              Review business profile
            </button>
          </div>
        )}
      </div>
      {current && (
        <form className="intake-reply" onSubmit={submit}>
          <label htmlFor="intake-answer">{current[1]}</label>
          <textarea
            id="intake-answer"
            rows={2}
            placeholder={current[2]}
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
          />
          {error && (
            <small className="field-error" role="alert">
              {error}
            </small>
          )}
          <div>
            <small>Question {done.length + 1} of {questions.length} · “Not sure” is an acceptable answer where applicable.</small>
            <button type="submit" className="primary">
              <ArrowRight size={15} /> Save answer
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

function Metric({
  icon: Icon,
  label,
  value,
  detail,
  decision,
}: {
  icon: any;
  label: string;
  value: any;
  detail: string;
  decision?: boolean;
}) {
  return (
    <div className="metric-card">
      <div className="metric-top">
        <span className="metric-icon">
          <Icon size={17} />
        </span>
        <span>{label}</span>
      </div>
      <strong className={decision ? `metric-decision ${decisionColor(value)}` : ''}>{value}</strong>
      <small>{detail}</small>
    </div>
  );
}

function Status({ status }: { status: string }) {
  return (
    <span className={`status ${status}`}>
      <i />
      {status}
    </span>
  );
}

function Empty({ icon: Icon, text }: { icon: any; text: string }) {
  return (
    <div className="empty-state">
      <span>
        <Icon size={21} />
      </span>
      <p>{text}</p>
    </div>
  );
}

function AnalysisView({
  a,
  backLabel,
  busy,
  downloadingKey,
  tavilyConfigured,
  api,
  onBack,
  onRefreshStatus,
  onRetry,
  onEdit,
  onDownload,
  onChat,
  onRefreshScenarios,
  scenarios,
  followups,
  extrasLoading,
  onAsk,
  onScenario,
}: {
  a: Analysis;
  backLabel: string;
  busy: boolean;
  downloadingKey: string | null;
  tavilyConfigured: boolean;
  api: (path: string, init?: RequestInit) => Promise<Response>;
  onBack: () => void;
  onRefreshStatus: () => void;
  onRetry: () => void;
  onEdit: () => void;
  onDownload: (a: Analysis, f: 'pdf' | 'docx') => void;
  onChat: (a: Analysis) => void;
  onRefreshScenarios: () => void;
  scenarios: ScenarioRecord[];
  followups: FollowupRecord[];
  extrasLoading: boolean;
  onAsk: (q: string, s?: number) => Promise<any>;
  onScenario: (profile: AnyObj, kind: 'what_if' | 'strategy', label?: string) => Promise<any>;
}) {
  const r = a.result || {};
  const agents = r.agents || {};
  const decision = r.decision || {};
  const keyPrefix = a.slug || String(a.id);
  const docxBusy = downloadingKey === `${keyPrefix}:docx`;
  const pdfBusy = downloadingKey === `${keyPrefix}:pdf`;

  return (
    <section className="detail-page">
      <button type="button" className="back-link" onClick={onBack}>
        ← Back to {backLabel}
      </button>
      <div className="detail-head">
        <div>
          <div className="eyebrow muted">
            {a.slug
              ? 'DEMO DATA · SAMPLE ANALYSIS'
              : a.mode === 'gemini'
                ? `GEMINI ANALYSIS · ${
                    ['market', 'competitor'].some((k) => a.result?.agents?.[k]?.sources?.length)
                      ? 'TAVILY SOURCES'
                      : 'NO RETRIEVED SOURCES'
                  }`
                : 'DEMO DATA · DEMO MODE'}
          </div>
          <h1>{a.business?.name}</h1>
          <p>
            {a.business?.industry} · {a.business?.location} · {new Date(a.created_at).toLocaleString()}
          </p>
          {a.slug && (
            <small className="subtle-note">
              Sample changes stay in this browser session. Original sample data remains unchanged.
            </small>
          )}
        </div>
        {a.status === 'completed' && (
          <div className="download-actions">
            <button type="button" className="outline" onClick={() => onChat(a)}>
              <MessageSquare size={16} /> Chat about this report
            </button>
            <button
              type="button"
              className="outline"
              disabled={Boolean(downloadingKey)}
              onClick={() => onDownload(a, 'docx')}
            >
              {docxBusy ? <LoaderCircle size={16} className="spin" /> : <FileText size={16} />} DOCX
            </button>
            <button
              type="button"
              className="primary"
              disabled={Boolean(downloadingKey)}
              onClick={() => onDownload(a, 'pdf')}
            >
              {pdfBusy ? <LoaderCircle size={16} className="spin" /> : <ArrowDownToLine size={16} />} PDF report
            </button>
          </div>
        )}
      </div>
      {a.status !== 'completed' ? (
        <div className="panel progress-panel">
          {a.status === 'failed' ? <ShieldAlert size={26} /> : <LoaderCircle className="spin" />}
          <h2>{a.status === 'failed' ? 'Analysis failed' : 'Agents are working'}</h2>
          <p>{a.error || 'Workflow status reflects actual agent execution. Demo runs finish in ~2s; live Gemini + Tavily runs typically take 15–45s.'}</p>
          {a.status !== 'failed' && (
            <div className="download-actions">
              <button type="button" className="outline" onClick={onRefreshStatus}>
                Refresh status
              </button>
            </div>
          )}
          {a.status === 'failed' && (
            <div className="download-actions">
              <button type="button" className="outline" disabled={busy} onClick={onEdit}>
                Edit saved inputs
              </button>
              <button type="button" className="primary" disabled={busy} onClick={onRetry}>
                {busy ? (
                  <>
                    <LoaderCircle size={15} className="spin" /> Retrying
                  </>
                ) : (
                  <>
                    Retry as a new analysis <ArrowRight size={15} />
                  </>
                )}
              </button>
            </div>
          )}
          <AgentList agents={agents} statuses={r.agent_status || {}} />
        </div>
      ) : (
        <>
          <div className="decision-banner">
            <div className="decision-emblem">
              <Compass size={24} />
            </div>
            <div>
              <span>FINAL DECISION</span>
              <h2>{decision.decision}</h2>
              <p>{decision.disclaimer}</p>
            </div>
            <div className="decision-score">
              <small>{agents.market?.score != null ? 'MARKET SIGNAL' : 'SIGNAL STATUS'}</small>
              {agents.market?.score != null ? (
                <b>
                  {agents.market.score}
                  <i>/100</i>
                </b>
              ) : (
                <b style={{ fontSize: 16, letterSpacing: '0.02em' }}>
                  {a.mode === 'demo' || a.slug ? 'DEMO' : 'N/A'}
                  <i style={{ display: 'block', fontSize: 10, fontWeight: 500, marginLeft: 0 }}>
                    {a.mode === 'demo' || a.slug ? 'Hypothesis · Unscored' : 'Score unavailable'}
                  </i>
                </b>
              )}
            </div>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, margin: '8px 0 4px', alignItems: 'center' }} aria-label="Evidence provenance legend">
            <small style={{ color: '#616a74', fontWeight: 600, marginRight: 4 }}>DATA STATES:</small>
            <span className="status completed" style={{ fontSize: 11 }}>Calculated</span>
            <span className="status completed" style={{ fontSize: 11, background: '#eef4ff', color: '#1d4ed8' }}>Research-backed</span>
            <span className="status queued" style={{ fontSize: 11, background: '#fff7e6', color: '#9a5b00' }}>Demo hypothesis</span>
            <span className="status queued" style={{ fontSize: 11 }}>Not available</span>
          </div>
          <nav className="section-jump-bar" aria-label="Analysis sections">
            <a href="#sec-sizing">Market Sizing</a>
            <a href="#sec-finance">Finance &amp; Runway</a>
            <a href="#sec-evidence">Evidence</a>
            <a href="#sec-agents">7 Agents</a>
            <a href="#sec-roadmap">Roadmap</a>
            <a href="#sec-tracking">Tracking</a>
            <a href="#sec-review">Scenarios &amp; Q&amp;A</a>
          </nav>
          <div className="detail-grid">
            <div className="panel business-card">
              <h3>Business profile</h3>
              <p>{a.business?.idea}</p>
              <div className="profile-pairs">
                <span>Target customer</span>
                <b>{a.business?.target_customers || 'Not specified'}</b>
                <span>Startup budget</span>
                <b>{money(a.business?.startup_budget)}</b>
                <span>Objectives</span>
                <b>{a.business?.objectives || 'Not specified'}</b>
              </div>
            </div>
            <div className="panel rationale-card">
              <h3>Decision rationale</h3>
              {asArray(decision.rationale).map((x: string, i: number) => (
                <div className="rationale" key={i}>
                  <span>{String(i + 1).padStart(2, '0')}</span>
                  <p>{x}</p>
                </div>
              ))}
              {decision.decision_drivers && (
                <div className="decision-drivers">
                  <small>TRACEABLE DRIVERS</small>
                  <p><b>Financial:</b> {decision.decision_drivers.financial_basis}</p>
                  <p><b>Sensitivity:</b> {decision.decision_drivers.most_sensitive_lever}</p>
                  <p><b>Risk &amp; Evidence:</b> {decision.decision_drivers.risk_basis} {decision.decision_drivers.evidence_basis}</p>
                </div>
              )}
            </div>
          </div>
          <div id="sec-sizing">
            <MarketSizingPanel sizing={agents.market?.market_sizing} sample={a.mode === 'sample'} />
          </div>
          <div id="sec-finance">
            <FinancialPanel
              finance={agents.finance || {}}
              business={a.business}
              sample={a.mode === 'sample'}
              onSaveSensitivityScenario={
                a.status === 'completed'
                  ? async (revisedProfile, label) => {
                      await onScenario(revisedProfile, 'what_if', label);
                    }
                  : undefined
              }
            />
          </div>
          <div id="sec-evidence">
            <EvidencePanel market={agents.market || {}} competitor={agents.competitor || {}} />
          </div>
          {(() => {
            const stMap = r.agent_status || {};
            const vals = agentMeta.map(([k]) => stMap[k] || (agents[k] ? 'completed' : 'queued'));
            const doneCount = vals.filter((s) => s === 'completed' || s === 'reused').length;
            const failCount = vals.filter((s) => s === 'failed').length;
            const badgeText = failCount > 0 ? `${doneCount}/7 ok · ${failCount} failed` : `${doneCount}/7 completed`;
            return (
              <div className="section-heading agent-heading" id="sec-agents">
                <div>
                  <div className="eyebrow muted">WORKFLOW OUTPUTS · LANGGRAPH 7-AGENT PIPELINE</div>
                  <h2>Seven specialist agents</h2>
                </div>
                <span className={`status ${failCount > 0 ? 'failed' : 'completed'}`}>
                  <i /> {badgeText}
                </span>
              </div>
            );
          })()}
          <AgentList agents={agents} statuses={r.agent_status || {}} mode={a.mode} errors={r.errors || []} />
          <div className="panel strategy-panel">
            <div className="panel-head">
              <div>
                <div className="eyebrow muted">SYNTHESIS</div>
                <h3>Strategic priorities</h3>
              </div>
              <span className={'decision-tag ' + decisionColor(decision.decision || '')}>{decision.decision}</span>
            </div>
            <div className="priority-grid">
              {asArray(decision.priorities).map((x: string, i: number) => (
                <div key={i}>
                  <span>0{i + 1}</span>
                  <b>{x}</b>
                </div>
              ))}
            </div>
            {decision.swot && typeof decision.swot === 'object' && (
              <div className="swot-grid">
                {Object.entries(decision.swot).map(([k, v]) => {
                  const items = asArray(v);
                  return (
                    <div key={k}>
                      <small>{k.toUpperCase()}</small>
                      {items.length ? (
                        items.map((x, i) => <p key={i}>{x}</p>)
                      ) : (
                        <p className="subtle-note">None recorded yet — validate through discovery or live research.</p>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
          <div id="sec-roadmap">
            <RoadmapPanel roadmap={decision.roadmap} />
          </div>
          <div id="sec-tracking">
            <ExecutionAndRefreshPanel
              analysisId={a.id}
              isSample={Boolean(a.slug)}
              tavilyConfigured={tavilyConfigured}
              api={api}
              onReassessed={onRefreshScenarios}
            />
          </div>
          <div id="sec-review">
            <DecisionInteraction
              a={a}
              scenarios={scenarios}
              followups={followups}
              extrasLoading={extrasLoading}
              onAsk={onAsk}
              onScenario={onScenario}
            />
          </div>
        </>
      )}
    </section>
  );
}

function DecisionInteraction({
  a,
  scenarios,
  followups,
  extrasLoading,
  onAsk,
  onScenario,
}: {
  a: Analysis;
  scenarios: ScenarioRecord[];
  followups: FollowupRecord[];
  extrasLoading: boolean;
  onAsk: (q: string, s?: number) => Promise<any>;
  onScenario: (profile: AnyObj, kind: 'what_if' | 'strategy', label?: string) => Promise<any>;
}) {
  const [question, setQuestion] = useState('');
  const [scenarioId, setScenarioId] = useState('');
  const [asking, setAsking] = useState(false);
  const [followupError, setFollowupError] = useState('');
  const [showScenario, setShowScenario] = useState(false);
  const [scenarioKind, setScenarioKind] = useState<'what_if' | 'strategy'>('what_if');
  const [scenarioLabel, setScenarioLabel] = useState('');
  const [scenarioBusy, setScenarioBusy] = useState(false);
  const [scenarioError, setScenarioError] = useState('');
  const [scenarioSizingSignal, setScenarioSizingSignal] = useState(0);
  const [profile, setProfile] = useState<AnyObj>(() => cloneBusiness(a.business));

  useEffect(() => {
    setProfile(cloneBusiness(a.business));
    setShowScenario(false);
    setScenarioError('');
    setFollowupError('');
    setScenarioId('');
    setQuestion('');
    setScenarioSizingSignal(0);
  }, [a.id, a.slug]);

  async function ask(e: FormEvent) {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;
    if (trimmed.length < 3) {
      setFollowupError('Please enter a question of at least 3 characters.');
      return;
    }
    setAsking(true);
    setFollowupError('');
    try {
      await onAsk(trimmed, scenarioId ? Number(scenarioId) : undefined);
      setQuestion('');
    } catch (err) {
      setFollowupError(err instanceof Error ? err.message : 'Could not answer from this analysis');
    } finally {
      setAsking(false);
    }
  }

  async function submitScenario(e: FormEvent) {
    e.preventDefault();
    if (scenarioKind === 'strategy' && scenarioLabel.trim().length < 2) {
      setScenarioError('Strategy name must be at least 2 characters.');
      return;
    }
    const validation = validateBusinessInput(profile);
    if (validation.message) {
      setScenarioError(validation.message);
      if (validation.isSizing) setScenarioSizingSignal((n) => n + 1);
      return;
    }
    setScenarioBusy(true);
    setScenarioError('');
    try {
      await onScenario(profile, scenarioKind, scenarioLabel.trim() || 'Alternative strategy');
      setShowScenario(false);
    } catch (err) {
      setScenarioError(err instanceof Error ? err.message : 'Could not start scenario analysis');
    } finally {
      setScenarioBusy(false);
    }
  }

  const latest = [...scenarios].filter((s) => s.status === 'completed').sort((x, y) => y.id - x.id)[0];
  const originalDecision = a.result?.decision?.decision || '—';
  const scenarioDecision = latest?.result?.decision?.decision || '—';

  return (
    <section className="decision-workspace">
      <div className="section-heading">
        <div>
          <div className="eyebrow muted">CONTINUE THE REVIEW</div>
          <h2>Ask a question or test an assumption</h2>
        </div>
      </div>
      <div className="interaction-grid">
        <div className="panel followup-panel">
          <div className="panel-head">
            <div>
              <h3>Ask about this analysis</h3>
              <p>Answers use the saved profile and findings. Questions do not alter or rerun this analysis.</p>
            </div>
          </div>
          {extrasLoading && <small className="subtle-note">Loading saved conversation…</small>}
          <div className="followup-history">
            {followups.map((turn) => (
              <article className="followup-turn" key={turn.id}>
                <div>
                  <b>You asked</b>
                  <span>{turn.question}</span>
                </div>
                <p>{turn.answer}</p>
                <small>
                  {turn.scenario_id ? 'Scenario #' + turn.scenario_id : 'Original saved analysis'} ·{' '}
                  {new Date(turn.created_at).toLocaleString()}
                </small>
              </article>
            ))}
            {!followups.length && !extrasLoading && (
              <div className="empty-followup">
                Try: “Why is this recommendation cautious?” or “Which risk has the greatest impact?”
              </div>
            )}
          </div>
          <form className="followup-form" noValidate onSubmit={ask}>
            <label>
              Answer using
              <select value={scenarioId} onChange={(e) => setScenarioId(e.target.value)}>
                <option value="">Original analysis</option>
                {scenarios
                  .filter((s) => s.status === 'completed')
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.label || 'Scenario #' + s.id} · {s.changed_fields.join(', ')}
                    </option>
                  ))}
              </select>
            </label>
            <div className="followup-entry">
              <textarea
                aria-label="Follow-up question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask about the recommendation, risks, finance or next steps…"
                rows={2}
              />
              <button type="submit" className="primary" disabled={asking || !question.trim()}>
                {asking ? <LoaderCircle size={16} className="spin" /> : <ArrowRight size={16} />} Ask
              </button>
            </div>
            {followupError && (
              <div className="field-error" role="alert">
                {followupError}
              </div>
            )}
          </form>
        </div>
        <div className="panel scenario-panel">
          <div className="panel-head">
            <div>
              <h3>Scenario reassessment</h3>
              <p>Change assumptions in a new saved run; the original stays unchanged.</p>
            </div>
            <div className="scenario-mode-actions">
              <button
                type="button"
                className="outline"
                onClick={() => {
                  setScenarioKind('what_if');
                  setProfile(cloneBusiness(a.business));
                  setShowScenario(true);
                  setScenarioError('');
                  setScenarioSizingSignal(0);
                }}
              >
                Test a scenario
              </button>
              <button
                type="button"
                className="outline"
                onClick={() => {
                  setScenarioKind('strategy');
                  setProfile(cloneBusiness(a.business));
                  setScenarioLabel('');
                  setShowScenario(true);
                  setScenarioError('');
                  setScenarioSizingSignal(0);
                }}
              >
                Compare a strategy
              </button>
            </div>
          </div>
          {showScenario && (
            <form className="scenario-form" noValidate onSubmit={submitScenario}>
              {scenarioKind === 'strategy' && (
                <label className="wide">
                  Strategy name
                  <input
                    required
                    minLength={2}
                    value={scenarioLabel}
                    onChange={(e) => setScenarioLabel(e.target.value)}
                    placeholder="e.g. Online subscription launch"
                  />
                </label>
              )}
              <label>
                Startup investment (INR)
                <input
                  type="number"
                  min="0"
                  value={profile.startup_budget ?? ''}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      startup_budget: e.target.value === '' ? null : Number(e.target.value),
                    })
                  }
                />
              </label>
              <label>
                Target customers
                <textarea
                  rows={2}
                  value={profile.target_customers || ''}
                  onChange={(e) => setProfile({ ...profile, target_customers: e.target.value })}
                />
              </label>
              <label>
                Market location
                <input
                  value={profile.location || ''}
                  onChange={(e) => setProfile({ ...profile, location: e.target.value })}
                />
              </label>
              <label>
                Business objective
                <textarea
                  rows={2}
                  value={profile.objectives || ''}
                  onChange={(e) => setProfile({ ...profile, objectives: e.target.value })}
                />
              </label>
              <label>
                Sales channel
                <input
                  value={profile.assumptions?.sales_channel || ''}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      assumptions: { ...(profile.assumptions || {}), sales_channel: e.target.value },
                    })
                  }
                  placeholder="Online, retail, subscription…"
                />
              </label>
              <label>
                Operating / delivery model
                <input
                  value={profile.assumptions?.operating_model || ''}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      assumptions: { ...(profile.assumptions || {}), operating_model: e.target.value },
                    })
                  }
                  placeholder="Direct, partner, storefront…"
                />
              </label>
              <MarketSizingFields
                value={profile.market_sizing}
                sources={a.result?.agents?.market?.sources || []}
                openSignal={scenarioSizingSignal}
                onChange={(market_sizing) => setProfile({ ...profile, market_sizing })}
              />
              {financialFields.map(([key, label]) => (
                <label key={key}>
                  {label}
                  <input
                    type="number"
                    min="0"
                    step="any"
                    value={profile.assumptions?.[key] ?? ''}
                    onChange={(e) =>
                      setProfile({
                        ...profile,
                        assumptions: {
                          ...(profile.assumptions || {}),
                          [key]: e.target.value === '' ? null : Number(e.target.value),
                        },
                      })
                    }
                  />
                </label>
              ))}
              <details className="market-editor wide">
                <summary>
                  Startup capital breakdown <small>Optional</small>
                </summary>
                <div className="form-grid">
                  {capitalFields.map(([key, label]) => (
                    <label key={key}>
                      {label}
                      <input
                        type="number"
                        min="0"
                        step="any"
                        value={profile.assumptions?.[key] ?? ''}
                        onChange={(e) =>
                          setProfile({
                            ...profile,
                            assumptions: {
                              ...(profile.assumptions || {}),
                              [key]: e.target.value === '' ? null : Number(e.target.value),
                            },
                          })
                        }
                      />
                    </label>
                  ))}
                </div>
              </details>
              <div className="scenario-actions">
                <small>
                  Only affected agents rerun; unchanged outputs are retained. Financial values are calculated
                  deterministically from these inputs.
                </small>
                <div className="scenario-actions-buttons">
                  <button
                    type="button"
                    className="outline"
                    disabled={scenarioBusy}
                    onClick={() => {
                      setShowScenario(false);
                      setScenarioError('');
                    }}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="primary"
                    disabled={scenarioBusy || (scenarioKind === 'strategy' && !scenarioLabel.trim())}
                  >
                    {scenarioBusy ? (
                      <>
                        <LoaderCircle size={15} className="spin" /> Running scenario
                      </>
                    ) : (
                      <>
                        {scenarioKind === 'strategy' ? 'Save strategy & compare' : 'Save & reassess'}{' '}
                        <ArrowRight size={15} />
                      </>
                    )}
                  </button>
                </div>
              </div>
            </form>
          )}
          {scenarioError && (
            <div className="field-error" role="alert">
              {scenarioError}
            </div>
          )}
          <div className="scenario-comparison">
            <div className="comparison-result">
              <small>ORIGINAL DECISION</small>
              <b className={'decision-tag ' + decisionColor(originalDecision)}>{originalDecision}</b>
              <span>{a.slug ? 'Sample baseline' : `Analysis #${a.id}`} · unchanged</span>
            </div>
            <div className="comparison-arrow">→</div>
            <div className="comparison-result">
              <small>LATEST COMPLETED SCENARIO</small>
              <b className={'decision-tag ' + decisionColor(scenarioDecision)}>{scenarioDecision}</b>
              <span>{latest ? 'Scenario #' + latest.id + ' · ' + latest.changed_fields.join(', ') : 'No scenario run yet'}</span>
            </div>
          </div>
          <div className="scenario-history">
            {scenarios.map((s) => (
              <article className="scenario-row" key={s.id}>
                <div>
                  <b>
                    {s.kind === 'strategy' ? s.label || 'Alternative strategy' : 'What-if scenario'} #{s.id}
                  </b>
                  <span>{s.changed_fields.map((k) => k.replaceAll('_', ' ').replace('assumptions.', '')).join(' · ')}</span>
                  <small>Affected agents: {s.affected_agents.join(', ')}</small>
                  {s.status === 'completed' && (
                    <>
                      <p>
                        {s.result?.decision?.decision || 'No recommendation'} ·{' '}
                        {asArray(s.result?.decision?.rationale).slice(0, 1).join(' ')}
                      </p>
                      <p>{s.result?.comparison?.explanation || ''}</p>
                      {s.result?.comparison?.metrics && <ScenarioMetricCompare metrics={s.result.comparison.metrics} />}
                    </>
                  )}
                  {s.error && <p className="field-error">{s.error}</p>}
                </div>
                <Status status={s.status} />
              </article>
            ))}
            {!scenarios.length && (
              <div className="empty-followup">
                No scenarios saved. Start one to compare a changed assumption with the original decision.
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

function FinancialPanel({
  finance,
  business,
  sample = false,
  onSaveSensitivityScenario,
}: {
  finance: AnyObj;
  business?: AnyObj;
  sample?: boolean;
  onSaveSensitivityScenario?: (profile: AnyObj, label: string) => Promise<void>;
}) {
  const calculation = finance.calculation || {};
  const cases = asArray(calculation.cases);
  const expected = calculation.expected_case;
  const capital = calculation.capital_requirement || {};
  const runway = calculation.runway || {};
  const sensitivity = calculation.sensitivity || {};
  const [sensVar, setSensVar] = useState('price_per_unit');
  const [sensPct, setSensPct] = useState(-10);
  const [sensBusy, setSensBusy] = useState(false);
  const [sensMsg, setSensMsg] = useState('');

  const assump = business?.assumptions || {};
  const canPreviewSens =
    calculation.status === 'complete' &&
    typeof assump.price_per_unit === 'number' &&
    typeof assump.expected_units_per_month === 'number';

  let previewStats: AnyObj | null = null;
  if (canPreviewSens) {
    const factor = 1 + sensPct / 100;
    const p = sensVar === 'price_per_unit' ? Number(assump.price_per_unit) * factor : Number(assump.price_per_unit);
    const u =
      sensVar === 'expected_units_per_month'
        ? Number(assump.expected_units_per_month) * factor
        : Number(assump.expected_units_per_month);
    const v =
      sensVar === 'variable_cost_per_unit'
        ? Number(assump.variable_cost_per_unit) * factor
        : Number(assump.variable_cost_per_unit);
    const f =
      sensVar === 'fixed_monthly_costs'
        ? Number(assump.fixed_monthly_costs) * factor
        : Number(assump.fixed_monthly_costs);
    const m =
      sensVar === 'marketing_budget_monthly'
        ? Number(assump.marketing_budget_monthly) * factor
        : Number(assump.marketing_budget_monthly);
    const cap =
      sensVar === 'startup_budget'
        ? Number(business?.startup_budget || 0) * factor
        : Number(business?.startup_budget || 0);
    const rev = u * p;
    const contrib = p - v;
    const net = u * contrib - f - m;
    const be = contrib > 0 ? Math.ceil((f + m) / contrib) : null;
    const prelaunch = Number(capital.prelaunch_outflow_inr || 0);
    const startingCash =
      typeof assump.available_starting_cash === 'number' ? Number(assump.available_starting_cash) : cap;
    const launchCash = startingCash - prelaunch;
    const rw = net < 0 && launchCash > 0 ? Number((launchCash / -net).toFixed(1)) : launchCash <= 0 ? 0 : null;
    previewStats = { rev, contrib, net, be, rw, p, u, v, f, m, cap };
  }

  async function saveQuickSensitivity() {
    if (!onSaveSensitivityScenario || !business || !previewStats || sensBusy || sensPct === 0) return;
    setSensBusy(true);
    setSensMsg('');
    try {
      const next = cloneBusiness(business);
      if (sensVar === 'startup_budget') next.startup_budget = Number(previewStats.cap.toFixed(2));
      else {
        const keyMap: Record<string, number> = {
          price_per_unit: previewStats.p,
          expected_units_per_month: previewStats.u,
          variable_cost_per_unit: previewStats.v,
          fixed_monthly_costs: previewStats.f,
          marketing_budget_monthly: previewStats.m,
        };
        next.assumptions[sensVar] = Number(keyMap[sensVar].toFixed(2));
      }
      await onSaveSensitivityScenario(next, `Sensitivity ${sensVar} ${sensPct > 0 ? '+' : ''}${sensPct}%`);
      setSensMsg('Saved as a new what-if scenario below. Original analysis remains unchanged.');
    } catch (e) {
      setSensMsg(e instanceof Error ? e.message : 'Could not save sensitivity scenario');
    } finally {
      setSensBusy(false);
    }
  }

  return (
    <section className="panel financial-panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow muted">DETERMINISTIC MODEL</div>
          <h3>Financial scenarios</h3>
          <p>
            {sample
              ? 'Illustrative sample assumptions. Values are calculated using the model below.'
              : 'Calculated from the structured assumptions in this analysis.'}
          </p>
        </div>
        <span className={`decision-tag ${calculation.status === 'complete' ? 'green' : 'amber'}`}>
          {calculation.status === 'complete' ? 'Inputs complete' : 'Inputs needed'}
        </span>
      </div>
      {calculation.status !== 'complete' ? (
        <>
          <p className="subtle-note">
            Enter these items in the scenario simulator to calculate revenue, profit, break-even, ROI, payback, runway
            and sensitivity.
          </p>
          <ul className="missing-inputs">
            {asArray(calculation.missing_inputs).map((x: string) => (
              <li key={x}>{x}</li>
            ))}
          </ul>
        </>
      ) : (
        <>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>CASE</th>
                  <th>MONTHLY REVENUE</th>
                  <th>GROSS PROFIT</th>
                  <th>NET PROFIT</th>
                  <th>BREAK-EVEN UNITS</th>
                  <th>ANNUAL ROI</th>
                  <th>PAYBACK</th>
                </tr>
              </thead>
              <tbody>
                {cases.map((c: AnyObj) => (
                  <tr key={c.case}>
                    <td>{c.case}</td>
                    <td>{money(c.monthly_revenue)}</td>
                    <td>{money(c.monthly_gross_profit)}</td>
                    <td>{money(c.monthly_net_profit)}</td>
                    <td>{c.break_even_units_per_month ?? 'Not reached'}</td>
                    <td>{c.annual_roi_percent === null ? '—' : `${c.annual_roi_percent}%`}</td>
                    <td>{c.payback_months === null ? 'Not reached' : `${c.payback_months} mo`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {runway.status === 'complete' && (
            <div className="runway-section">
              <div className="runway-summary-grid">
                <div>
                  <small>STARTING CASH ({capital.starting_cash_source === 'available_starting_cash' ? 'USER INPUT' : 'FROM BUDGET'})</small>
                  <b>{money(runway.starting_cash_inr)}</b>
                </div>
                <div>
                  <small>PRE-LAUNCH OUTFLOW ({capital.status === 'provided' ? 'ITEMIZED' : 'NONE ITEMIZED'})</small>
                  <b>{money(runway.prelaunch_outflow_inr)}</b>
                </div>
                <div>
                  <small>LAUNCH CASH BALANCE (CALCULATED)</small>
                  <b>{money(runway.launch_cash_inr)}</b>
                </div>
                <div>
                  <small>EXPECTED RUNWAY (CALCULATED)</small>
                  <b>
                    {runway.expected?.status === 'cash_positive'
                      ? 'Cash-positive'
                      : runway.expected?.status === 'break_even'
                        ? 'Zero burn'
                        : runway.expected?.runway_months != null
                          ? `${runway.expected.runway_months} mo`
                          : 'Unavailable'}
                  </b>
                </div>
              </div>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>RUNWAY CASE</th>
                      <th>MONTHLY NET CASH</th>
                      <th>MONTHLY BURN</th>
                      <th>RUNWAY</th>
                      <th>FUNDING NEEDED BY</th>
                      <th>STATUS</th>
                    </tr>
                  </thead>
                  <tbody>
                    {asArray(runway.cases).map((rc: AnyObj) => (
                      <tr key={rc.case}>
                        <td>{rc.case}</td>
                        <td>{money(rc.monthly_net_cash_flow_inr)}</td>
                        <td>{money(rc.monthly_net_burn_inr)}</td>
                        <td>
                          {rc.status === 'cash_positive'
                            ? 'Cash-positive'
                            : rc.status === 'break_even'
                              ? 'Zero burn'
                              : rc.runway_months != null
                                ? `${rc.runway_months} mo`
                                : 'Unavailable'}
                        </td>
                        <td>{rc.funding_required_month != null ? (rc.funding_required_month === 0 ? 'Before launch' : `Month ${rc.funding_required_month}`) : '—'}</td>
                        <td>{rc.note}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {sensitivity.status === 'complete' && (
            <details className="cashflow-details">
              <summary>
                Sensitivity analysis
                {sensitivity.top_profit_driver ? ` · Top profit driver: ${sensitivity.top_profit_driver.label}` : ''}
              </summary>
              <p className="subtle-note">{sensitivity.method}</p>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>ASSUMPTION</th>
                      <th>BASE</th>
                      <th>-20% NET PROFIT</th>
                      <th>-10% NET PROFIT</th>
                      <th>+10% NET PROFIT</th>
                      <th>+20% NET PROFIT</th>
                    </tr>
                  </thead>
                  <tbody>
                    {asArray(sensitivity.variables).map((v: AnyObj) => {
                      const byPct = (p: number) => asArray(v.scenarios).find((s: AnyObj) => s.delta_percent === p);
                      return (
                        <tr key={v.variable}>
                          <td>{v.label}</td>
                          <td>{v.variable.includes('units') ? v.base_value : money(v.base_value)}</td>
                          {[-20, -10, 10, 20].map((p) => {
                            const s = byPct(p);
                            return (
                              <td key={p}>
                                {s ? `${money(s.monthly_net_profit)}${s.runway_months != null ? ` (${s.runway_months}m)` : ''}` : '—'}
                              </td>
                            );
                          })}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              {canPreviewSens && previewStats && (
                <div className="sensitivity-tester">
                  <label>
                    Variable
                    <select value={sensVar} onChange={(e) => setSensVar(e.target.value)}>
                      <option value="price_per_unit">Selling price</option>
                      <option value="expected_units_per_month">Monthly volume</option>
                      <option value="variable_cost_per_unit">Variable cost / unit</option>
                      <option value="fixed_monthly_costs">Fixed monthly costs</option>
                      <option value="marketing_budget_monthly">Marketing spend</option>
                      <option value="startup_budget">Startup capital</option>
                    </select>
                  </label>
                  <label>
                    Adjustment ({sensPct > 0 ? `+${sensPct}%` : `${sensPct}%`})
                    <input
                      type="range"
                      min={-50}
                      max={50}
                      step={5}
                      value={sensPct}
                      onChange={(e) => setSensPct(Number(e.target.value))}
                    />
                  </label>
                  <div className="sensitivity-preview">
                    <span>Revenue: <b>{money(previewStats.rev)}</b></span>
                    <span>Net profit: <b>{money(previewStats.net)}</b></span>
                    <span>Break-even: <b>{previewStats.be ?? 'Not reached'}</b></span>
                    <span>Runway: <b>{previewStats.rw != null ? `${previewStats.rw} mo` : previewStats.net >= 0 ? 'Cash-positive' : 'Unavailable'}</b></span>
                  </div>
                  {onSaveSensitivityScenario && (
                    <button
                      type="button"
                      className="outline"
                      disabled={sensBusy || sensPct === 0}
                      onClick={saveQuickSensitivity}
                    >
                      {sensBusy ? <LoaderCircle size={14} className="spin" /> : null} Save as What-If Scenario
                    </button>
                  )}
                  {sensMsg && <small className="subtle-note">{sensMsg}</small>}
                </div>
              )}
            </details>
          )}

          {expected && (
            <details className="cashflow-details">
              <summary>Expected-case 12-month cash flow</summary>
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>MONTH</th>
                      <th>NET CASH FLOW</th>
                      <th>CUMULATIVE CASH FLOW</th>
                    </tr>
                  </thead>
                  <tbody>
                    {expected.cash_flow_12_months.map((row: AnyObj) => (
                      <tr key={row.month}>
                        <td>{row.month}</td>
                        <td>{money(row.net_cash_flow)}</td>
                        <td>{money(row.cumulative_cash_flow)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
        </>
      )}
      {calculation.formulas && (
        <details className="calculation-notes">
          <summary>Formulas and forecast limits</summary>
          <p>
            {Object.entries(calculation.formulas)
              .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${value}`)
              .join(' · ')}
          </p>
          <p>{asArray(calculation.forecast_assumptions).join(' · ')}</p>
        </details>
      )}
    </section>
  );
}

function EvidencePanel({ market, competitor }: { market: AnyObj; competitor: AnyObj }) {
  const rows = [
    ...asArray(market.sources).map((s: AnyObj) => ({ ...s, source_agent: 'Market' })),
    ...asArray(competitor.sources).map((s: AnyObj) => ({ ...s, source_agent: 'Competitor' })),
  ];
  return (
    <section className="panel evidence-panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow muted">SOURCE TRACEABILITY</div>
          <h3>Evidence and confidence assessment</h3>
          <p>Confidence is qualitative; no percentage is inferred from source count.</p>
        </div>
      </div>
      <div className="evidence-assessment-grid">
        {[
          ['Market', market],
          ['Competitor', competitor],
        ].map(([label, agent]: any) => (
          <div key={label}>
            <b>
              {label} evidence quality: {agent.evidence_assessment?.quality || 'Not assessed'}
            </b>
            <small>{agent.evidence_assessment?.basis || agent.evidence_classification || 'No source assessment saved.'}</small>
            <p>Evidence classification: {agent.evidence_classification || 'No interpretation saved.'}</p>
          </div>
        ))}
      </div>
      {rows.length ? (
        <div className="evidence-list">
          {rows.map((source: AnyObj, i: number) => {
            const safeUrl = /^https?:\/\//i.test(String(source.url || ''));
            return (
              <article key={`${source.url || 'source'}-${i}`}>
                <div>
                  <span className="evidence-source-type">
                    TAVILY · {source.source_agent}
                    {source.source_domain ? ` · ${source.source_domain}` : ''}
                    {source.recency_status === 'dated_over_730_days'
                      ? ' · DATED (>730 DAYS)'
                      : source.recency_status === 'recent_within_730_days'
                        ? ' · RECENT (<=730 DAYS)'
                        : ''}
                  </span>
                  {safeUrl ? (
                    <a href={source.url} target="_blank" rel="noreferrer">
                      {source.title || source.url}
                    </a>
                  ) : (
                    <span>{source.title || 'Source URL unavailable'}</span>
                  )}
                  <p>{source.relevant_context || source.description || 'No excerpt returned.'}</p>
                  <small>
                    Retrieved {source.retrieved_at ? new Date(source.retrieved_at).toLocaleString() : 'date unavailable'} ·
                    Published {source.published_date || 'date unavailable'} ·{' '}
                    {source.relevance_assessment || 'Relevance unscored'}
                  </small>
                  <small>{source.claim_provenance ? `${source.claim_provenance} · ` : ''}{source.url_verification || 'Source destination not independently verified'}</small>
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <p className="empty-followup">
          No live research sources were retrieved for this analysis. Treat model-generated market statements as
          hypotheses to validate.
        </p>
      )}
    </section>
  );
}

function RoadmapPanel({ roadmap }: { roadmap?: AnyObj }) {
  if (!roadmap) return null;
  const phases: [string, AnyObj[]][] = [
    ['Immediate next steps', asArray(roadmap.immediate)],
    ['Short-term milestones', asArray(roadmap.short_term)],
    ['Medium-term milestones', asArray(roadmap.medium_term)],
  ];
  return (
    <section className="panel roadmap-panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow muted">ACTION PLAN · {roadmap.status || 'Planning estimate'}</div>
          <h3>Implementation roadmap</h3>
          <p>{roadmap.timing_note}</p>
        </div>
      </div>
      <div className="roadmap-phases">
        {phases.map(([title, items]) => (
          <div key={title}>
            <h4>{title}</h4>
            {items.map((item: AnyObj, i: number) => (
              <article key={i}>
                <b>{item.action || item.milestone}</b>
                {item.window && <small>{item.window}</small>}
                <p>
                  <strong>Resources:</strong> {item.resources || 'To be estimated.'}
                </p>
                <p>
                  <strong>Dependencies:</strong>{' '}
                  {asArray(item.dependencies || item.dependency).join(', ') || 'Confirm before execution.'}
                </p>
                <p>
                  <strong>Risks:</strong>{' '}
                  {asArray(item.risks || item.risk).join(', ') || 'Review the saved risk assessment.'}
                </p>
                <p>
                  <strong>Success indicators:</strong>{' '}
                  {asArray(item.success_indicators || item.success_indicator).join(' · ') ||
                    'Set measurable indicators with the business owner.'}
                </p>
              </article>
            ))}
          </div>
        ))}
      </div>
      <small className="subtle-note">{roadmap.cost_note}</small>
    </section>
  );
}

function ScenarioMetricCompare({ metrics }: { metrics: AnyObj }) {
  const rows: [string, string][] = [
    ['TAM · annual INR', 'tam_inr'],
    ['SAM · annual INR', 'sam_inr'],
    ['SOM · annual INR', 'som_inr'],
    ['Market signal', 'market_score'],
    ['Expected monthly net profit', 'expected_monthly_net_profit_inr'],
    ['Break-even units / month', 'break_even_units_per_month'],
    ['Expected runway (months)', 'expected_runway_months'],
    ['Highest risk severity', 'highest_risk_severity_25'],
  ];
  return (
    <div className="scenario-metric-compare">
      {rows.map(([label, key]) => {
        const item = metrics[key] || {};
        const format = (value: any) =>
          value == null
            ? key === 'expected_runway_months'
              ? 'Cash-positive (no burn)'
              : key === 'market_score'
                ? 'Unscored (demo)'
                : 'Not available'
            : key.includes('_inr')
              ? money(value)
              : key.includes('severity')
                ? `${value}/25`
                : key === 'market_score'
                  ? `${value}/100`
                  : String(value);
        const origNum = typeof item.original === 'number' ? item.original : null;
        const revNum = typeof item.revised === 'number' ? item.revised : null;
        const delta = origNum !== null && revNum !== null ? revNum - origNum : null;
        const deltaText =
          delta === null
            ? ''
            : delta === 0
              ? 'Unchanged'
              : key.includes('_inr')
                ? `${delta > 0 ? '+' : ''}${money(delta)}`
                : `${delta > 0 ? '+' : ''}${Number(delta.toFixed(2))}`;
        return (
          <div key={key}>
            <small>{label}</small>
            <span>
              {format(item.original)} <b>→</b> {format(item.revised)}
              {deltaText && (
                <em style={{ marginLeft: 8, fontStyle: 'normal', fontSize: 11, color: '#616a74' }}>
                  ({deltaText})
                </em>
              )}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function AgentList({
  agents,
  statuses,
  mode = 'demo',
  errors = [],
}: {
  agents: AnyObj;
  statuses: AnyObj;
  mode?: string;
  errors?: string[];
}) {
  const [expandAll, setExpandAll] = useState(false);
  const provenanceFor = (key: string, val: AnyObj | undefined) => {
    if (key === 'intake') return { text: 'USER INPUT', cls: 'completed' };
    if (key === 'finance') return { text: 'DETERMINISTIC', cls: 'completed' };
    if (key === 'strategy') return { text: 'SYNTHESIS', cls: 'completed' };
    if (key === 'market' || key === 'competitor') {
      const hasSources = Array.isArray(val?.sources) && val!.sources.length > 0;
      if (hasSources) return { text: `RESEARCH (${val!.sources.length})`, cls: 'completed' };
      return { text: 'DEMO HYPOTHESIS', cls: 'queued' };
    }
    return { text: mode === 'gemini' ? 'AI GENERATED' : 'DEMO HYPOTHESIS', cls: mode === 'gemini' ? 'completed' : 'queued' };
  };
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 8 }}>
        <button type="button" className="outline" style={{ padding: '4px 10px', fontSize: 12 }} onClick={() => setExpandAll((x) => !x)}>
          {expandAll ? 'Collapse all agents' : 'Expand all 7 agents'}
        </button>
      </div>
      <div className="agents-grid">
        {agentMeta.map(([key, title, desc], i) => {
          const val = agents[key];
          const status = statuses[key] || (val ? 'completed' : 'queued');
          const prov = provenanceFor(key, val);
          const agentErr = errors.find((e) => e.toLowerCase().startsWith(`${key}:`));
          return (
            <details className={`agent-card ${status}`} key={`${key}-${expandAll}`} open={expandAll}>
              <summary>
                <span className="agent-index">0{i + 1}</span>
                <div className="agent-summary">
                  <b>{title}</b>
                  <small>{desc}</small>
                </div>
                <span className={`status ${prov.cls}`} style={{ fontSize: 10, padding: '2px 7px' }}>{prov.text}</span>
                <Status status={status} />
                <ChevronDown className="agent-chevron" size={16} />
              </summary>
              {agentErr && (
                <p className="field-error" style={{ padding: '8px 14px 0', margin: 0 }}>{agentErr}</p>
              )}
              {val ? (
                <AgentOutput value={val} />
              ) : (
                <p className="subtle-note" style={{ padding: '10px 14px' }}>
                  No structured output saved for this agent ({status}).
                </p>
              )}
            </details>
          );
        })}
      </div>
    </div>
  );
}

export default App;
