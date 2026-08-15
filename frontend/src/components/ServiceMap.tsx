import { useMemo, useState } from 'react';
import { ReactFlow, Background, type Node, type Edge } from '@xyflow/react';
import { useStore } from '../store';

const POS: Record<string, { x: number; y: number }> = {
  'web-storefront': { x: 40, y: 10 },
  'api-gateway': { x: 220, y: 10 },
  'checkout-api': { x: 400, y: 60 },
  'ledger-api': { x: 560, y: 0 },
  'inventory-service': { x: 560, y: 80 },
  'checkout-db': { x: 720, y: 40 },
};

type Phase = 'normal' | 'open' | 'remediating' | 'rejected' | 'resolved' | 'failed';

const STYLE: Record<Phase, { background: string; border: string; edge: string }> = {
  normal: { background: '#1a1f29', border: '#2a303c', edge: '#3a4354' },
  open: { background: '#b42318', border: '#ff5a48', edge: '#ff5a48' },
  remediating: { background: '#b54708', border: '#f5a623', edge: '#f5a623' },
  rejected: { background: '#33291a', border: '#f5a623', edge: '#8a6d2f' },
  resolved: { background: '#12332a', border: '#00c48d', edge: '#00c48d' },
  failed: { background: '#3a0d0a', border: '#ff5a48', edge: '#ff5a48' },
};

// A service's phase reflects active open incidents; if all are resolved, it returns 'resolved' (green).
function phaseFor(svc: string, incidents: any[]): Phase {
  const mine = incidents.filter((i) => i.service_id === svc);
  if (!mine.length) return 'normal';
  const open = mine.filter((i) => !['RESOLVED', 'FAILED', 'REJECTED'].includes(i.status));
  if (open.length > 0) {
    if (open.some((i) => i.status === 'REMEDIATING')) return 'remediating';
    return 'open';
  }
  // All incidents for this service are closed - display resolved green if any was resolved
  if (mine.some((i) => i.status === 'RESOLVED')) return 'resolved';
  return 'normal';
}

// Downstream closure of a service (direct + transitive) for click focus.
function downstreamClosure(cmdb: any[], root: string): Set<string> {
  const deps = new Map(cmdb.map((c) => [c.service_id, (c.dependencies?.downstream || []) as string[]]));
  const out = new Set<string>();
  const stack = deps.get(root) || [];
  while (stack.length) {
    const d = stack.pop()!;
    if (out.has(d)) continue;
    out.add(d);
    (deps.get(d) || []).forEach((x) => stack.push(x));
  }
  return out;
}

export default function ServiceMap({ affectedService }: { affectedService?: string }) {
  const cmdb = useStore((s) => s.cmdb);
  const incidents = useStore((s) => s.incidents);
  const selectIncident = useStore((s) => s.selectIncident);
  const setTelemetryService = useStore((s) => s.setTelemetryService);
  const affected = affectedService || (incidents[0]?.service_id as string) || '';
  const [clicked, setClicked] = useState<string | null>(null);
  const focus = useMemo(() => (clicked ? downstreamClosure(cmdb, clicked) : new Set<string>()), [cmdb, clicked]);

  const { nodes, edges } = useMemo(() => {
    const n: Node[] = cmdb.map((svc, i) => {
      const phase = phaseFor(svc.service_id, incidents);
      const st = STYLE[phase];
      const inFocus = focus.has(svc.service_id);
      return {
        id: svc.service_id,
        position: POS[svc.service_id] || { x: 80 * i, y: 120 },
        data: { label: svc.service_id },
        style: {
          background: st.background,
          color: '#e6e6e6',
          border: clicked === svc.service_id
            ? '3px solid #5aa9ff'
            : inFocus
              ? `3px solid ${st.edge}`
              : `2px solid ${st.border}`,
          borderRadius: 8,
          padding: '8px 12px',
          fontSize: 12,
          cursor: 'pointer',
        },
      };
    });
    const e: Edge[] = [];
    cmdb.forEach((svc) => {
      svc.dependencies.downstream?.forEach((d) => {
        const phase = phaseFor(svc.service_id, incidents);
        const isAffected = svc.service_id === affected && phase !== 'normal' && phase !== 'resolved';
        const isFocus = focus.has(svc.service_id) || clicked === svc.service_id;
        const st = STYLE[phase];
        e.push({
          id: `${svc.service_id}-${d}`,
          source: svc.service_id,
          target: d,
          animated: isAffected || isFocus,
          style: { stroke: isAffected ? st.edge : isFocus ? '#5aa9ff' : '#3a4354' },
        });
      });
    });
    return { nodes: n, edges: e };
  }, [cmdb, affected, incidents, clicked, focus]);

  return (
    <div className="flowbox">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        nodesDraggable={false}
        panOnDrag
        proOptions={{ hideAttribution: true }}
        onNodeClick={(_, node) => {
          setClicked(node.id);
          setTelemetryService(node.id);
          const inc = incidents.find((i) => i.service_id === node.id);
          if (inc) selectIncident(inc.incident_id);
        }}
        onPaneClick={() => {
          setClicked(null);
          setTelemetryService(null);
        }}
      >
        <Background color="#2a303c" gap={16} />
      </ReactFlow>
    </div>
  );
}
