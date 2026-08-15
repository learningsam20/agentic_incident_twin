import { create } from 'zustand';

export interface Incident {
  incident_id: string;
  service_id: string;
  status: string;
  severity: string;
  symptom_description: string;
  source?: string;
  external_ref?: string | null;
  inc_num?: string | null;
  resolution_script?: string | null;
  resolution_note?: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface Workflow {
  workflow_id: string;
  incident_id: string;
  current_node: string;
  status: string;
  agent_payload: Record<string, any>;
  last_updated: string;
}

export interface Approval {
  workflow_id: string;
  incident_id: string;
  inc_num?: string | null;
  service_id: string;
  diagnosis: string;
  confidence: number;
  sop_name: string;
  recommended_script: string;
  params?: Record<string, string>;
  retrieved_memories: any[];
  learned_overrides?: any[];
  avoided_action: any;
  human_approved: boolean | null;
  related?: { root_cause: string; same_root_cause: any[]; dependency_impact: any[]; ci_services?: string[] };
}

export interface AuthUser {
  user_id: string;
  username: string;
  display_name: string;
  role: string;
}

export interface FeedEvent {
  id: string;
  ts: number;
  kind: string;
  summary: string;
  detail?: any;
}

export interface CmdbService {
  service_id: string;
  team_owner: string;
  dependencies: { downstream: string[]; upstream: string[]; datastore?: string | null };
}

type Series = [ts: number, value: number];

export type IncidentFilter = 'open' | 'closed' | 'all';

/** The incident number users should see: the ServiceNow INC number when it
 * exists, otherwise the assigned INC9-series number. Never a raw UUID. */
export function incNum(i: { inc_num?: string | null; external_ref?: string | null; incident_id: string }): string {
  return ((i.inc_num || i.external_ref || '').trim()) || i.incident_id.slice(0, 8);
}

export const CLOSED_STATUSES = ['RESOLVED', 'FAILED', 'REJECTED'];
export const isOpenStatus = (s: string) => !CLOSED_STATUSES.includes(s);

export function matchesFilter(i: Incident, f: IncidentFilter): boolean {
  return f === 'all' || (f === 'open' ? isOpenStatus(i.status) : !isOpenStatus(i.status));
}

/** The incident the middle panel should correlate to: the explicitly selected
 * one, otherwise the newest open incident (matching the feed's default view),
 * otherwise the most recent incident. */
export function effectiveIncident(incidents: Incident[], selectedId: string | null): Incident | undefined {
  return (
    incidents.find((i) => i.incident_id === selectedId) ||
    incidents.find((i) => isOpenStatus(i.status)) ||
    incidents[0]
  );
}

interface AppState {
  incidents: Incident[];
  workflows: Workflow[];
  approval: Approval | null;
  feed: FeedEvent[];
  cmdb: CmdbService[];
  telemetry: Record<string, Series[]>;
  telemetrySummary: Record<string, any>;
  impacted: string[];
  telemetryService: string | null;
  logs: any[];
  traces: any[];
  selectedIncidentId: string | null;
  incidentFilter: IncidentFilter;
  detailOpen: boolean;
  feedFocus: string | null;
  learning: any;
  connected: boolean;
  pendingQuestion: string | null;
  user: AuthUser | null;
  authChecking: boolean;

  set: (patch: Partial<AppState>) => void;
  addFeed: (evt: FeedEvent) => void;
  setApproval: (a: Approval | null) => void;
  selectIncident: (id: string | null) => void;
  setIncidentFilter: (f: IncidentFilter) => void;
  openDetail: (id?: string) => void;
  closeDetail: () => void;
  setPendingQuestion: (q: string | null) => void;
  setFeedFocus: (id: string | null) => void;
  setTelemetryService: (svc: string | null) => void;
  setUser: (u: AuthUser | null) => void;
  setAuthChecking: (b: boolean) => void;
}

export const NODES = ['context', 'memory', 'diagnosis', 'approval', 'remediation'];

export const useStore = create<AppState>((set) => ({
  incidents: [],
  workflows: [],
  approval: null,
  feed: [],
  cmdb: [],
  telemetry: {},
  telemetrySummary: {},
  impacted: [],
  telemetryService: null,
  logs: [],
  traces: [],
  selectedIncidentId: null,
  incidentFilter: 'open',
  detailOpen: false,
  feedFocus: null,
  learning: null,
  connected: false,
  pendingQuestion: null,
  user: null,
  authChecking: true,

  set: (patch) => set(patch),
  addFeed: (evt) => set((s) => ({ feed: [evt, ...s.feed].slice(0, 100) })),
  setApproval: (a) => set({ approval: a }),
  selectIncident: (id) => set({ selectedIncidentId: id }),
  setIncidentFilter: (f) => set({ incidentFilter: f }),
  openDetail: (id) => set({ detailOpen: true, ...(id ? { selectedIncidentId: id } : {}) }),
  closeDetail: () => set({ detailOpen: false }),
  setPendingQuestion: (q) => set({ pendingQuestion: q }),
  setFeedFocus: (id) => set({ feedFocus: id }),
  setTelemetryService: (svc) => set({ telemetryService: svc }),
  setUser: (u) => set({ user: u }),
  setAuthChecking: (b) => set({ authChecking: b }),
}));
