import { useEffect, useState, type ReactNode } from 'react';
import { Routes, Route, Link, NavLink } from 'react-router-dom';
import { useStore, type Incident, type Workflow, type CmdbService, type AuthUser } from './store';
import { apiGet, apiPost, connectWS, getToken, setToken } from './api';
import CommandCenter from './components/CommandCenter';
import LearningDashboard from './components/LearningDashboard';
import Inbox from './components/Inbox';
import KnowledgeBase from './components/KnowledgeBase';
import QueryChat from './components/QueryChat';
import HelpPage from './components/HelpPage';
import Login from './components/Login';
import IncidentDrawer from './components/IncidentDrawer';

const THEME_KEY = 'incidenttwin-theme';
const isLocalhost = typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1');
const RESOURCES: { name: string; url: string; probe: string }[] = [
  { name: 'Target App', url: isLocalhost ? 'http://localhost:5093' : '/api/health', probe: isLocalhost ? 'http://localhost:5094/health' : '/api/health' },
  { name: 'API Docs', url: isLocalhost ? 'http://localhost:5091/docs' : '/docs', probe: '/api/health' },
];

function useTheme() {
  const [theme, setTheme] = useState<string>(() => {
    return localStorage.getItem(THEME_KEY) || 'dark';
  });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem(THEME_KEY, theme);
  }, [theme]);
  return [theme, setTheme] as const;
}

function useResourceStatus(refreshKey: unknown): Record<string, string> {
  const [status, setStatus] = useState<Record<string, string>>(() =>
    Object.fromEntries(RESOURCES.map((r) => [r.name, 'checking']))
  );
  useEffect(() => {
    const probe = () => {
      for (const r of RESOURCES) {
        fetch(r.probe, { method: 'GET' })
          .then((res) => res.ok)
          .then((ok) => setStatus((s) => ({ ...s, [r.name]: ok ? 'up' : 'down' })))
          .catch(() => setStatus((s) => ({ ...s, [r.name]: 'down' })));
      }
    };
    probe();
    const t = setInterval(probe, 15000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const probe = () => {
      for (const r of RESOURCES) {
        fetch(r.probe, { method: 'GET' })
          .then((res) => res.ok)
          .then((ok) => setStatus((s) => ({ ...s, [r.name]: ok ? 'up' : 'down' })))
          .catch(() => setStatus((s) => ({ ...s, [r.name]: 'down' })));
      }
    };
    probe();
  }, [refreshKey]);
  return status;
}

const svg = (path: string) => (
  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
    dangerouslySetInnerHTML={{ __html: path }} />
);

const ICONS = {
  grid: svg('<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>'),
  inbox: svg('<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5h13l3.5 7v7a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-7z"/>'),
  book: svg('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>'),
  chart: svg('<line x1="12" y1="20" x2="12" y2="10"/><line x1="18" y1="20" x2="18" y2="4"/><line x1="6" y1="20" x2="6" y2="16"/>'),
  database: svg('<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>'),
  help: svg('<circle cx="12" cy="12" r="10"/><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><line x1="12" y1="17" x2="12.01" y2="17"/>'),
  logout: svg('<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>'),
};

export default function App() {
  const set = useStore((s) => s.set);
  const addFeed = useStore((s) => s.addFeed);
  const setApproval = useStore((s) => s.setApproval);
  const incidents = useStore((s) => s.incidents);
  const user = useStore((s) => s.user);
  const authChecking = useStore((s) => s.authChecking);
  const setUser = useStore((s) => s.setUser);
  const setAuthChecking = useStore((s) => s.setAuthChecking);
  const [theme, setTheme] = useTheme();
  const resourceStatus = useResourceStatus(incidents);
  const [collapsed, setCollapsed] = useState(false);
  const openCount = incidents.filter((i) => !['RESOLVED', 'FAILED', 'REJECTED'].includes(i.status)).length;

  useEffect(() => {
    const check = async () => {
      if (!getToken()) {
        setAuthChecking(false);
        return;
      }
      try {
        const r = await apiGet<{ user: AuthUser }>('/api/auth/me');
        setUser(r.user);
      } catch {
        setToken(null);
        setUser(null);
      } finally {
        setAuthChecking(false);
      }
    };
    check();
    const onAuthReq = () => setUser(null);
    window.addEventListener('auth-required', onAuthReq);
    return () => window.removeEventListener('auth-required', onAuthReq);
  }, [setUser, setAuthChecking]);

  useEffect(() => {
    if (!user) return;
    const hydrateApproval = (workflows: Workflow[]) => {
      const pending = workflows.find((w) => w.status === 'WAITING_APPROVAL' && w.agent_payload?.approval);
      if (pending && !useStore.getState().approval) {
        set({ approval: pending.agent_payload.approval });
      }
    };
    const load = () => {
      apiGet<Incident[]>('/api/incidents?limit=200').then((d) => set({ incidents: d })).catch(() => {});
      apiGet<Workflow[]>('/api/workflows').then((d) => {
        set({ workflows: d });
        hydrateApproval(d);
      }).catch(() => {});
      apiGet<CmdbService[]>('/api/cmdb').then((d) => set({ cmdb: d })).catch(() => {});
      apiGet('/api/dashboard/learning').then((d: any) => set({ learning: d })).catch(() => {});
    };
    load();

    const off = connectWS((event, payload) => {
      if (event === 'incident') {
        const p = payload;
        const state = useStore.getState();
        const existing = state.incidents.find((i) => i.incident_id === p.incident_id);
        if (existing) {
          set({ incidents: state.incidents.map((i) => (i.incident_id === p.incident_id ? { ...i, ...p } : i)) });
        } else {
          set({ incidents: [p, ...state.incidents] });
          addFeed({ id: crypto.randomUUID(), ts: Date.now(), kind: 'incident', summary: `[INCIDENT] ${p.service_id} - ${p.severity}`, detail: p });
          if (!state.selectedIncidentId) set({ selectedIncidentId: p.incident_id });
        }
      } else if (event === 'workflow') {
        const p = payload;
        const state = useStore.getState();
        const wf = state.workflows.find((w) => w.workflow_id === p.workflow_id);
        const statusMap: Record<string, string> = {
          running: 'RUNNING',
          done: 'RUNNING',
          approved: 'RESUMED',
          resumed_from_checkpoint: 'RESUMED',
          completed: 'COMPLETED',
          rejected: 'REJECTED',
        };
        const status = statusMap[p.status] || 'RUNNING';
        const node = p.status === 'completed' ? 'done' : p.node;
        if (wf) {
          set({
            workflows: state.workflows.map((w) =>
              w.workflow_id === p.workflow_id ? { ...w, current_node: node, status } : w
            ),
          });
        } else {
          apiGet<Workflow[]>('/api/workflows').then((d) => set({ workflows: d })).catch(() => {});
        }
        addFeed({ id: crypto.randomUUID(), ts: Date.now(), kind: 'workflow', summary: `[AGENT] node ${p.node} ${p.status}`, detail: p });
      } else if (event === 'approval_request') {
        setApproval(payload.approval);
        addFeed({ id: crypto.randomUUID(), ts: Date.now(), kind: 'approval', summary: '[APPROVAL] awaiting human decision', detail: payload });
      } else if (event === 'eventbridge') {
        addFeed({ id: crypto.randomUUID(), ts: Date.now(), kind: 'eventbridge', summary: '[EVENTBRIDGE] CloudWatch alarm -> incident', detail: payload });
      } else if (event === 'remediation') {
        addFeed({ id: crypto.randomUUID(), ts: Date.now(), kind: 'remediation', summary: `[REMEDIATION] ccloud ${payload.ccloud.status}`, detail: payload });
      } else if (event === 's3') {
        addFeed({ id: crypto.randomUUID(), ts: Date.now(), kind: 's3', summary: '[S3] post-mortem archived', detail: payload });
      }
    });

    const poll = setInterval(async () => {
      apiGet<Workflow[]>('/api/workflows').then((d) => {
        set({ workflows: d });
        const pending = d.find((w) => w.status === 'WAITING_APPROVAL' && w.agent_payload?.approval);
        if (pending && !useStore.getState().approval) set({ approval: pending.agent_payload.approval });
      }).catch(() => {});
      apiGet<Incident[]>('/api/incidents?limit=200').then((d) => set({ incidents: d })).catch(() => {});
      const st = useStore.getState();
      const selectedInc = st.incidents.find((i) => i.incident_id === st.selectedIncidentId);
      const isHistorical = selectedInc && ['RESOLVED', 'CLOSED', 'FAILED', 'REJECTED'].includes(selectedInc.status);
      const svc = st.telemetryService || selectedInc?.service_id || 'checkout-api';
      const url = isHistorical && !st.telemetryService
        ? `/api/telemetry/${svc}?incident_id=${selectedInc.incident_id}`
        : `/api/telemetry/${svc}`;
      apiGet(url).then((d: any) => {
        set({
          telemetry: d.metrics || {},
          telemetrySummary: d.summary || {},
          impacted: d.impacted || [],
          ...(d.logs ? { logs: d.logs } : {}),
          ...(d.traces ? { traces: d.traces } : {})
        });
      }).catch(() => {});
      if (!isHistorical || st.telemetryService) {
        apiGet('/api/telemetry/logs').then((d: any) => set({ logs: d.logs })).catch(() => {});
        apiGet('/api/telemetry/traces').then((d: any) => set({ traces: d.traces })).catch(() => {});
      }
    }, 10000);

    return () => {
      off();
      clearInterval(poll);
    };
  }, [set, addFeed, setApproval, user]);

  const navLink = (to: string, icon: ReactNode, label: string, title: string) => (
    <NavLink to={to} title={title} className={({ isActive }) => 'navlink' + (isActive ? ' active' : '')}>
      <span className="navabbr">{icon}</span>
      <span className="navlabel">{label}</span>
    </NavLink>
  );

  const signOut = () => {
    apiPost('/api/auth/logout').catch(() => {});
    setToken(null);
    setUser(null);
  };

  if (authChecking) {
    return <div className="login-wrap"><div className="login-card"><div className="login-logo">◉</div><div className="muted">Checking session…</div></div></div>;
  }

  if (!user) {
    return <Login />;
  }

  return (
    <div className="shell">
      <aside className={'sidebar' + (collapsed ? ' collapsed' : '')}>
        <div className="s-brand">
          <img src="/favicon.svg" width="20" height="20" alt="IncidentTwin" className="s-logo" />
          <span className="s-name">IncidentTwin</span>
          <button
            className="s-collapse"
            onClick={() => setCollapsed((c) => !c)}
            title={collapsed ? 'Expand menu' : 'Collapse menu'}
          >
            {collapsed ? '»' : '«'}
          </button>
        </div>
        <nav className="s-nav">
          <div className="navgroup">
            <span className="navgroup-label">Operate</span>
            {navLink('/', ICONS.grid, 'Command Center', 'Command Center')}
            {navLink('/inbox', ICONS.inbox, 'Inbox', 'Inbox')}
          </div>
          <div className="navgroup">
            <span className="navgroup-label">Intelligence</span>
            {navLink('/knowledge', ICONS.book, 'Knowledge', 'Knowledge base')}
            {navLink('/dashboard', ICONS.chart, 'Learning Dashboard', 'Learning dashboard')}
            {navLink('/query', ICONS.database, 'Cockroach Query', 'Cockroach Query Agent')}
            {navLink('/help', ICONS.help, 'Help & Docs', 'Help center & feature guide')}
          </div>
          <div className="navgroup">
            <span className="navgroup-label">Resources</span>
            {RESOURCES.map((r) => (
              <a
                key={r.name}
                className="navlink resource"
                href={r.url}
                target="_blank"
                rel="noreferrer"
                title={`${r.name} - ${resourceStatus[r.name] === 'up' ? 'running' : resourceStatus[r.name] === 'down' ? 'unreachable' : 'checking…'}`}
              >
                <span className={`dot ${resourceStatus[r.name] || 'checking'}`} />
                <span className="navlabel">{r.name}</span>
              </a>
            ))}
          </div>
        </nav>
        <div className="s-foot">
          <div className="s-user" title={user.display_name}>
            <span className="s-avatar">{user.display_name.charAt(0).toUpperCase()}</span>
            <span className="navlabel s-user-name">{user.display_name}</span>
          </div>
          <button className="theme-btn" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} title="Toggle dark/light theme">
            {theme === 'dark' ? '☀' : '☾'}
          </button>
          <button className="btn ghost s-signout" onClick={signOut} title="Sign out">
            {ICONS.logout}<span className="navlabel">Sign out</span>
          </button>
        </div>
      </aside>
      <div className="s-main">
        <header className="topbar">
          <div className="brand">
            <img src="/favicon.svg" width="18" height="18" alt="" className="brand-logo" />
            IncidentTwin
            <span className="tag">durable agentic memory on CockroachDB</span>
          </div>
          <div className="res-status" title="Live status · probes refresh with incidents">
            {RESOURCES.map((r) => (
              <span key={r.name} className="res-status-item">
                <span className={`dot ${resourceStatus[r.name] || 'checking'}`} />
                {r.name}
              </span>
            ))}
          </div>
          <Link className="cbutton" to="/dashboard" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
            <span className={`ok-badge ${openCount ? 'unknown' : 'healthy'}`}>{openCount ? `${openCount} open` : 'all clear'}</span>
            <span>{incidents.length} incidents</span>
          </Link>
        </header>
        <Routes>
          <Route path="/" element={<CommandCenter />} />
          <Route path="/inbox" element={<Inbox />} />
          <Route path="/knowledge" element={<KnowledgeBase />} />
          <Route path="/dashboard" element={<LearningDashboard />} />
          <Route path="/query" element={<QueryChat />} />
          <Route path="/help" element={<HelpPage />} />
        </Routes>
        <IncidentDrawer />
      </div>
    </div>
  );
}
