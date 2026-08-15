// checkout-api - the "victim" microservice. Comprehensive MELT telemetry via
// OpenTelemetry (auto-instrumented HTTP/Express/pg + manual metrics & logs).
'use strict';
require('./instrumentation');

const express = require('express');
const { pg } = require('./db');
const { metrics, trace } = require('@opentelemetry/api');
const { logs } = require('@opentelemetry/api-logs');

const API_PORT = Number(process.env.APP_API_PORT || 5094);
const UI_PORT = Number(process.env.APP_UI_PORT || 5093);
const { createUiServer } = require('./ui');

const app = express();
app.use(express.json());

// CORS: the IncidentTwin UI (:5090) probes /health cross-origin. Keep it open
// for the demo target service.
app.use((req, res, next) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET,POST,OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
  if (req.method === 'OPTIONS') return res.sendStatus(204);
  next();
});

// ---------- Manual metrics (MELT: M) ----------
const meter = metrics.getMeter('checkout-api');
const reqCounter = meter.createCounter('http.server.request.count', { description: 'Total HTTP requests' });
const errCounter = meter.createCounter('http.server.request.error', { description: 'HTTP 5xx responses' });
const orderCounter = meter.createCounter('order.count', { description: 'Orders placed' });
const cartGauge = meter.createUpDownCounter('cart.active', { description: 'Active carts' });
const logger = logs.getLogger('checkout-api');

// request.duration = p99 over a rolling 10s window (honest alarm/recovery signal)
const latencyWindow = [];
const p99Gauge = meter.createObservableGauge('request.duration', { unit: 'ms', description: 'request latency p99 (10s window)' });
p99Gauge.addCallback((obs) => {
  const cutoff = Date.now() - 10000;
  const recent = latencyWindow.filter((e) => e.ts >= cutoff).map((e) => e.ms);
  // Observe 0 when idle so the gauge never re-exports a stale spike value
  // (the SDK persists the last observation when the callback omits a point).
  if (recent.length === 0) {
    obs.observe(0, { 'service.name': 'checkout-api' });
    return;
  }
  const s = recent.slice().sort((a, b) => a - b);
  const p99 = s[Math.min(s.length - 1, Math.floor(0.99 * s.length))];
  obs.observe(Math.round(p99 * 100) / 100, { 'service.name': 'checkout-api' });
});

// ---------- Fault injection state ----------
let faultMode = process.env.FAULT_MODE || 'none'; // none | spike | failure
const state = { faultMode, startedAt: Date.now(), orders: 0, activeCarts: 12, dbLatencyMs: 0 };

app.use((req, res, next) => {
  const start = process.hrtime.bigint();
  res.on('finish', () => {
    const dur = Number(process.hrtime.bigint() - start) / 1e6;
    latencyWindow.push({ ms: dur, ts: Date.now() });
    if (latencyWindow.length > 2000) latencyWindow.splice(0, latencyWindow.length - 2000);
    const attrs = { 'service.name': 'checkout-api', 'http.route': req.path, 'http.method': req.method, 'http.status_code': res.statusCode };
    reqCounter.add(1, attrs);
    if (res.statusCode >= 500) {
      errCounter.add(1, attrs);
      logger.emit({ body: 'http error returned', severityText: 'ERROR', attributes: attrs });
    }
  });
  next();
});

async function dbQuery(text, params) {
  const start = process.hrtime.bigint();
  try {
    const res = await pg.query(text, params);
    state.dbLatencyMs = Number(process.hrtime.bigint() - start) / 1e6;
    if (state.dbLatencyMs > 50) {
      logger.emit({ body: 'slow database query', severityText: 'WARN', attributes: { 'db.duration_ms': state.dbLatencyMs, 'db.statement': text.slice(0, 120) } });
    }
    return res;
  } catch (err) {
    state.dbLatencyMs = Number(process.hrtime.bigint() - start) / 1e6;
    throw err;
  }
}

// ---------- Endpoints ----------
app.get('/health', (_req, res) => res.json({ status: 'ok', service: 'checkout-api', fault_mode: state.faultMode, uptime_s: Math.floor((Date.now() - state.startedAt) / 1000) }));

app.get('/products', async (_req, res) => {
  try {
    const { rows } = await dbQuery('SELECT * FROM products ORDER BY name LIMIT 20');
    res.json({ count: rows.length, products: rows });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

app.get('/status', (_req, res) => res.json(state));

app.post('/fault/:mode', (req, res) => {
  const mode = req.params.mode;
  if (!['none', 'spike', 'failure'].includes(mode)) return res.status(400).json({ error: 'mode must be none|spike|failure' });
  state.faultMode = mode;
  logger.emit({ body: 'fault mode changed', severityText: 'WARN', attributes: { 'fault_mode': mode } });
  res.json({ fault_mode: mode });
});

// Simulated latency under a load spike
const delay = (ms) => new Promise((r) => setTimeout(r, ms));

app.post('/checkout', async (req, res) => {
  const orderStart = process.hrtime.bigint();
  const cartSize = req.body?.items?.length ?? Math.floor(Math.random() * 5) + 1;
  state.activeCarts += 1;
  cartGauge.add(1, { 'service.name': 'checkout-api' });

  try {
    if (state.faultMode === 'spike') {
      await delay(300 + Math.random() * 700); // degraded: p99 climbs past the alarm
    } else if (state.faultMode === 'failure' && Math.random() < 0.3) {
      throw new Error('connection pool exhausted (simulated)');
    } else if (state.faultMode === 'none') {
      await delay(8 + Math.random() * 40);
    }

    const { rows } = await dbQuery('SELECT count(*) AS n FROM products');
    const orderId = `ord_${Date.now().toString(36)}${Math.floor(Math.random() * 1e4)}`;
    const latencyMs = Math.round(Number((process.hrtime.bigint() - orderStart) / 1000000n));
    state.orders += 1;
    orderCounter.add(1, { 'service.name': 'checkout-api' });
    logger.emit({ body: 'checkout completed', severityText: 'INFO', attributes: { 'order_id': orderId, 'cart_size': cartSize, 'fault_mode': state.faultMode, 'request.duration_ms': latencyMs } });

    res.json({ order_id: orderId, cart_size: cartSize, products_available: rows[0].n, fault_mode: state.faultMode, latency_ms: latencyMs });
  } catch (err) {
    errCounter.add(1, { 'service.name': 'checkout-api', 'http.route': '/checkout' });
    logger.emit({ body: `checkout failed: ${err.message}`, severityText: 'ERROR', attributes: { 'fault_mode': state.faultMode } });
    res.status(500).json({ error: err.message });
  } finally {
    state.activeCarts -= 1;
    cartGauge.add(-1, { 'service.name': 'checkout-api' });
  }
});

// Instrumented: create spans manually for interesting operations to enrich traces
const { SpanStatusCode } = require('@opentelemetry/api');
app.get('/trace-demo', async (_req, res) => {
  const tracer = trace.getTracer('checkout-api');
  const span = tracer.startSpan('manual.remediation-check', { attributes: { 'service.name': 'checkout-api' } });
  span.addEvent('running db health probe');
  const ok = await dbQuery('SELECT 1').then(() => true).catch(() => false);
  span.setStatus(ok ? { code: SpanStatusCode.OK } : { code: SpanStatusCode.ERROR });
  span.end();
  res.json({ db_ok: ok, trace_id: span.spanContext().traceId });
});

app.listen(API_PORT, '0.0.0.0', () => console.log(`[checkout-api] API listening on :${API_PORT}`));
createUiServer(UI_PORT);

// ---------- Background self-load generator ----------
// Keeps MELT telemetry (metrics + logs + traces) flowing so the live
// telemetry panel is never empty, while respecting the injected fault mode.
const loadInterval = Number(process.env.LOAD_INTERVAL_MS || 6000);
if (process.env.LOAD_ENABLED !== 'false') {
  const base = `http://127.0.0.1:${API_PORT}`;
  setInterval(async () => {
    const calls = [fetch(`${base}/checkout`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items: [{ sku: `sku_${Math.floor(Math.random() * 20)}` }] }),
    }).catch(() => {})];
    if (Math.random() < 0.3) calls.push(fetch(`${base}/products`).catch(() => {}));
    if (Math.random() < 0.15) calls.push(fetch(`${base}/trace-demo`).catch(() => {}));
    await Promise.all(calls);
  }, loadInterval).unref();
}
