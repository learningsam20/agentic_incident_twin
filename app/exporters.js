// CloudWatch-simulator exporters: ship OTel MELT telemetry to the IncidentTwin
// backend /telemetry/ingest endpoint as JSON (stands in for AWS CloudWatch).
const INGEST_URL = process.env.TELEMETRY_INGEST_URL || 'http://localhost:5091/telemetry/ingest';

let batch = [];
let flushing = false;

async function flush() {
  if (flushing || batch.length === 0) return;
  flushing = true;
  const payload = batch;
  batch = [];
  // Group by telemetry kind so a mixed batch is never tagged with the wrong type.
  const byType = {};
  for (const p of payload) {
    const arr = (byType[p.type] ||= []);
    arr.push(...p.data);
  }
  try {
    await Promise.all(
      Object.entries(byType).map(([type, data]) =>
        fetch(INGEST_URL, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ type, data }),
        })
      )
    );
  } catch (err) {
    console.error('[otel-export] ingest failed:', err.message);
  } finally {
    flushing = false;
  }
}

setInterval(flush, 1000).unref();

function queue(type, data) {
  if (!data || data.length === 0) return;
  batch.push({ type, data });
  flush();
}

// ---- Trace exporter -------------------------------------------------------
function hrToMs(t) {
  if (typeof t === 'number') return t; // epoch ms
  if (Array.isArray(t)) return (t[0] * 1e9 + t[1]) / 1e6; // [seconds, nanos]
  return Number(t) || 0;
}

class HttpTraceExporter {
  export(spans, resultCallback) {
    const flat = safeMap(spans, (s) => ({
      name: s.name,
      traceId: s.spanContext().traceId,
      spanId: s.spanContext().spanId,
      parentSpanId: s.parentSpanId,
      kind: s.kind,
      status: s.status && s.status.code,
      durationMs: Math.round((hrToMs(s.endTime) - hrToMs(s.startTime)) * 100) / 100,
      attributes: pick(s.attributes, ['http.method', 'http.route', 'http.url', 'http.status_code', 'db.system', 'db.statement', 'rpc.service', 'http.response.status_code']),
    }), 'traces');
    queue('traces', flat);
    resultCallback({ code: 0 });
  }
  shutdown() { return Promise.resolve(); }
}

// ---- Metric exporter ------------------------------------------------------
class HttpMetricExporter {
  export(metrics, resultCallback) {
    const flat = [];
    const rm = metrics || {};
    const svc = rm.resource && rm.resource.attributes && (rm.resource.attributes['service.name'] || 'checkout-api');
    for (const scope of rm.scopeMetrics || []) {
      for (const m of scope.metrics || []) {
        for (const dp of m.dataPoints || []) {
          let value = dp.value;
          if (value && typeof value === 'object' && 'sum' in value) value = value.sum; // Histogram aggregate
          flat.push({
            name: m.descriptor.name,
            value: Number(value) || 0,
            ts: typeof dp.startTime === 'number' && dp.startTime ? dp.startTime : Date.now(),
            attributes: { ...(dp.attributes || {}), 'service.name': svc },
          });
        }
      }
    }
    queue('metrics', flat);
    resultCallback({ code: 0 });
  }
  shutdown() { return Promise.resolve(); }
}

// ---- Log exporter ----------------------------------------------------------
class HttpLogExporter {
  export(logs, resultCallback) {
    const flat = safeMap(logs, (l) => ({
      body: typeof l.body === 'object' ? JSON.stringify(l.body) : String(l.body || ''),
      severity: l.severityText || 'INFO',
      ts: toMs(l.timestamp),
      attributes: pick(l.attributes || {}, ['service.name', 'http.route', 'order_id', 'fault_mode', 'db.duration_ms']),
    }), 'logs');
    queue('logs', flat);
    resultCallback({ code: 0 });
  }
  shutdown() { return Promise.resolve(); }
}

function pick(obj, keys) {
  const out = {};
  for (const k of keys) {
    const v = obj instanceof Map ? obj.get(k) : obj[k];
    if (v !== undefined) out[k] = v;
  }
  return out;
}

// SDKs pass timestamps as epoch-ms numbers, bigint ns, hrTime arrays, or Dates.
function toMs(t) {
  if (t == null) return Date.now();
  if (typeof t === 'bigint') return Number(t / 1000000n);
  if (typeof t === 'number') return Number.isFinite(t) ? t : Date.now();
  if (t instanceof Date) return t.getTime();
  if (Array.isArray(t) && typeof t[0] === 'number') return (t[0] * 1e9 + (t[1] || 0)) / 1e6;
  return Date.now();
}

function safeMap(data, fn, label) {
  try {
    return (data || []).map(fn);
  } catch (err) {
    console.error(`[otel-export] ${label} mapping error:`, err.message);
    return [];
  }
}

module.exports = { HttpTraceExporter, HttpMetricExporter, HttpLogExporter };
