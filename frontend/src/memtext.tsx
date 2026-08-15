import type { ReactNode } from 'react';

/** Human-readable renderers for the agent's typed memory. The raw recall
 * payloads (episodic / semantic / historic / contextual) are packed with
 * internal fields; these helpers turn them into prose an operator can read
 * without digging into the data model. */

export function pct(x: number | undefined | null): string {
  if (x == null || Number.isNaN(x)) return '—';
  return `${Math.round(x * 100)}%`;
}

export function simLabel(sim: number | undefined | null): string {
  if (sim == null || Number.isNaN(sim)) return '';
  return ` · ${pct(sim)} match`;
}

export function dt(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString();
}

/** One past episode: symptom → script → outcome, in a sentence. */
export function episodicProse(h: any): string {
  const svc = h.service_id ? ` on ${h.service_id}` : '';
  const when = h.created_at ? ` (${h.created_at.slice(0, 10)})` : '';
  const action = h.resolution_script ? `, executed \`${h.resolution_script}\`` : '';
  const outcome = h.outcome ? ` → ${h.outcome}` : '';
  return `Past episode${svc}${when}: observed "${h.symptom}"${action}${outcome}.`;
}

/** A distilled semantic fact: what the agent now knows, plus confidence. */
export function factProse(f: any): string {
  const conf = f.confidence != null ? ` · ${pct(f.confidence)} confident` : '';
  const svc = f.service_id ? ` for ${f.service_id}` : '';
  const rationale = f.rationale ? ` Reason: ${f.rationale}.` : '';
  return `${f.fact}${svc}${conf}.${rationale}`;
}

/** Knowledge-base article title + relevance. */
export function kbProse(k: any): string {
  const rel = k.similarity != null ? ` · ${pct(k.similarity)} relevant` : '';
  return `${k.title} (${k.category})${rel}`;
}

/** Historic aggregates: last 7 days, outcome mix, p99 window, remediations. */
export function historicProse(h: any, scope?: string): string {
  const who = scope ? ` for ${scope}` : '';
  const parts: string[] = [];
  parts.push(`${h.incidents_7d ?? 0} incident(s) in the last 7 days${who}`);
  const outs = h.outcomes || {};
  if (Object.keys(outs).length) {
    parts.push(`${outs.SUCCESS || 0} resolved, ${outs.FAILED || 0} failed, ${outs.REJECTED || 0} rejected`);
  }
  if (h.p99_latest_ms != null) {
    parts.push(`p99 ≈ ${h.p99_latest_ms} ms${h.p99_min_ms != null ? ` (best ${h.p99_min_ms} ms)` : ''}`);
  }
  if (h.open_incidents) {
    parts.push(`${h.open_incidents} still open`);
  }
  const rem = (h.recent_remediations || []).slice(0, 2);
  if (rem.length) {
    parts.push('last remediation: ' + rem.map((r: any) => `${r.action} → ${r.target_vcpu} vCPU (${r.status})`).join('; '));
  }
  return parts.join(' · ') + '.';
}

/** Contextual live state: CI health, team owner, deps, workflow position. */
export function contextualProse(c: any): string {
  if (!c) return 'No live context captured.';
  const parts: string[] = [];
  if (c.service_id) parts.push(`CI ${c.service_id}`);
  if (c.ci_health?.status) parts.push(c.ci_health.status === 'HEALTHY' ? 'healthy' : `status ${c.ci_health.status}`);
  if (c.team_owner) parts.push(`owned by ${c.team_owner}`);
  const deps = c.dependencies?.downstream || c.dependencies?.upstream || [];
  if (Array.isArray(deps) && deps.length) parts.push(`dependencies: ${deps.join(', ')}`);
  if (c.workflow?.current_node) parts.push(`workflow at "${c.workflow.current_node}" (${c.workflow.status})`);
  return parts.length ? parts.join(' · ') + '.' : 'No live context captured.';
}

/** Full recall block → human-readable sentences grouped by memory type. Each
 * row carries `tech`: the memory-type internals (source table, rank, raw sim)
 * surfaced only on hover, so the operator sees *what was used* in plain
 * language instead of data-model names. */
export function memoryProse(mem: any): { rows: { label: string; text: string; tech?: string }[]; summary: string } {
  const rows: { label: string; text: string; tech?: string }[] = [];
  if (!mem) return { rows, summary: 'No memory captured for this incident.' };

  if (mem.contextual) {
    const c = mem.contextual;
    const tech = [
      'contextual recall',
      c.ci_health?.status ? `CI ${c.service_id} = ${c.ci_health.status}` : null,
      c.workflow?.current_node ? `workflow at "${c.workflow.current_node}" (${c.workflow.status})` : null,
      c.team_owner ? `owner ${c.team_owner}` : null,
    ].filter(Boolean).join(' · ');
    rows.push({ label: 'Live context', text: contextualProse(c), tech });
  }

  const ep = mem.episodic || [];
  if (ep.length) {
    const tech = `episodic recall · vector search over incident_memory · ${ep.length} candidate(s) · best match ${pct(ep[0].similarity)} similarity`;
    rows.push({ label: `Past episodes (${ep.length})`, text: ep.map(episodicProse).join(' '), tech });
  }
  const facts = mem.semantic?.learned_facts || [];
  if (facts.length) {
    const tech = `semantic recall · vector search over semantic_memory · ${facts.length} fact(s) · best match ${pct(facts[0].similarity)} similarity`;
    rows.push({ label: `Learned rules (${facts.length})`, text: facts.map(factProse).join(' '), tech });
  }
  const kb = mem.semantic?.knowledge_base || [];
  if (kb.length) {
    const tech = `semantic recall · vector search over knowledge_base · ${kb.length} article(s) · best match ${pct(kb[0].similarity)} similarity`;
    rows.push({ label: `Knowledge base (${kb.length})`, text: kb.map(kbProse).join(' '), tech });
  }
  if (mem.avoided_failed) {
    rows.push({
      label: 'Avoided action',
      text: `Do NOT repeat \`${mem.avoided_failed.resolution_script || '—'}\` - it failed last time ("${mem.avoided_failed.symptom}").`,
      tech: `episodic recall · nearest FAILED episode · ${pct(mem.avoided_failed.similarity)} similarity`,
    });
  }
  if (mem.historic) {
    const tech = 'historic recall · 7-day incident aggregate + live p99 telemetry window';
    rows.push({ label: 'History', text: historicProse(mem.historic, mem.contextual?.service_id), tech });
  }

  const nEp = ep.length, nFacts = facts.length, nKb = kb.length;
  const summary = nEp + nFacts + nKb === 0
    ? 'The agent had no memory to draw on for this incident.'
    : `${nEp} past episode(s), ${nFacts} learned rule(s), ${nKb} knowledge article(s) informed this run.`;
  return { rows, summary };
}

/** Legacy human-list view used by approval cards: episodic + fact snippets. */
export function memoryListItems(mem: any): ReactNode[] {
  const out: ReactNode[] = [];
  const ep = mem?.episodic || [];
  const facts = mem?.semantic?.learned_facts || [];
  ep.slice(0, 3).forEach((h: any, i: number) => {
    out.push(<div key={`ep${i}`} className="mem-item"><span className={`mem-oc ${(h.outcome || '').toLowerCase()}`}>{h.outcome}</span>{episodicProse(h)}</div>);
  });
  facts.slice(0, 2).forEach((f: any, i: number) => {
    out.push(<div key={`f${i}`} className="mem-item mem-oc learned">{factProse(f)}</div>);
  });
  if (mem?.avoided_failed) {
    out.push(<div key="av" className="mem-item avoided">Do NOT repeat <code>{mem.avoided_failed.resolution_script}</code> - it failed before.</div>);
  }
  return out;
}
