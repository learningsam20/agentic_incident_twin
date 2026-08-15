import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { apiPost } from '../api';
import { useStore, incNum, isOpenStatus, effectiveIncident } from '../store';
import IncidentFeed from './IncidentFeed';
import ServiceMap from './ServiceMap';
import WorkflowTimeline from './WorkflowTimeline';
import ApprovalCard from './ApprovalCard';
import MeltStrip from './MeltStrip';
import AgentTrace from './AgentTrace';

export default function CommandCenter() {
  const navigate = useNavigate();
  const incidents = useStore((s) => s.incidents);
  const selectedId = useStore((s) => s.selectedIncidentId);
  const openDetail = useStore((s) => s.openDetail);
  const setIncidentFilter = useStore((s) => s.setIncidentFilter);
  const setFeedFocus = useStore((s) => s.setFeedFocus);
  const setPendingQuestion = useStore((s) => s.setPendingQuestion);
  const selected = effectiveIncident(incidents, selectedId);
  const [ask, setAsk] = useState('');
  const [askFocus, setAskFocus] = useState(false);

  const suggestions = ask.trim()
    ? incidents
        .filter((i) =>
          incNum(i).toLowerCase().includes(ask.toLowerCase()) ||
          i.service_id.toLowerCase().includes(ask.toLowerCase()) ||
          (i.symptom_description || '').toLowerCase().includes(ask.toLowerCase())
        )
        .slice(0, 6)
    : [];

  // Pick an incident from the search bar: jump to the Command Center feed tab
  // that shows it (open/closed), highlight it, and open the side panel so the
  // middle column is clearly correlated to this incident.
  const focusIncident = (id: string) => {
    const inc = incidents.find((i) => i.incident_id === id);
    if (!inc) return;
    setIncidentFilter(isOpenStatus(inc.status) ? 'open' : 'closed');
    setFeedFocus(id);
    openDetail(id);
    setAsk('');
    navigate('/');
  };

  const submitAsk = () => {
    if (!ask.trim()) return;
    setPendingQuestion(ask.trim());
    setAsk('');
    navigate('/query');
  };

  return (
    <div className="cc">
      <aside className="col-left">
        <div className="panel" style={{ padding: 8, position: 'relative' }}>
          <div className="section-label" style={{ margin: 0, marginBottom: 4 }}>Ask the agent or find an incident</div>
          <input
            className="inp" style={{ width: '100%' }} value={ask}
            onChange={(e) => setAsk(e.target.value)}
            onFocus={() => setAskFocus(true)}
            onBlur={() => setTimeout(() => setAskFocus(false), 150)}
            onKeyDown={(e) => { if (e.key === 'Enter') submitAsk(); }}
            placeholder="ask (Enter → Cockroach chat) · or search INC#, service, symptom"
          />
          {askFocus && suggestions.length > 0 && (
            <div className="panel" style={{ position: 'absolute', left: 8, right: 8, zIndex: 25, padding: 6, marginTop: 4 }}>
              {suggestions.map((i) => (
                <button key={i.incident_id} className="feed-item" style={{ width: '100%', marginBottom: 4 }}
                  onMouseDown={(e) => { e.preventDefault(); focusIncident(i.incident_id); }}>
                  <div className="feed-item-head">
                    <span className="feed-item-num">{incNum(i)}</span>
                    <span className="feed-item-svc">{i.service_id}</span>
                    <span className={`status status-${i.status.toLowerCase()}`}>{i.status}</span>
                  </div>
                  <div className="feed-item-sym">{i.symptom_description}</div>
                </button>
              ))}
            </div>
          )}
        </div>
        <IncidentFeed />
      </aside>
      <main className="col-center">
        <section className="panel map-panel">
          <div className="panel-title">
            Service Impact Map
            {selected && <span className="affected">affected: {selected.service_id} · <b className="mono">{incNum(selected)}</b></span>}
          </div>
          <ServiceMap affectedService={selected?.service_id} />
        </section>
        <section className="panel">
          <div className="panel-title">Durable Agent Workflow (checkpoint)</div>
          <WorkflowTimeline />
        </section>
        <MeltStrip />
        <AgentTrace />
      </main>
      <aside className="col-right">
        <ApprovalCard />
      </aside>
    </div>
  );
}
