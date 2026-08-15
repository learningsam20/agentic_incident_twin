import { useEffect, useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { apiGet } from '../api';
import { useStore } from '../store';

interface Span {
  span_id: string;
  trace_id: string;
  parent_span_id: string | null;
  node: string;
  name: string;
  kind: string;
  status: string;
  duration_ms: number | null;
  attributes: Record<string, any>;
  started_at: string;
}

interface ToolLog {
  node: string;
  tool: string | null;
  level: string;
  message: string;
  attributes: Record<string, any>;
  ts: string;
}

interface AgentTelemetry {
  workflow_id: string;
  incident_id: string | null;
  service_id: string | null;
  incident_status: string | null;
  spans: Span[];
  logs: ToolLog[];
  metrics: Record<string, [number, number][]>;
  metric_summary: Record<string, any>;
}

type Tab = 'spans' | 'logs' | 'metrics';

export default function AgentTrace() {
  const workflows = useStore((s) => s.workflows);
  const selectedId = useStore((s) => s.selectedIncidentId);
  const wf = workflows.find((w) => w.incident_id === selectedId) || workflows[0];
  const [data, setData] = useState<AgentTelemetry | null>(null);
  const [tab, setTab] = useState<Tab>('spans');

  useEffect(() => {
    if (!wf) {
      setData(null);
      return;
    }
    let alive = true;
    const load = () =>
      apiGet<AgentTelemetry>(`/api/workflows/${wf.workflow_id}/telemetry`)
        .then((d) => alive && setData(d))
        .catch(() => {});
    load();
    const timer = setInterval(load, 3000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [wf?.workflow_id]);

  if (!wf || !data) {
    return <div className="panel"><div className="panel-title">Agent Run Telemetry</div><div className="muted">No active workflow - trigger an incident to inspect the agent run.</div></div>;
  }

  const depths = new Map<string, number>();
  const children = new Map<string | null, Span[]>();
  for (const s of data.spans) {
    const arr = children.get(s.parent_span_id) || [];
    arr.push(s);
    children.set(s.parent_span_id, arr);
  }
  const walk = (parent: string | null, depth: number) => {
    for (const s of children.get(parent) || []) {
      depths.set(s.span_id, depth);
      walk(s.span_id, depth + 1);
    }
  };
  walk(null, 0);

  const dur = data.metrics['request.duration'] || [];
  const chartOption = {
    backgroundColor: 'transparent',
    tooltip: { trigger: 'axis' },
    grid: { left: 44, right: 16, top: 24, bottom: 24 },
    xAxis: { type: 'time' },
    yAxis: { type: 'value', name: 'ms' },
    series: [{
      name: 'request.duration',
      type: 'line',
      showSymbol: false,
      smooth: true,
      data: dur,
      lineStyle: { color: '#f5a623', width: 1.5 },
      areaStyle: { color: 'rgba(245,166,35,0.08)' },
      itemStyle: { color: '#f5a623' },
    }],
  };

  return (
    <div className="panel agent-trace">
      <div className="panel-title">
        Agent Run Telemetry
        {data.service_id && <span className="affected">service: {data.service_id} · {data.incident_status} · incident-window metrics</span>}
      </div>
      <div className="melt-tabs">
        {(['spans', 'logs', 'metrics'] as Tab[]).map((t) => (
          <button key={t} className={`tab${tab === t ? ' active' : ''}`} onClick={() => setTab(t)}>
            {t.toUpperCase()} {t === 'spans' ? data.spans.length : t === 'logs' ? data.logs.length : dur.length}
          </button>
        ))}
      </div>
      <div className="melt-body">
        {tab === 'spans' && (
          <div className="trace-list">
            <div className="muted" style={{ padding: '2px 0 6px' }}>Agent node executions; tool calls (CLIENT) hang off their parent span.</div>
            {data.spans.length === 0 && <div className="muted">No agent spans yet.</div>}
            {data.spans.map((s) => {
              const isTool = s.kind === 'CLIENT';
              return (
                <div key={s.span_id} className="agent-span" style={{ paddingLeft: 8 + (depths.get(s.span_id) || 0) * 18 }}>
                  <span className={`mem-oc ${s.status === 'OK' ? 'success' : s.status === 'ERROR' ? 'failed' : 'waiting'}`}>{s.status}</span>
                  {isTool && <span className="agent-kind tool">tool</span>}
                  <span className={`agent-kind ${isTool ? '' : 'root'}`}>{isTool ? s.name.replace(/^tool\./, '') : s.name}</span>
                  <span className="muted">{s.node}</span>
                  <span className="agent-dur">{s.duration_ms != null ? `${s.duration_ms}ms` : '…'}</span>
                </div>
              );
            })}
          </div>
        )}
        {tab === 'logs' && (
          <div className="log-list">
            <div className="muted" style={{ padding: '2px 0 6px' }}>Tool execution + agent log lines recorded by the workflow.</div>
            {data.logs.length === 0 && <div className="muted">No tool executions recorded yet.</div>}
            {data.logs.slice().reverse().map((l, i) => (
              <div key={i} className={`log-line log-${(l.level || 'info').toLowerCase()}`}>
                <span className="log-sev">{l.tool || l.node}</span>
                <span className="log-body">{l.message}</span>
                <span className="log-ts">{new Date(l.ts).toLocaleTimeString()}</span>
              </div>
            ))}
          </div>
        )}
        {tab === 'metrics' && (
          dur.length === 0 ? <div className="muted">No correlated app metrics for this incident window.</div> :
          <ReactECharts option={chartOption} style={{ height: 180, width: '100%' }} notMerge />
        )}
      </div>
    </div>
  );
}
