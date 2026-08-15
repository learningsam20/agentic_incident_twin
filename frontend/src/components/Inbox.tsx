import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { apiGet, apiPost } from '../api';
import { useStore } from '../store';
interface InboxItem {
  sys_id: string;
  ticket_number: string;
  service_id: string;
  short_description: string;
  description: string | null;
  state: string;
  severity: string;
  priority: string;
  assignment_group: string;
  pushed: boolean;
  work_notes?: string | null;
  created_at: string;
  updated_at: string;
  incident_id: string | null;
  incident_status: string | null;
}

interface Inbox {
  items: InboxItem[];
  unpulled: number;
  last_pulled_at: string | null;
}

const PAGE_SIZE = 15;
const SERVICES = ['checkout-api', 'checkout-db', 'inventory-service', 'ledger-api', 'api-gateway', 'web-storefront'];
const STATES = ['all', 'new', 'in_progress', 'resolved', 'closed'];

export default function Inbox() {
  const navigate = useNavigate();
  const selectIncident = useStore((s) => s.selectIncident);
  const openDetail = useStore((s) => s.openDetail);
  const [inbox, setInbox] = useState<Inbox | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState<'open' | 'closed' | 'all'>('open');
  const [filters, setFilters] = useState({ service: 'all', state: 'all', severity: 'all' });
  const [form, setForm] = useState({
    service_id: 'checkout-api',
    severity: 'SEV2',
    short_description: 'Checkout API latency spike',
    description: 'Synthetic incident pushed from ServiceNow via EventBridge.',
  });

  useEffect(() => {
    let alive = true;
    const load = () => apiGet<Inbox>('/api/inbox').then((d) => alive && setInbox(d)).catch(() => {});
    load();
    const timer = setInterval(load, 3000);
    return () => { alive = false; clearInterval(timer); };
  }, []);

  const isClosed = (t: InboxItem) => {
    if (t.incident_status) return ['RESOLVED', 'FAILED', 'REJECTED'].includes(t.incident_status);
    return ['resolved', 'closed'].includes(t.state);
  };
  const filtered = useMemo(() => {
    const items = inbox?.items || [];
    return items.filter((t) =>
      (statusFilter === 'all' || (statusFilter === 'closed' ? isClosed(t) : !isClosed(t))) &&
      (filters.service === 'all' || t.service_id === filters.service) &&
      (filters.state === 'all' || t.state === filters.state) &&
      (filters.severity === 'all' || t.severity === filters.severity)
    );
  }, [inbox, filters, statusFilter]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const pageItems = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const resetPage = () => setPage(1);

  const friendly = (label: string, res: any) => {
    if (label === 'Pulled') {
      const pulled = Array.isArray(res?.pulled) ? res.pulled : [];
      const when = res?.last_pulled_at ? ` · last pulled ${new Date(res.last_pulled_at).toLocaleString()}` : '';
      return pulled.length
        ? `Synced ServiceNow · pulled ${pulled.length} new ticket(s)${pulled.length ? ` (INC${pulled[0]})` : ''}${when}`
        : `Synced ServiceNow · no new tickets${when}`;
    }
    if (label === 'Simulated' || label === 'Webhook') {
      const ticket = res?.ticket;
      const inc = res?.incident;
      const num = ticket?.ticket_number ? ` INC${ticket.ticket_number}` : '';
      const svc = ticket?.service_id || '';
      const sev = ticket?.severity ? ` · ${ticket.severity}` : '';
      const created = inc?.incident_id
        ? ` · incident ${inc.reused ? 'reused existing' : 'created' + (ticket?.state === 'new' ? ' (waiting approval)' : '')}`
        : ' · ticket only';
      return `Pushed${num} via EventBridge for ${svc}${sev}${created}`;
    }
    return `${label}: ${typeof res === 'object' ? JSON.stringify(res).slice(0, 160) : res}`;
  };

  const run = async (label: string, fn: () => Promise<any>) => {
    setBusy(true); setMsg('');
    try {
      const res = await fn();
      setMsg(friendly(label, res));
    } catch (e: any) {
      setMsg(`${label} failed: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const open = (item: InboxItem) => {
    if (item.incident_id) {
      selectIncident(item.incident_id);
      openDetail(item.incident_id);
      navigate('/');
    } else {
      setBusy(true);
      setMsg(`Ingesting ticket ${item.ticket_number} into IncidentTwin...`);
      apiPost('/api/servicenow/ingest', { ticket_number: item.ticket_number })
        .then((res: any) => {
          const incId = res?.incident?.incident_id;
          if (incId) {
            selectIncident(incId);
            openDetail(incId);
            navigate('/');
          } else {
            setMsg(`Ticket ${item.ticket_number} ingested.`);
          }
        })
        .catch((e: any) => {
          setMsg(`Ingest failed: ${e.message}`);
        })
        .finally(() => setBusy(false));
    }
  };

  return (
    <div className="dash">
      <div className="panel">
        <div className="panel-title">
          ServiceNow Inbox
          <span className="affected">
            {inbox ? `${inbox.items.length} tickets · ${inbox.unpulled} pending pull · last pulled ${inbox.last_pulled_at || 'never'}` : 'loading…'}
          </span>
        </div>
        <div className="btn-row" style={{ marginTop: 0, marginBottom: 10 }}>
          <button className="btn approve" disabled={busy} onClick={() => run('Simulated', () => apiPost('/api/servicenow/simulate', form))}>
            Simulate ServiceNow Incident
          </button>
          <button className="btn approve" disabled={busy} onClick={() => run('Pulled', () => apiPost('/api/servicenow/sync'))}>
            Pull from ServiceNow
          </button>
          <button className="btn" disabled={busy} onClick={() => run('Webhook', () => apiPost('/api/servicenow/webhook', form))}>
            Push via EventBridge
          </button>
        </div>
        {msg && <div className="muted" style={{ marginBottom: 8 }}>{msg}</div>}
        <div className="btn-row" style={{ marginTop: 0 }}>
          <input className="inp" style={{ flex: 2 }} value={form.short_description} onChange={(e) => setForm({ ...form, short_description: e.target.value })} placeholder="short description" />
          <select className="inp" value={form.service_id} onChange={(e) => setForm({ ...form, service_id: e.target.value })}>
            {SERVICES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select className="inp" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>
            {['SEV1', 'SEV2', 'SEV3'].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
        <div className="section-label">Filter list</div>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <div className="feed-tabs" style={{ marginBottom: 0 }}>
            {(['open', 'closed', 'all'] as const).map((s) => (
              <button key={s} className={'tab' + (statusFilter === s ? ' active' : '')}
                onClick={() => { setStatusFilter(s); resetPage(); }}>
                {s === 'open' ? 'Open' : s === 'closed' ? 'Closed' : 'All'}
              </button>
            ))}
          </div>
          <select className="inp" value={filters.service} onChange={(e) => { setFilters({ ...filters, service: e.target.value }); resetPage(); }}>
            <option value="all">all services</option>
            {SERVICES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select className="inp" value={filters.state} onChange={(e) => { setFilters({ ...filters, state: e.target.value }); resetPage(); }}>
            {STATES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select className="inp" value={filters.severity} onChange={(e) => { setFilters({ ...filters, severity: e.target.value }); resetPage(); }}>
            <option value="all">all severities</option>
            {['SEV1', 'SEV2', 'SEV3'].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <span className="muted" style={{ alignSelf: 'center' }}>{filtered.length} matching</span>
        </div>
      </div>

      <div className="feed-list inbox-list">
        {pageItems.length === 0 && <div className="muted">No ServiceNow tickets match the filters.</div>}
        {pageItems.map((t) => (
          <button key={t.sys_id} className="feed-item" onClick={() => open(t)}>
            <div className="feed-item-head">
              <span className="feed-item-num">{t.ticket_number}</span>
              <span className={`sev sev-${t.severity.toLowerCase()}`}>{t.severity}</span>
              <span className="status">{t.state}</span>
              {t.incident_status ? (
                <span className={`status status-${t.incident_status.toLowerCase()}`}>
                  {t.incident_status}
                </span>
              ) : (
                <span className="status" style={{ border: '1px dashed #f59e0b', color: '#f59e0b', fontWeight: 600 }}>
                  ⚡ Ingest & Remediate
                </span>
              )}
              {t.incident_id && <span className="feed-item-ref">{t.ticket_number}</span>}
              <span className="muted" style={{ marginLeft: 'auto' }}>{new Date(t.updated_at).toLocaleTimeString()}</span>
            </div>
            <div className="feed-item-svc">{t.service_id} · {t.priority}</div>
            <div className="feed-item-sym">{t.short_description}</div>
            {t.work_notes && <div className="feed-item-sym" style={{ color: 'var(--green)' }}>{t.work_notes}</div>}
          </button>
        ))}
      </div>
      {totalPages > 1 && (
        <div className="pager sticky">
          <button className="btn" disabled={page <= 1} onClick={() => setPage(page - 1)}>‹ prev</button>
          <span className="muted">page {page} / {totalPages} ({filtered.length} tickets)</span>
          <button className="btn" disabled={page >= totalPages} onClick={() => setPage(page + 1)}>next ›</button>
        </div>
      )}
    </div>
  );
}
