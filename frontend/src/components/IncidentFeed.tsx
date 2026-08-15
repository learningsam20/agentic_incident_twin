import { useEffect, useMemo, useRef, useState } from 'react';
import { useStore, incNum, matchesFilter, type IncidentFilter } from '../store';

const FILTERS: { key: IncidentFilter; label: string }[] = [
  { key: 'open', label: 'Open' },
  { key: 'closed', label: 'Closed' },
  { key: 'all', label: 'All' },
];

export const FEED_PAGE_SIZE = 15;

export default function IncidentFeed() {
  const incidents = useStore((s) => s.incidents);
  const selectedId = useStore((s) => s.selectedIncidentId);
  const filter = useStore((s) => s.incidentFilter);
  const setFilter = useStore((s) => s.setIncidentFilter);
  const openDetail = useStore((s) => s.openDetail);
  const feedFocus = useStore((s) => s.feedFocus);
  const setFeedFocus = useStore((s) => s.setFeedFocus);
  const [page, setPage] = useState(0);
  const [service, setService] = useState('');
  const [severity, setSeverity] = useState('');
  const activeRef = useRef<HTMLButtonElement | null>(null);

  const services = useMemo(() => [...new Set(incidents.map((i) => i.service_id))].sort(), [incidents]);
  const severities = useMemo(() => [...new Set(incidents.map((i) => i.severity))].sort(), [incidents]);

  const visible = useMemo(() => incidents.filter((i) =>
    matchesFilter(i, filter) &&
    (!service || i.service_id === service) &&
    (!severity || i.severity === severity)
  ), [incidents, filter, service, severity]);

  const totalPages = Math.max(1, Math.ceil(visible.length / FEED_PAGE_SIZE));
  const pageItems = visible.slice(page * FEED_PAGE_SIZE, (page + 1) * FEED_PAGE_SIZE);
  const countFor = (f: IncidentFilter) =>
    incidents.filter((i) => matchesFilter(i, f) && (!service || i.service_id === service) && (!severity || i.severity === severity)).length;

  // An external selection (typeahead search) asks the feed to surface a specific
  // incident: flip to the page that contains it, then clear the request.
  useEffect(() => {
    if (!feedFocus) return;
    const idx = visible.findIndex((i) => i.incident_id === feedFocus);
    if (idx >= 0) setPage(Math.floor(idx / FEED_PAGE_SIZE));
    setFeedFocus(null);
  }, [feedFocus, visible, setFeedFocus]);

  useEffect(() => {
    activeRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, [selectedId, page, filter]);

  return (
    <div className="panel feed">
      <div className="panel-title">Incident Feed</div>
      <div className="feed-tabs">
        {FILTERS.map((f) => (
          <button key={f.key} className={'tab' + (filter === f.key ? ' active' : '')} onClick={() => { setFilter(f.key); setPage(0); }}>
            {f.label}
            <span className="muted"> ({countFor(f.key)})</span>
          </button>
        ))}
      </div>
      <div className="btn-row" style={{ marginTop: 0, marginBottom: 8 }}>
        <select className="inp" value={service} onChange={(e) => { setService(e.target.value); setPage(0); }}>
          <option value="">all services</option>
          {services.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select className="inp" value={severity} onChange={(e) => { setSeverity(e.target.value); setPage(0); }}>
          <option value="">all severities</option>
          {severities.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <span className="muted" style={{ alignSelf: 'center' }}>{visible.length} shown</span>
      </div>
      {visible.length === 0 && <div className="muted">No incidents. Run <code>bash scripts/inject_incident.sh</code> or start the load generator.</div>}
      <div className="feed-list">
        {pageItems.map((inc) => (
          <button
            key={inc.incident_id}
            ref={inc.incident_id === selectedId ? activeRef : null}
            className={'feed-item' + (inc.incident_id === selectedId ? ' active' : '')}
            onClick={() => openDetail(inc.incident_id)}
          >
            <div className="feed-item-head">
              <span className="feed-item-num">{incNum(inc)}</span>
              <span className={`sev sev-${inc.severity.toLowerCase()}`}>{inc.severity}</span>
              <span className={`status status-${inc.status.toLowerCase()}`}>{inc.status}</span>
              <span className="muted" style={{ marginLeft: 'auto' }}>{new Date(inc.created_at).toLocaleTimeString()}</span>
            </div>
            <div className="feed-item-svc">
              {inc.service_id}
              {inc.source === 'servicenow' && <span className="feed-item-ref"> · ServiceNow</span>}
              <span className="feed-item-ref" style={{ float: 'right', display: 'inline-flex', alignItems: 'center', gap: 4 }} title="View details">
                <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" strokeWidth="1.8"
                  strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                  <circle cx="12" cy="12" r="3" />
                </svg>
              </span>
            </div>
            <div className="feed-item-sym">{inc.symptom_description}</div>
          </button>
        ))}
      </div>
      {totalPages > 1 && (
        <div className="pager sticky">
          <button className="btn" disabled={page <= 0} onClick={() => setPage(page - 1)}>‹ prev</button>
          <span className="muted">page {page + 1} / {totalPages} ({visible.length} incidents)</span>
          <button className="btn" disabled={page >= totalPages - 1} onClick={() => setPage(page + 1)}>next ›</button>
        </div>
      )}
    </div>
  );
}
