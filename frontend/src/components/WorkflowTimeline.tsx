import { useStore, NODES, incNum, effectiveIncident } from '../store';

export default function WorkflowTimeline() {
  const workflows = useStore((s) => s.workflows);
  const incidents = useStore((s) => s.incidents);
  const selectedId = useStore((s) => s.selectedIncidentId);
  const eff = effectiveIncident(incidents, selectedId);
  const wf = eff ? workflows.find((w) => w.incident_id === eff.incident_id) : undefined;

  if (!wf) return <div className="muted">No workflow checkpoint for this incident yet. Trigger an incident to see the durable agent timeline.</div>;

  const incident = incidents.find((i) => i.incident_id === wf.incident_id);
  const currentIdx = NODES.indexOf(wf.current_node);
  const outputs = wf.agent_payload || {};
  const remedFailed = outputs.remediation?.outcome === 'FAILED';
  const cpState = remedFailed ? 'failed' : wf.status === 'WAITING_APPROVAL' ? 'waiting' : wf.status === 'COMPLETED' ? 'done' : wf.status === 'REJECTED' ? 'failed' : 'running';

  return (
    <div>
      <div className="timeline">
        {NODES.map((node, i) => {
          const activeStatuses = ['DETECTED', 'RUNNING', 'REMEDIATING', 'RESUMED'];
          const done = i < currentIdx || outputs[node];
          const running = i === currentIdx && activeStatuses.includes(wf.status);
          const waiting = i === currentIdx && wf.status === 'WAITING_APPROVAL';
          const failed = node === 'remediation' && remedFailed;
          const cls = failed ? 'failed' : done ? 'done' : running ? 'running' : waiting ? 'waiting' : 'pending';
          return (
            <div key={node} className={`tl-step ${cls}`}>
              <div className="tl-dot" />
              <div className="tl-name">{node}</div>
              <div className="tl-meta">
                {done && outputs[node] ? summary(node, outputs[node]) : cls}
              </div>
            </div>
          );
        })}
      </div>
      <div className={`tl-checkpoint ${cpState}`}>
        <span className="tl-cp-key">checkpoint</span>
        <span className="tl-cp-val">{wf.status}</span>
        <span className="tl-cp-meta">
          {incident ? `incident ${incNum(incident)}` : wf.workflow_id.slice(0, 8)} · {new Date(wf.last_updated).toLocaleTimeString()}
        </span>
      </div>
      {wf.status === 'FAILED' && (
        <div style={{ marginTop: 8, padding: '8px 12px', background: 'rgba(255,90,72,0.1)', border: '1px solid var(--danger)', borderRadius: 6, fontSize: 11, color: 'var(--danger)' }}>
          <b>Execution Failed:</b> {outputs.error || outputs.remediation?.error || 'Step validation error'}
        </div>
      )}
      {wf.status === 'REJECTED' && (
        <div style={{ marginTop: 8, padding: '8px 12px', background: 'rgba(245,166,35,0.1)', border: '1px solid #f5a623', borderRadius: 6, fontSize: 11, color: '#f5a623' }}>
          <b>Workflow Halted:</b> Remediation script was rejected by human operator.
        </div>
      )}
    </div>
  );
}

function summary(node: string, out: any): string {
  switch (node) {
    case 'context':
      return `blast: ${(out.blast_radius || []).join(',') || 'self'}`;
    case 'memory':
      return `${(out.episodic || []).length} episodic · ${(out.semantic?.learned_facts || []).length} facts · ${out.avoided_failed ? 'avoided FAILED' : '—'}`;
    case 'diagnosis':
      return `${out.confidence} conf`;
    case 'approval':
      return out.human_approved ? 'approved' : out.human_override ? 'approved w/ override' : 'awaiting';
    case 'remediation':
      return out.outcome || '—';
    default:
      return '✓';
  }
}
