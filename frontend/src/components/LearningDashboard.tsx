import { useState } from 'react';
import ReactECharts from 'echarts-for-react';
import { apiGet } from '../api';
import { useStore, incNum } from '../store';
import { memoryProse } from '../memtext';

export default function LearningDashboard() {
  const learning = useStore((s) => s.learning);
  const incidents = useStore((s) => s.incidents);
  const openDetail = useStore((s) => s.openDetail);
  const [memQ, setMemQ] = useState('');
  const [mem, setMem] = useState<any>(null);
  const [memBusy, setMemBusy] = useState(false);
  const [err, setErr] = useState('');

  const askMem = async () => {
    setMemBusy(true);
    try {
      const svc = 'checkout-api';
      setMem(memQ.trim() ? await apiGet(`/api/memory?service_id=${svc}&q=${encodeURIComponent(memQ.trim())}`) : await apiGet(`/api/memory?service_id=${svc}`));
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setMemBusy(false);
    }
  };

  const byService: any[] = learning?.by_service || [];
  const services = [...new Set(byService.map((b: any) => b.service_id))];
  const outcomeOf = (s: string, outcome: string) =>
    byService.find((b: any) => b.service_id === s && b.outcome === outcome)?.n ?? 0;
  const chartOption = {
    backgroundColor: 'transparent',
    tooltip: {},
    grid: { left: 60, right: 20, top: 20, bottom: 30 },
    xAxis: { type: 'category', data: services },
    yAxis: { type: 'value', name: 'incidents' },
    series: [
      { name: 'SUCCESS', type: 'bar', stack: 'm', data: services.map((s) => outcomeOf(s, 'SUCCESS')), itemStyle: { color: '#00c48d' } },
      { name: 'FAILED', type: 'bar', stack: 'm', data: services.map((s) => outcomeOf(s, 'FAILED')), itemStyle: { color: '#ff5a48' } },
    ],
  };

  const cards = [
    { label: 'Memories stored', value: learning?.memory_total ?? '—' },
    { label: 'Successful outcomes', value: learning?.memory_success ?? '—' },
    { label: 'Avoidance rate', value: `${learning?.avoidance_rate ?? 0}%` },
    { label: 'Incidents resolved', value: learning?.incidents_resolved ?? '—' },
    { label: 'Incidents open', value: learning?.incidents_open ?? '—' },
  ];

  const rules: any[] = learning?.learned_rules || [];

  const memProse = memoryProse(mem);

  return (
    <div className="dash">
      <div className="cards">
        {cards.map((c) => (
          <div key={c.label} className="card">
            <div className="card-value">{c.value}</div>
            <div className="card-label">{c.label}</div>
          </div>
        ))}
      </div>

      <div className="panel">
        <div className="panel-title">Outcomes written back to incident_memory (agent learning)</div>
        <ReactECharts option={chartOption} style={{ height: 240 }} notMerge />
      </div>

      <div className="panel">
        <div className="panel-title">Learned rules &amp; rationale</div>
        {rules.length === 0 && <div className="muted">No learned rules yet - remediated incidents become memory that later incidents reuse.</div>}
        <div className="cards" style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(340px, 1fr))' }}>
          {rules.map((r) => (
            <div key={r.memory_id} className="card">
              <div className="feed-item-head">
                <span className={`mem-oc ${r.outcome.toLowerCase()}`}>{r.outcome}</span>
                <span className="feed-item-svc">{r.service_id}</span>
                <span className={`mem-oc ${r.kind === 'semantic' ? 'semantic' : 'success'}`}>{r.kind === 'semantic' ? 'fact' : 'episode'}</span>
                {r.confidence != null && <span className="mem-oc learned">{Math.round(r.confidence * 100)}%</span>}
                <span className="muted" style={{ marginLeft: 'auto' }}>{new Date(r.created_at).toLocaleString()}</span>
              </div>
              <div className="sym" style={{ margin: '4px 0', lineHeight: 1.4 }}>{r.symptom_description}</div>
              {r.resolution_script && <pre className="script" style={{ whiteSpace: 'pre-wrap' }}>{r.resolution_script}</pre>}
              <div className="muted" style={{ fontSize: 11, marginTop: 6 }}>why: {r.rationale}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="panel">
        <div className="panel-title">Agent memory - Recall (typed, similarity retrieval)</div>
        <div className="muted" style={{ fontSize: 11, marginBottom: 8 }}>
          Recalls what the agent learned and stored across incidents - episodes, facts, knowledge, historic context - for a
          service. For asking <b>raw questions over the data</b> (incidents / tickets / metrics tables), use the
          <b> Cockroach Query Agent </b> tab in the menu.
        </div>
        <div className="btn-row" style={{ marginTop: 0 }}>
          <input className="inp" style={{ flex: 3 }} value={memQ} onChange={(e) => setMemQ(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && askMem()}
            placeholder="recall query for checkout-api (leave empty for the type inventory)" />
          <button className="btn approve" disabled={memBusy} onClick={askMem}>{memBusy ? 'recalling…' : 'Recall'}</button>
        </div>
        {err && <div className="muted" style={{ color: 'var(--danger)', marginTop: 6 }}>{err}</div>}
        {mem && (
          <div style={{ marginTop: 10 }}>
            <div className="mem-types" style={{ marginBottom: 8 }}>
              <div className="mem-type"><div className="t">Episodic</div><div className="v">{mem.counts?.episodic ?? mem.episodic?.length ?? 0}</div></div>
              <div className="mem-type"><div className="t">Semantic</div><div className="v">{mem.counts?.semantic ?? mem.semantic?.learned_facts?.length ?? 0}</div></div>
              <div className="mem-type"><div className="t">Knowledge</div><div className="v">{mem.counts?.knowledge ?? mem.semantic?.knowledge_base?.length ?? 0}</div></div>
              <div className="mem-type"><div className="t">Historic 7d</div><div className="v">{mem.historic?.incidents_7d ?? mem.historic?.open_incidents ?? 0}</div></div>
            </div>
            {mem.recent_episodes && mem.recent_episodes.length > 0 && (
              <>
                <div className="section-label" style={{ marginTop: 0 }}>Most recent episodes</div>
                {mem.recent_episodes.slice(0, 5).map((h: any) => (
                  <div key={h.memory_id} className="mem-item">
                    <span className={`mem-oc ${(h.outcome || 'episode').toLowerCase()}`}>{h.outcome}</span>
                    <span style={{ overflowWrap: 'anywhere' }}>
                      On {h.created_at?.slice(0, 10)} for {h.service_id}, observed "{h.symptom}" executed "{h.resolution_script}".
                      {h.rationale ? ` ${h.rationale}` : ''}
                    </span>
                  </div>
                ))}
              </>
            )}
            {mem.contextual?.ci_health && (
              <div className="muted" style={{ marginBottom: 6 }}>
                CI {mem.contextual.service_id}: <span className={`ok-badge ${mem.contextual.ci_health.status.toLowerCase()}`}>{mem.contextual.ci_health.status}</span>
                <span className="ci-detail">{mem.contextual.ci_health.detail || ''}</span>
              </div>
            )}
            {memProse.rows.length > 0 && (
              <>
                <div className="section-label">Recall in plain language</div>
                {memProse.rows.map((r) => (
                  <div key={r.label} className="mem-item">
                    <span className="mem-oc learned">{r.label}</span>
                    <span style={{ overflowWrap: 'anywhere' }}>{r.text}</span>
                  </div>
                ))}
              </>
            )}
            {mem.episodic && mem.episodic.length > 0 && (
              <div className="section-label">Raw recalled episodes (vector similarity)</div>
            )}
            {mem.episodic?.map((h: any) => (
              <div key={h.memory_id} className="mem-item">
                <span className={`mem-oc ${h.outcome.toLowerCase()}`}>{h.outcome}</span>
                <span className="muted">{Math.round(h.similarity * 100)}% · {h.created_at?.slice(0, 10)}</span>
                <div className="muted">{h.symptom}</div>
                <code>{h.resolution_script}</code>
              </div>
            ))}
            {mem.semantic?.learned_facts?.map((f: any) => (
              <div key={f.fact_id} className="mem-item">
                <span className={`mem-oc ${(f.category || 'learned').toLowerCase()}`}>{f.confidence ? `${Math.round(f.confidence * 100)}%` : 'fact'}</span>
                <div>{f.fact}</div>
                {f.rationale && <div className="muted">why: {f.rationale}</div>}
              </div>
            ))}
            {mem.semantic?.knowledge_base?.map((k: any) => (
              <div key={k.kb_id} className="mem-item">
                <b>{k.title}</b> <span className="muted">· {Math.round(k.similarity * 100)}%</span>
                <div className="muted">{k.content}</div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="panel">
        <div className="panel-title">Recent incidents</div>
        <table className="tbl">
          <thead><tr><th>incident #</th><th>time</th><th>service</th><th>status</th><th>severity</th><th>symptom</th></tr></thead>
          <tbody>
            {incidents.slice(0, 15).map((i) => (
              <tr key={i.incident_id} style={{ cursor: 'pointer' }} onClick={() => openDetail(i.incident_id)}>
                <td className="mono">{incNum(i)}</td>
                <td>{new Date(i.created_at).toLocaleString()}</td>
                <td>{i.service_id}</td>
                <td><span className={`status status-${i.status.toLowerCase()}`}>{i.status}</span></td>
                <td>{i.severity}</td>
                <td className="sym">{i.symptom_description}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
