import { useEffect, useState } from 'react';
import { apiGet, apiPost } from '../api';
import { useStore, incNum } from '../store';
import { memoryProse } from '../memtext';

interface Detail {
  incident: any;
  snow_ticket: any;
  workflow: any;
  ci_health: any;
  related: { root_cause: string; same_root_cause: any[]; dependency_impact: any[]; ci_services: string[] };
  memory: any;
}

export default function IncidentDrawer() {
  const detailOpen = useStore((s) => s.detailOpen);
  const closeDetail = useStore((s) => s.closeDetail);
  const selectedId = useStore((s) => s.selectedIncidentId);
  const incidents = useStore((s) => s.incidents);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  const incident = incidents.find((i) => i.incident_id === selectedId) || detail?.incident;

  useEffect(() => {
    if (!detailOpen || !selectedId) return;
    let alive = true;
    setDetail(null);
    setMsg('');
    apiGet<Detail>(`/api/incidents/${selectedId}/detail`)
      .then((d) => alive && setDetail(d))
      .catch((e) => alive && setMsg(`Failed to load detail: ${e.message}`));
    return () => { alive = false; };
  }, [detailOpen, selectedId]);

  if (!detailOpen) return null;

  const reload = async () => {
    if (!selectedId) return;
    try {
      setDetail(await apiGet<Detail>(`/api/incidents/${selectedId}/detail`));
    } catch { /* poll will refresh */ }
  };
  const act = async (label: string, fn: () => Promise<any>, successMsg?: string) => {
    setBusy(true); setMsg('');
    try {
      const r = await fn();
      if (successMsg) {
        setMsg(successMsg);
      } else if (label === 'Rejected') {
        setMsg('Remediation rejected · workflow stopped.');
      } else if (label === 'Marked all processed') {
        setMsg('Marked all related incidents as processed.');
      } else if (label === 'Kept open for review') {
        setMsg('Kept related incidents open for review.');
      } else if (typeof r === 'string') {
        setMsg(r);
      } else if (r && typeof r === 'object' && r.message) {
        setMsg(r.message);
      } else {
        setMsg(`${label} successfully.`);
      }
      await reload();
    } catch (e: any) {
      setMsg(`${label} failed: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const rel = detail?.related;
  const same: any[] = rel?.same_root_cause || [];
  const deps: any[] = rel?.dependency_impact || [];
  const mem = detail?.memory;
  const resolved = ['RESOLVED', 'CLOSED', 'FAILED', 'REJECTED'].includes((incident?.status || '').toUpperCase());

  return (
    <div className="drawer-backdrop" onClick={closeDetail}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <span className="drawer-num">{incident ? incNum(incident) : '…'}</span>
          {incident && <span className={`status status-${incident.status.toLowerCase()}`}>{incident.status}</span>}
          {incident && <span className={`sev sev-${incident.severity.toLowerCase()}`}>{incident.severity}</span>}
          <button className="drawer-close" onClick={closeDetail}>✕</button>
        </div>

        {!detail && !msg && <div className="muted">Syncing with ServiceNow…</div>}
        {msg && <div className="muted" style={{ color: msg.includes('failed') ? 'var(--danger)' : 'var(--text-muted)' }}>{msg}</div>}

        {detail && (
          <>
            <div>
              <div className="section-label">Overview</div>
              <dl className="kv">
                <dt>Service</dt><dd>{incident.service_id}</dd>
                <dt>Source</dt><dd>{incident.source} <span className="muted">({incNum(incident)})</span></dd>
                <dt>Created</dt><dd>{new Date(incident.created_at).toLocaleString()}</dd>
                <dt>Resolved</dt><dd>{incident.resolved_at ? new Date(incident.resolved_at).toLocaleString() : '—'}</dd>
                <dt>Symptom</dt><dd>{incident.symptom_description}</dd>
              </dl>
            </div>

            <div>
              <div className="section-label">ServiceNow · live sync</div>
              {detail.snow_ticket ? (
                <>
                  <dl className="kv">
                    <dt>Ticket</dt><dd className="mono">{detail.snow_ticket.ticket_number}</dd>
                    <dt>State</dt><dd>{detail.snow_ticket.state} · {detail.snow_ticket.priority} · {detail.snow_ticket.assignment_group}</dd>
                    <dt>Updated</dt><dd>{new Date(detail.snow_ticket.updated_at || Date.now()).toLocaleString()}</dd>
                    <dt>Description</dt><dd>{detail.snow_ticket.description || detail.snow_ticket.short_description}</dd>
                  </dl>
                  {detail.snow_ticket.work_notes && <div className="script">{detail.snow_ticket.work_notes}</div>}
                  {resolved && !['resolved', 'closed', '6', '7'].includes(String(detail.snow_ticket.state || '').toLowerCase()) && (
                    <div className="muted" style={{ fontSize: 11, marginTop: 6 }}>
                      The incident is <b>{incident.status}</b> locally, but ServiceNow dev still shows this ticket <b>{detail.snow_ticket.state}</b> -
                      the close PATCH either was not applied or SNOW was re-synced after. Re-run a ServiceNow sync to reconcile.
                    </div>
                  )}
                </>
              ) : (
                <div className="muted">No ServiceNow ticket created for this incident.</div>
              )}
            </div>

            <div>
              <div className="section-label">CI health (Configuration Item)</div>
              {detail.ci_health ? (
                <dl className="kv">
                  <dt>Status</dt><dd><span className={`ok-badge ${(detail.ci_health.status || '').toLowerCase()}`}>{detail.ci_health.status}</span></dd>
                  <dt>Detail</dt><dd>{detail.ci_health.detail}</dd>
                  <dt>Checked</dt><dd>{new Date(detail.ci_health.checked_at).toLocaleString()}</dd>
                </dl>
              ) : (
                <div className="muted">CI not yet evaluated.</div>
              )}
            </div>

            {detail.workflow && (
              <div>
                <div className="section-label">Durable workflow</div>
                <dl className="kv">
                  <dt>Status</dt><dd>{detail.workflow.status}</dd>
                  <dt>Node</dt><dd>{detail.workflow.current_node}</dd>
                  <dt>Workflow</dt><dd className="mono">{detail.workflow.workflow_id.slice(0, 8)}</dd>
                </dl>
              </div>
            )}

            {mem && (
              <div>
                <div className="section-label">Agent memory used <span className="muted">(functional recall)</span></div>
                <div className="muted" style={{ fontSize: 11, marginBottom: 6 }}>{memoryProse(mem).summary}</div>
                <div className="mem-list">
                  {memoryProse(mem).rows.map((r) => (
                    <div key={r.label} className="mem-item">
                      <span className="mem-oc learned">{r.label}</span>
                      <span style={{ overflowWrap: 'anywhere' }}>{r.text}</span>
                      {r.tech && <span className="info-ic" title={r.tech}>ℹ</span>}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {rel && (same.length > 0 || deps.length > 0) && (
              <div>
                <div className="section-label">
                  Correlated open incidents · topology blast radius <span className="muted">({same.length} same CI · {deps.length} dependent)</span>
                </div>
                {resolved ? (
                  <div className="rel-note">
                    This incident is <b>resolved</b>. The active incidents below were correlated through CMDB topology for reference.
                  </div>
                ) : (
                  <div className="rel-note">
                    {same.length > 0 && deps.length === 0 && (
                      <>
                        <b>{same.length} other open incident(s)</b> on <b>{incident?.service_id}</b> share this root cause.
                      </>
                    )}
                    {same.length === 0 && deps.length > 0 && (
                      <>
                        <b>{deps.length} open incident(s)</b> on dependent service(s) ({deps.map((d: any) => d.service_id).join(', ')}) are affected by this root cause on <b>{incident?.service_id}</b>.
                      </>
                    )}
                    {same.length > 0 && deps.length > 0 && (
                      <>
                        <b>{same.length}</b> open incident(s) on <b>{incident?.service_id}</b> and <b>{deps.length}</b> on dependent services share this root cause.
                      </>
                    )}
                    {' '}You can cascade-resolve them or keep them open for separate review (all related CIs will update to HEALTHY).
                  </div>
                )}
                <div className="rel-list" style={{ marginTop: 8 }}>
                  {same.map((r) => (
                    <button
                      key={r.incident_id}
                      className="rel-inc"
                      onClick={() => {
                        useStore.getState().selectIncident(r.incident_id);
                        useStore.getState().openDetail(r.incident_id);
                      }}
                      title={`Open ${r.number}`}
                    >
                      <span className="mem-oc learned" style={{ fontSize: 9, padding: '1px 5px' }}>SAME CI</span>
                      <span className="rel-inc-num">{r.number}</span>
                      <span className={`status status-${(r.status || '').toLowerCase()}`}>{r.status}</span>
                      <span className="rel-inc-sym">{r.symptom_description || r.service_id}</span>
                      <span className="rel-inc-go">→</span>
                    </button>
                  ))}
                  {deps.map((r) => (
                    <button
                      key={r.incident_id}
                      className="rel-inc"
                      onClick={() => {
                        useStore.getState().selectIncident(r.incident_id);
                        useStore.getState().openDetail(r.incident_id);
                      }}
                      title={`Open ${r.number}`}
                    >
                      <span className="mem-oc" style={{ fontSize: 9, padding: '1px 5px', background: 'var(--panel-3)' }}>DEPENDENCY</span>
                      <span className="rel-inc-num">{r.number}</span>
                      <span className={`status status-${(r.status || '').toLowerCase()}`}>{r.status}</span>
                      <span className="muted" style={{ fontSize: 11 }}>[{r.service_id}]</span>
                      <span className="rel-inc-sym">{r.symptom_description || ''}</span>
                      <span className="rel-inc-go">→</span>
                    </button>
                  ))}
                </div>
                {!resolved && same.length > 0 && (
                  <div className="btn-row" style={{ marginTop: 8 }}>
                    <button className="btn approve" disabled={busy} onClick={() => act('Marked all processed', async () => {
                      const r = await apiPost(`/api/incidents/${selectedId}/resolve_related`, { decision: 'mark_all' });
                      useStore.getState().selectIncident(null);
                      useStore.getState().closeDetail();
                      return r;
                    })}>
                      Mark all processed
                    </button>
                    <button className="btn ghost" disabled={busy} onClick={() => act('Kept open for review', () => apiPost(`/api/incidents/${selectedId}/resolve_related`, { decision: 'review' }))}>
                      Keep open · review
                    </button>
                  </div>
                )}
              </div>
            )}

            {detail.workflow?.status === 'WAITING_APPROVAL' && (
              <div style={{ marginTop: 12, padding: '12px', background: 'var(--panel-2)', borderRadius: 8, border: '1px solid var(--accent)' }}>
                <div className="section-label" style={{ color: 'var(--accent)', margin: 0, marginBottom: 6 }}>
                  ⚡ Human Approval Gateway · Decision Required
                </div>
                {detail.workflow?.agent_payload?.approval?.recommended_script && (
                  <div style={{ marginBottom: 8 }}>
                    <div className="muted" style={{ fontSize: 11, marginBottom: 3 }}>Proposed Remediation Script:</div>
                    <pre className="script" style={{ margin: 0 }}>{detail.workflow.agent_payload.approval.recommended_script}</pre>
                  </div>
                )}
                <div className="btn-row" style={{ marginTop: 8 }}>
                  <button className="btn approve" disabled={busy} onClick={() => act('Approved', () => apiPost(`/api/workflows/${detail.workflow.workflow_id}/approve`, { cascade: false }), 'Remediation approved and running.')}>
                    Approve remediation
                  </button>
                  {same.length > 0 && (
                    <button className="btn approve" style={{ background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)' }} disabled={busy} onClick={() => act('Approved with cascade', () => apiPost(`/api/workflows/${detail.workflow.workflow_id}/approve`, { cascade: true }), 'Approved & cascade resolving related incidents.')}>
                      Approve & resolve related ({same.length})
                    </button>
                  )}
                  <button className="btn reject" disabled={busy} onClick={() => act('Rejected', () => apiPost(`/api/workflows/${detail.workflow.workflow_id}/reject`))}>
                    Reject
                  </button>
                </div>
              </div>
            )}

            {incident && (incident.status === 'FAILED' || incident.status === 'REJECTED') && (
              <div className="fail-box" style={{ background: 'rgba(255,90,72,0.08)', border: '1px solid var(--danger)', borderRadius: 8, padding: '10px 12px', marginTop: 10 }}>
                <div className="section-label" style={{ color: 'var(--danger)', margin: 0, marginBottom: 4 }}>
                  {incident.status === 'FAILED' ? 'Workflow Failure Diagnostic' : 'Remediation Rejected'}
                </div>
                <div style={{ fontSize: 12, color: 'var(--text)' }}>
                  {detail.workflow?.agent_payload?.error ||
                   detail.workflow?.agent_payload?.remediation?.error ||
                   incident.resolution_note ||
                   (incident.status === 'FAILED' ? 'Workflow execution encountered an unhandled step error.' : 'Operator rejected the proposed remediation script.')}
                </div>
              </div>
            )}

            {incident?.resolution_script && (
              <div>
                <div className="section-label">Resolution</div>
                <pre className="script">{incident.resolution_script}</pre>
                {incident.resolution_note && <div className="muted">{incident.resolution_note}</div>}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
