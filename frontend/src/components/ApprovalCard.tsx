import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { apiPost } from '../api';
import { useStore, effectiveIncident } from '../store';
import { factProse, episodicProse, pct } from '../memtext';

export default function ApprovalCard() {
  const navigate = useNavigate();
  const storeApproval = useStore((s) => s.approval);
  const workflows = useStore((s) => s.workflows);
  const incidents = useStore((s) => s.incidents);
  const selectedId = useStore((s) => s.selectedIncidentId);
  const setApproval = useStore((s) => s.setApproval);
  const selectIncident = useStore((s) => s.selectIncident);
  const openDetail = useStore((s) => s.openDetail);
  const [override, setOverride] = useState('');
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  const effectiveInc = effectiveIncident(incidents, selectedId);
  const selectedWf = workflows.find((w) => w.incident_id === effectiveInc?.incident_id);
  const approval = (selectedWf?.status === 'WAITING_APPROVAL' && selectedWf.agent_payload?.approval)
    ? selectedWf.agent_payload.approval
    : (storeApproval || workflows.find((w) => w.status === 'WAITING_APPROVAL' && w.agent_payload?.approval)?.agent_payload?.approval || null);

  if (!approval) {
    return (
      <div className="panel approval">
        <div className="panel-title">Human Approval Gateway</div>
        <div className="muted">No pending approval. The workflow pauses here in CockroachDB until a human decides.</div>
      </div>
    );
  }

  const related = approval.related;
  const same: any[] = Array.isArray(related?.same_root_cause) ? related.same_root_cause : [];
  const deps: any[] = Array.isArray(related?.dependency_impact) ? related.dependency_impact : [];
  const hasRelated = same.length > 0 || deps.length > 0;

  const openIncident = (id: string) => {
    selectIncident(id);
    openDetail(id);
    navigate('/');
  };

  const decide = async (decision: 'approve' | 'reject', cascade: boolean) => {
    setBusy(true);
    try {
      const body = { cascade, ...(decision === 'approve' && override.trim() ? { override_script: override.trim() } : {}) };
      await apiPost(`/api/workflows/${approval.workflow_id}/${decision}`, body);
      setConfirming(false);
    } catch {
      /* keep the card on failure */
    } finally {
      setBusy(false);
      setTimeout(() => setApproval(null), 1200);
    }
  };

  const memItems = (approval.retrieved_memories || []).map((m: any, i: number) => {
    const kind = m.kind === 'learned rule' ? 'rule' : m.kind || 'incident';
    const num = m.inc_num || m.external_ref || '';
    const score = m.distance != null ? pct(Math.max(0, 1 - m.distance)) : m.similarity != null ? pct(m.similarity) : '';
    const text = m.fact && !m.outcome ? factProse(m) : episodicProse(m);
    const clickable = !!(m.incident_id && num);
    return (
      <div
        key={i}
        className={'mem-item' + (clickable ? ' clickable' : '')}
        onClick={clickable ? () => openIncident(m.incident_id) : undefined}
        title={clickable ? `open incident ${num}` : undefined}
      >
        <span className={`mem-oc ${kind}`}>{kind}</span>
        {num && <span className="mem-num">{num}</span>}
        {score && <span className="mem-score">confidence {score}</span>}
        <span className="mem-text">{text}</span>
      </div>
    );
  });

  const overrides = approval.learned_overrides || [];

  return (
    <div className="panel approval live">
      <div className="panel-title">
        Human Approval Gateway <span className="pulse">●</span>
      </div>
      <div className="approval-svc">
        <span className="svc-name">{approval.service_id}</span>
        <span className="svc-sep">·</span>
        <span className="svc-sop">SOP: {approval.sop_name}</span>
        <span className="kv"><b>Confidence</b><span>{pct(approval.confidence)}</span></span>
        {approval.inc_num && <span className="kv"><b>Incident</b><span>{approval.inc_num}</span></span>}
      </div>
      <div className="approval-dx">{approval.diagnosis}</div>

      {hasRelated && (
        <div className="rel-note" style={{ marginTop: 4 }}>
          {same.length > 0 && (
            <div>
              <b>{same.length} other open incident(s)</b> on <b>{approval.service_id}</b> appear to share this root cause:
            </div>
          )}
          <div className="rel-list">
            {same.map((r) => (
              <button key={r.incident_id} className="rel-inc" onClick={() => openIncident(r.incident_id)} title={`open ${r.number}`}>
                <span className="rel-inc-num">{r.number}</span>
                <span className={`sev sev-${(r.severity || '').toLowerCase()}`}>{r.severity}</span>
                <span className={`status status-${(r.status || '').toLowerCase()}`}>{r.status}</span>
                <span className="rel-inc-sym">{r.symptom_description || r.service_id}</span>
                <span className="rel-inc-go">open ›</span>
              </button>
            ))}
          </div>
          {deps.length > 0 && <span> {deps.length} dependent CI(s) impacted{same.length ? '' : ':'}</span>}
          {deps.length > 0 && (
            <div className="rel-list">
              {deps.map((r) => (
                <button key={r.incident_id} className="rel-inc" onClick={() => openIncident(r.incident_id)} title={`open ${r.number}`}>
                  <span className="rel-inc-num">{r.number}</span>
                  <span className={`sev sev-${(r.severity || '').toLowerCase()}`}>{r.severity}</span>
                  <span className={`status status-${(r.status || '').toLowerCase()}`}>{r.status}</span>
                  <span className="rel-inc-sym">{r.symptom_description || r.service_id}</span>
                  <span className="rel-inc-go">open ›</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="section-label">Retrieved memory</div>
      <div className="mem-list">
        {memItems.length ? memItems : <div className="muted" style={{ fontSize: 11 }}>No matching history found. Enter an override command below and it will be stored as a learned concept after 3 successful executions.</div>}
        {approval.avoided_action && (
          <div className="mem-item avoided">
            <span className="mem-oc failed">avoided</span>
            <span className="mem-text">Do NOT repeat <code>{approval.avoided_action.resolution_script}</code> - it failed on "{approval.avoided_action.symptom}" before.</span>
          </div>
        )}
      </div>

      {overrides.length > 0 && (
        <>
          <div className="section-label">Learned from human overrides</div>
          <div className="mem-list">
            {overrides.map((o: any, i: number) => (
              <div key={i} className={'mem-item' + (o.promoted ? ' promoted' : '')}>
                <span className="mem-oc approval">approval</span>
                <span className="mem-score">{o.count}× · {pct(o.success_rate)} success</span>
                <span className="mem-text">
                  <code>{o.override_script}</code>
                  {o.promoted
                    ? ' — promoted: now proposed for future incidents.'
                    : ' — learning input: proposed once repeated a few times with high success.'}
                </span>
              </div>
            ))}
          </div>
        </>
      )}

      <div className="section-label">Proposed remediation — executable command</div>
      <pre className="script">{approval.recommended_script}</pre>
      {approval.params && (
        <div className="params">
          {Object.entries(approval.params).map(([k, v]) => (
            <span key={k} className="param"><em>{k}</em>={String(v)}</span>
          ))}
        </div>
      )}
      <div className="section-label">Override command before approving (optional)</div>
      <textarea className="inp" rows={2} value={override}
        onChange={(e) => setOverride(e.target.value)}
        placeholder={approval.recommended_script} />

      {confirming && hasRelated ? (
        <>
          <div className="rel-note" style={{ marginTop: 8 }}>
            Approving will run the remediation, then <b>also resolve {same.length} same-root-cause incident(s)</b> on{' '}
            {approval.service_id} and <b>sync their ServiceNow tickets to RESOLVED</b>.
          </div>
          <div className="btn-row">
            <button className="btn approve" disabled={busy} onClick={() => decide('approve', true)}>
              Approve &amp; also resolve {same.length} related
            </button>
            <button className="btn ghost" disabled={busy} onClick={() => decide('approve', false)}>
              Approve only this incident
            </button>
            <button className="btn reject" disabled={busy} onClick={() => setConfirming(false)}>Back</button>
          </div>
        </>
      ) : (
        <div className="btn-row">
          <button className="btn approve" disabled={busy} onClick={() => (hasRelated ? setConfirming(true) : decide('approve', false))}>
            APPROVE{override.trim() ? ' WITH OVERRIDE' : ''}
          </button>
          <button className="btn reject" disabled={busy} onClick={() => decide('reject', false)}>REJECT</button>
        </div>
      )}
    </div>
  );
}
