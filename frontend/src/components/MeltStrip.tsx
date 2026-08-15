import { useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { useStore, incNum } from '../store';

type Tab = 'metrics' | 'logs' | 'traces';

const META: Record<string, { label: string; unit: string }> = {
  'request.duration': { label: 'request latency', unit: 'ms' },
  'http.server.request.count': { label: 'HTTP requests', unit: '' },
  'http.server.request.error': { label: 'HTTP errors', unit: '' },
  'order.count': { label: 'orders placed', unit: '' },
  'cart.active': { label: 'active carts', unit: '' },
  'nodejs.eventloop.utilization': { label: 'eventloop utilization', unit: '' },
  'nodejs.eventloop.time': { label: 'eventloop time', unit: 'ms' },
  'nodejs.eventloop.delay.min': { label: 'eventloop delay (min)', unit: 'ms' },
  'nodejs.eventloop.delay.mean': { label: 'eventloop delay (mean)', unit: 'ms' },
  'nodejs.eventloop.delay.max': { label: 'eventloop delay (max)', unit: 'ms' },
  'nodejs.eventloop.delay.p50': { label: 'eventloop delay (p50)', unit: 'ms' },
  'nodejs.eventloop.delay.p90': { label: 'eventloop delay (p90)', unit: 'ms' },
  'nodejs.eventloop.delay.p99': { label: 'eventloop delay (p99)', unit: 'ms' },
  'nodejs.eventloop.delay.stddev': { label: 'eventloop delay (stddev)', unit: 'ms' },
  'db.client.operation.duration': { label: 'db operation duration', unit: 'ms' },
  'http.client.request.duration': { label: 'http client duration', unit: 'ms' },
  // Database tier (checkout-db)
  'db.disk.utilization': { label: 'disk space utilization', unit: '%' },
  'db.pool.utilization': { label: 'connection pool utilization', unit: '%' },
  'db.query.latency': { label: 'query latency', unit: 'ms' },
  'db.connections.active': { label: 'active connections', unit: '' },
  'db.transaction.retries': { label: 'transaction retries', unit: '' },
  // Inventory service
  'inventory.replication.lag': { label: 'replication lag', unit: 's' },
  'inventory.sync.queue_size': { label: 'sync queue size', unit: '' },
  // Ledger service
  'ledger.tx.duration': { label: 'tx duration', unit: 'ms' },
  'ledger.deadlock.count': { label: 'deadlock count', unit: '' },
  'ledger.batch.records_processed': { label: 'batch records processed', unit: '' },
  // API Gateway
  'gateway.ingress.requests': { label: 'ingress requests', unit: '' },
  'gateway.5xx.rate': { label: '5xx error rate', unit: '%' },
  'gateway.upstream.latency': { label: 'upstream latency', unit: 'ms' },
  // Web storefront
  'storefront.page.load_time': { label: 'page load time', unit: 'ms' },
  'cdn.cache.hit_ratio': { label: 'CDN cache hit ratio', unit: '%' },
  'storefront.active_visitors': { label: 'active visitors', unit: '' },
};

function meta(name: string) {
  if (!name) return { label: '—', unit: '' };
  return META[name] || { label: name.replace(/\./g, ' · '), unit: name.endsWith('duration') || name.includes('eventloop.time') ? 'ms' : '' };
}

function fmt(v: number | undefined, unit: string): string {
  if (v === undefined || Number.isNaN(v)) return '—';
  return `${v.toLocaleString(undefined, { maximumFractionDigits: 1 })}${unit ? ' ' + unit : ''}`;
}

export default function MeltStrip() {
  const [tab, setTab] = useState<Tab>('metrics');
  const [selected, setSelected] = useState<string | null>(null);
  const telemetry = useStore((s) => s.telemetry);
  const summary = useStore((s) => s.telemetrySummary);
  const impactedLive = useStore((s) => s.impacted);
  const telemetryService = useStore((s) => s.telemetryService);
  const logs = useStore((s) => s.logs);
  const traces = useStore((s) => s.traces);
  const incidents = useStore((s) => s.incidents);
  const selectedId = useStore((s) => s.selectedIncidentId);

  const incident = incidents.find((i) => i.incident_id === selectedId) || incidents.find((i) => i.service_id === telemetryService) || incidents[0];
  const svc = telemetryService || incident?.service_id || '?';

  // Impacted metrics = those currently violating the alarm rules (backend) plus
  // whatever the incident's alarm points at.
  const impacted = new Set<string>(impactedLive);
  const sym = (incident?.symptom_description || '').toLowerCase();
  if (/error.?rate|error_rate|errors/.test(sym)) {
    impacted.add('http.server.request.error');
    impacted.add('http.server.request.count');
  }
  if (/p99|latency|slow|spike|request.duration/.test(sym)) impacted.add('request.duration');

  const names = Object.keys(telemetry);
  const active = names.length ? (selected && names.includes(selected) ? selected : (names.find((n) => impacted.has(n)) || names[0])) : '';

  const series = telemetry[active] || [];
  const activeMeta = meta(active);
  const vals = series.map((p) => p[1]).filter((v) => Number.isFinite(v));
  const p99 = vals.length ? vals.slice().sort((a, b) => a - b)[Math.min(vals.length - 1, Math.floor(0.99 * vals.length))] : undefined;
  const max = vals.length ? Math.max(...vals) : undefined;
  const avg = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : undefined;

  const isHistorical = !!(incident && ['RESOLVED', 'CLOSED', 'FAILED', 'REJECTED'].includes(incident.status) && !telemetryService);
  const isResolved = !!(incident && ['RESOLVED', 'CLOSED'].includes(incident.status));
  const isImpactedActive = impacted.has(active);
  const isCorrectedActive = isHistorical && isResolved && isImpactedActive;

  const chartOption = {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 16, top: 24, bottom: 24 },
    xAxis: { type: 'time' },
    yAxis: { type: 'value', name: activeMeta.unit },
    series: [
      {
        name: active,
        type: 'line',
        showSymbol: false,
        smooth: true,
        data: series.map((p) => [p[0] * 1000, p[1]]),
        lineStyle: { color: isCorrectedActive ? '#00c48d' : isImpactedActive ? '#ff5a48' : '#00c48d', width: 2 },
        itemStyle: { color: isCorrectedActive ? '#00c48d' : isImpactedActive ? '#ff5a48' : '#00c48d' },
        areaStyle: { color: isCorrectedActive ? 'rgba(0,196,141,0.12)' : isImpactedActive ? 'rgba(255,90,72,0.12)' : 'rgba(0,196,141,0.06)' },
      },
    ],
  };

  return (
    <div className="panel melt">
      <div className="panel-title">
        {isHistorical ? (
          <>
            Historical Telemetry Replay · {svc}
            <span className="muted"> (Incident {incident ? incNum(incident) : ''} · {incident?.status})</span>
          </>
        ) : (
          <>
            Live App Telemetry · {svc}
            <span className="muted"> (MELT from target app, rolling window)</span>
          </>
        )}
        {telemetryService && <button className="btn small" style={{ marginLeft: 8 }} onClick={() => useStore.getState().setTelemetryService(null)}>clear node selection</button>}
      </div>
      <div className="melt-tabs">
        {(['metrics', 'logs', 'traces'] as Tab[]).map((t) => (
          <button key={t} className={`tab${tab === t ? ' active' : ''}`} onClick={() => setTab(t)}>
            {t.toUpperCase()}
          </button>
        ))}
        <span className="melt-summary">
          {isHistorical ? (
            <span style={{ color: isResolved ? 'var(--ok, #00c48d)' : 'var(--warn)' }}>
              {isResolved ? '✓ Incident remediated & verified healthy' : `Incident state: ${incident?.status}`}
            </span>
          ) : (
            `p99 ${summary['request.duration']?.p99 ?? '—'}ms · err ${summary['http.server.request.error']?.count ?? 0} / ${summary['http.server.request.count']?.count ?? 0}`
          )}
        </span>
      </div>
      <div className="melt-body">
        {tab === 'metrics' && (
          <>
            <div className="metric-tiles">
              {names.length === 0 && <div className="muted">No metrics available for {svc}.</div>}
              {names.map((name) => {
                const m = meta(name);
                const s = telemetry[name] || [];
                const v = s.map((p) => p[1]).filter((x) => Number.isFinite(x));
                const p = v.length ? v.slice().sort((a, b) => a - b)[Math.min(v.length - 1, Math.floor(0.99 * v.length))] : undefined;
                const mx = v.length ? Math.max(...v) : undefined;
                const isImp = impacted.has(name);
                const isCorrected = isHistorical && isResolved && isImp;
                const lastVal = v.length ? v[v.length - 1] : undefined;
                const displayVal = isCorrected ? lastVal : p;
                return (
                  <button
                    key={name}
                    className={`metric-tile${isImp ? (isCorrected ? ' resolved-green' : ' impacted') : ''}${active === name ? ' selected' : ''}`}
                    style={isCorrected ? { borderColor: 'rgba(0,196,141,0.6)', background: 'rgba(0,196,141,0.06)' } : undefined}
                    onClick={() => setSelected(name)}
                    title={name}
                  >
                    <div className="metric-name">
                      <span className="metric-name-text">{m.label}</span>
                      {isImp && (
                        <span
                          className="chip"
                          style={isCorrected ? { background: 'rgba(0,196,141,0.2)', color: '#00c48d', border: '1px solid #00c48d' } : undefined}
                        >
                          {isCorrected ? 'RESOLVED · RESTORED' : 'IMPACTED'}
                        </span>
                      )}
                    </div>
                    <div className="metric-big" style={isCorrected ? { color: '#00c48d' } : undefined}>
                      {fmt(displayVal, m.unit)}
                    </div>
                    <div className="metric-meta">
                      {isCorrected ? (
                        <span style={{ color: '#00c48d' }}>corrected {fmt(lastVal, m.unit)} (peak {fmt(mx, m.unit)})</span>
                      ) : (
                        `max ${fmt(mx, m.unit)} · n ${s.length}`
                      )}
                    </div>
                  </button>
                );
              })}
            </div>
            <div className="metric-chart">
              <div className="metric-chart-title">
                {meta(active).label}
                {impacted.has(active) && (
                  <span
                    className="chip"
                    style={isHistorical && isResolved ? { background: 'rgba(0,196,141,0.18)', color: '#00c48d', border: '1px solid #00c48d' } : undefined}
                  >
                    {isHistorical && isResolved ? 'IMPACTED · RESOLVED' : 'IMPACTED'}
                  </span>
                )}
                <span className="muted"> · p99 {fmt(p99, activeMeta.unit)} · avg {fmt(avg, activeMeta.unit)}</span>
              </div>
              <ReactECharts option={chartOption} style={{ height: 140, width: '100%' }} notMerge />
            </div>
          </>
        )}
        {tab === 'logs' && (
          <div className="log-list">
            {logs.filter((l) => !svc || svc === '?' || !l.service || l.service === svc || (l.attributes && l.attributes['service.name'] === svc)).length === 0 && (
              <div className="muted">No logs recorded yet for {svc}.</div>
            )}
            {logs
              .filter((l) => !svc || svc === '?' || !l.service || l.service === svc || (l.attributes && l.attributes['service.name'] === svc))
              .slice()
              .reverse()
              .map((l, i) => (
                <div key={i} className={`log-line log-${(l.severity || 'INFO').toLowerCase()}`}>
                  <span className="log-sev">{l.severity || 'INFO'}</span>
                  <span className="log-body">{l.body}</span>
                  <span className="log-ts">{new Date(l.ts).toLocaleTimeString()}</span>
                </div>
              ))}
          </div>
        )}
        {tab === 'traces' && (
          <div className="trace-list">
            {traces.filter((t) => !svc || svc === '?' || !t.service || t.service === svc || (t.attributes && t.attributes['service.name'] === svc)).length === 0 && (
              <div className="muted">No traces recorded yet for {svc}.</div>
            )}
            {traces
              .filter((t) => !svc || svc === '?' || !t.service || t.service === svc || (t.attributes && t.attributes['service.name'] === svc))
              .slice()
              .reverse()
              .map((t, i) => (
                <div key={i} className="trace-line">
                  <span className={`mem-oc ${t.status === 2 ? 'failed' : 'success'}`}>{t.status === 2 ? 'ERR' : 'OK'}</span>
                  <span>{t.name}</span>
                  <span className="muted">{t.durationMs}ms</span>
                  <code className="muted">{(t.traceId || '').slice(0, 10)}</code>
                </div>
              ))}
          </div>
        )}
      </div>
    </div>
  );
}
