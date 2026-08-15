// Live status & eCommerce UI for the Acme App on port 5093.
'use strict';
const http = require('http');

function createUiServer(port) {
  const api = `http://localhost:${process.env.APP_API_PORT || 5094}`;
  const backend = process.env.INCIDENT_TWIN_API || 'http://localhost:5091';
  const server = http.createServer((_req, res) => {
    res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
    res.end(html(api, backend));
  });
  server.listen(port, '0.0.0.0', () => console.log(`[acme-app] Storefront UI listening on :${port}`));
  return server;
}

function html(api, backend) {
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Acme Storefront · Operational Impact</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;600;700&display=swap" rel="stylesheet">
<style>
:root {
  --bg: #0b0e14;
  --panel: #131722;
  --panel-2: #1a202c;
  --panel-border: #262d3d;
  --text: #f0f3f8;
  --text-muted: #8c96a8;
  --accent: #5aa9ff;
  --ok: #00c48d;
  --ok-bg: rgba(0,196,141,0.12);
  --ok-border: #00c48d;
  --warn: #f5a623;
  --warn-bg: rgba(245,166,35,0.12);
  --warn-border: #f5a623;
  --bad: #ff5a48;
  --bad-bg: rgba(255,90,72,0.14);
  --bad-border: #ff5a48;
}
* { box-sizing: border-box; }
body {
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
  background: var(--bg);
  color: var(--text);
  margin: 0;
  padding: 0;
  min-height: 100vh;
}
.mono { font-family: 'JetBrains Mono', monospace; }
.app-header {
  background: var(--panel);
  border-bottom: 1px solid var(--panel-border);
  padding: 14px 28px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.brand { display: flex; align-items: center; gap: 12px; }
.brand-logo {
  width: 32px; height: 32px; background: linear-gradient(135deg, #5aa9ff, #0056b3);
  border-radius: 8px; display: flex; align-items: center; justify-content: center;
  font-weight: 800; font-size: 18px; color: #fff;
}
.brand-title { font-size: 17px; font-weight: 700; }
.brand-sub { font-size: 11px; color: var(--text-muted); }
.header-meta { display: flex; align-items: center; gap: 14px; }
.status-pill {
  padding: 4px 12px; border-radius: 20px; font-size: 12px; font-weight: 700;
  display: flex; align-items: center; gap: 6px;
}
.status-pill.ok { background: var(--ok-bg); color: var(--ok); border: 1px solid var(--ok-border); }
.status-pill.warn { background: var(--warn-bg); color: var(--warn); border: 1px solid var(--warn-border); }
.status-pill.bad { background: var(--bad-bg); color: var(--bad); border: 1px solid var(--bad-border); }
.dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
.dot.ok { background: var(--ok); box-shadow: 0 0 8px var(--ok); }
.dot.warn { background: var(--warn); box-shadow: 0 0 8px var(--warn); }
.dot.bad { background: var(--bad); box-shadow: 0 0 8px var(--bad); }

.main-container {
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 28px;
  display: grid;
  grid-template-columns: 1fr 340px;
  gap: 24px;
}

.section-title {
  font-size: 14px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.5px;
  color: var(--text-muted); margin-bottom: 12px; display: flex; align-items: center; justify-content: space-between;
}

/* Impact Banner */
.impact-banner {
  border-radius: 12px; padding: 16px 20px; margin-bottom: 20px;
  display: flex; align-items: flex-start; justify-content: space-between;
}
.impact-banner.ok { background: var(--ok-bg); border: 1px solid var(--ok-border); }
.impact-banner.warn { background: var(--warn-bg); border: 1px solid var(--warn-border); }
.impact-banner.bad { background: var(--bad-bg); border: 1px solid var(--bad-border); }
.impact-main { font-size: 15px; font-weight: 700; }
.impact-desc { font-size: 12px; margin-top: 4px; opacity: 0.9; }

/* Functional Matrix */
.matrix-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 24px; }
.matrix-card {
  background: var(--panel); border: 1px solid var(--panel-border); border-radius: 10px; padding: 12px 14px;
}
.matrix-card.impacted { border-color: var(--bad); background: var(--bad-bg); }
.matrix-card.degraded { border-color: var(--warn); background: var(--warn-bg); }
.matrix-label { font-size: 11px; color: var(--text-muted); text-transform: uppercase; font-weight: 600; }
.matrix-val { font-size: 14px; font-weight: 700; margin-top: 4px; display: flex; align-items: center; gap: 6px; }
.matrix-meta { font-size: 11px; color: var(--text-muted); margin-top: 4px; }

/* Products Grid */
.products-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; margin-bottom: 24px; }
.product-card {
  background: var(--panel); border: 1px solid var(--panel-border); border-radius: 12px; padding: 16px;
  display: flex; flex-direction: column; justify-content: space-between;
}
.product-head { display: flex; align-items: center; gap: 12px; }
.product-icon {
  width: 44px; height: 44px; background: var(--panel-2); border-radius: 10px;
  display: flex; align-items: center; justify-content: center; font-size: 22px;
}
.product-title { font-size: 14px; font-weight: 700; }
.product-sku { font-size: 11px; color: var(--text-muted); }
.product-body { margin: 12px 0; font-size: 12px; color: var(--text-muted); }
.product-foot { display: flex; align-items: center; justify-content: space-between; margin-top: auto; }
.product-price { font-size: 16px; font-weight: 800; color: #fff; }
.btn-buy {
  background: #2563eb; color: #fff; border: none; padding: 8px 16px; border-radius: 6px;
  font-weight: 600; font-size: 12px; cursor: pointer; transition: all 0.15s;
}
.btn-buy:hover { background: #1d4ed8; }
.btn-buy:disabled { opacity: 0.5; cursor: not-allowed; }

/* Side Panel */
.side-panel { display: flex; flex-direction: column; gap: 16px; }
.card { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 12px; padding: 16px; }
.btn-row { display: flex; gap: 8px; margin-top: 10px; }
.btn-fault {
  flex: 1; padding: 7px 10px; border-radius: 6px; border: 1px solid var(--panel-border);
  background: var(--panel-2); color: var(--text); font-size: 11px; font-weight: 600; cursor: pointer;
}
.btn-fault:hover { border-color: var(--accent); }
.btn-fault.active { background: #2563eb; border-color: #2563eb; color: #fff; }

.live-checkout-result {
  background: var(--panel-2); border: 1px solid var(--panel-border); border-radius: 8px; padding: 12px; margin-top: 10px;
  font-size: 12px;
}
</style>
</head>
<body>

<header class="app-header">
  <div class="brand">
    <div class="brand-logo">A</div>
    <div>
      <div class="brand-title">Acme Storefront & Operations</div>
      <div class="brand-sub">Live e-Commerce Platform · checkout-api target service (:5094)</div>
    </div>
  </div>
  <div class="header-meta">
    <a href="${backend}" target="_blank" style="color:var(--accent); font-size:12px; text-decoration:none; font-weight:600;">IncidentTwin Command Center ↗</a>
    <div id="headerStatus" class="status-pill ok">
      <span class="dot ok"></span>
      <span id="headerStatusText">OPERATIONAL</span>
    </div>
  </div>
</header>

<div class="main-container">
  <div class="left-col">
    <div id="impactBanner" class="impact-banner ok">
      <div>
        <div id="bannerMain" class="impact-main">All Customer Workflows Operational</div>
        <div id="bannerSub" class="impact-desc">Storefront catalog, shopping cart, and payment checkout endpoints are healthy.</div>
      </div>
      <div id="bannerBadge" class="status-pill ok">100% Availability</div>
    </div>

    <div class="section-title">Functional Impact Matrix</div>
    <div class="matrix-grid">
      <div id="card-checkout" class="matrix-card">
        <div class="matrix-label">Checkout Processing</div>
        <div id="val-checkout" class="matrix-val"><span class="dot ok"></span> 42 ms</div>
        <div id="sub-checkout" class="matrix-meta">POST /checkout · 200 OK</div>
      </div>
      <div id="card-catalog" class="matrix-card">
        <div class="matrix-label">Product Catalog</div>
        <div id="val-catalog" class="matrix-val"><span class="dot ok"></span> 14 ms</div>
        <div id="sub-catalog" class="matrix-meta">GET /products · 20 items</div>
      </div>
      <div id="card-db" class="matrix-card">
        <div class="matrix-label">Database Tier</div>
        <div id="val-db" class="matrix-val"><span class="dot ok"></span> Healthy</div>
        <div id="sub-db" class="matrix-meta">checkout-db latency: 16ms</div>
      </div>
      <div id="card-health" class="matrix-card">
        <div class="matrix-label">Service Health</div>
        <div id="val-health" class="matrix-val"><span class="dot ok"></span> Healthy</div>
        <div id="sub-health" class="matrix-meta">GET /health · uptime 99.9%</div>
      </div>
    </div>

    <div class="section-title">Customer Storefront · Interactive Catalog</div>
    <div class="products-grid">
      <div class="product-card">
        <div class="product-head">
          <div class="product-icon">⌨️</div>
          <div>
            <div class="product-title">Acme Ergonomic Mechanical Keyboard</div>
            <div class="product-sku mono">sku_kbd_01 · In Stock</div>
          </div>
        </div>
        <div class="product-body">Ultra-low latency wireless mechanical switches with RGB backlight and hot-swappable PCB.</div>
        <div class="product-foot">
          <div class="product-price">$149.00</div>
          <button id="btn-buy-kbd" class="btn-buy" onclick="buyItem('sku_kbd_01', 'Acme Ergonomic Keyboard', 149)">⚡ Buy Now (Test /checkout)</button>
        </div>
      </div>

      <div class="product-card">
        <div class="product-head">
          <div class="product-icon">🎧</div>
          <div>
            <div class="product-title">Acme Pro Noise-Cancelling Headphones</div>
            <div class="product-sku mono">sku_hp_02 · In Stock</div>
          </div>
        </div>
        <div class="product-body">Spatial audio with adaptive active noise cancellation and 40-hour battery life.</div>
        <div class="product-foot">
          <div class="product-price">$299.00</div>
          <button id="btn-buy-hp" class="btn-buy" onclick="buyItem('sku_hp_02', 'Acme Pro Headphones', 299)">⚡ Buy Now (Test /checkout)</button>
        </div>
      </div>

      <div class="product-card">
        <div class="product-head">
          <div class="product-icon">🖥️</div>
          <div>
            <div class="product-title">Acme Ultra 4K Studio Display</div>
            <div class="product-sku mono">sku_dsp_03 · In Stock</div>
          </div>
        </div>
        <div class="product-body">32-inch 4K IPS panel with 99% DCI-P3 color gamut, 144Hz refresh, and 96W USB-C charging.</div>
        <div class="product-foot">
          <div class="product-price">$699.00</div>
          <button id="btn-buy-dsp" class="btn-buy" onclick="buyItem('sku_dsp_03', 'Acme 4K Studio Display', 699)">⚡ Buy Now (Test /checkout)</button>
        </div>
      </div>

      <div class="product-card">
        <div class="product-head">
          <div class="product-icon">🔐</div>
          <div>
            <div class="product-title">Acme Hardware Security Key FIDO2</div>
            <div class="product-sku mono">sku_key_04 · In Stock</div>
          </div>
        </div>
        <div class="product-body">FIPS 140-2 validated hardware authenticator with NFC and USB-C biometric fingerprint sensor.</div>
        <div class="product-foot">
          <div class="product-price">$55.00</div>
          <button id="btn-buy-key" class="btn-buy" onclick="buyItem('sku_key_04', 'Acme Security Key', 55)">⚡ Buy Now (Test /checkout)</button>
        </div>
      </div>
    </div>
  </div>

  <div class="side-panel">
    <div class="card">
      <div class="section-title" style="margin-top:0;">Live Checkout Test</div>
      <div class="muted">Click any "Buy Now" button above to send a real-time order transaction to <code class="mono">POST /checkout</code>.</div>
      <div id="checkoutResult" class="live-checkout-result">
        <div class="muted">Ready. Click a product to test checkout latency & success.</div>
      </div>
    </div>

    <div class="card">
      <div class="section-title" style="margin-top:0;">Simulate Fault Mode</div>
      <div class="muted" style="font-size:11px;">Inject anomalies into <code class="mono">checkout-api</code> to observe functional degradation:</div>
      <div class="btn-row">
        <button id="btnFaultNone" class="btn-fault active" onclick="setFault('none')">✓ Normal</button>
        <button id="btnFaultSpike" class="btn-fault" onclick="setFault('spike')">⚠️ Spike</button>
        <button id="btnFaultFail" class="btn-fault" onclick="setFault('failure')">❌ Failure</button>
      </div>
    </div>

    <div class="card">
      <div class="section-title" style="margin-top:0;">IncidentTwin Correlation</div>
      <div id="incCorrelate" style="font-size:12px;">
        <div class="muted">Scanning active incidents...</div>
      </div>
    </div>
  </div>
</div>

<script>
const API = ${JSON.stringify(api)};
const BACKEND = ${JSON.stringify(backend)};
const el = (id) => document.getElementById(id);

async function setFault(mode) {
  try {
    await fetch(API + '/fault/' + mode, { method: 'POST' });
    document.querySelectorAll('.btn-fault').forEach(b => b.classList.remove('active'));
    if (mode === 'none') el('btnFaultNone').classList.add('active');
    if (mode === 'spike') el('btnFaultSpike').classList.add('active');
    if (mode === 'failure') el('btnFaultFail').classList.add('active');
    tick();
  } catch (e) {
    alert('Failed to set fault: ' + e.message);
  }
}

async function buyItem(sku, title, price) {
  const resBox = el('checkoutResult');
  resBox.innerHTML = '<span style="color:var(--accent)">⏳ Processing order for ' + title + '...</span>';
  const t0 = performance.now();
  try {
    const res = await fetch(API + '/checkout', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ items: [{ sku: sku, qty: 1, price: price }] })
    });
    const ms = Math.round(performance.now() - t0);
    const data = await res.json();
    if (res.ok) {
      resBox.innerHTML = '<div style="color:var(--ok); font-weight:700;">✓ Order Placed (' + ms + ' ms)</div>' +
        '<div class="mono" style="font-size:11px; margin-top:4px;">ID: ' + (data.order_id || 'ord_success') + '</div>' +
        '<div class="muted" style="font-size:11px;">Item: ' + title + ' · $' + price + '</div>';
    } else {
      resBox.innerHTML = '<div style="color:var(--bad); font-weight:700;">✕ Checkout Failed (' + ms + ' ms)</div>' +
        '<div style="font-size:11px; color:var(--bad); margin-top:2px;">' + (data.error || 'Internal Error 500') + '</div>';
    }
  } catch (err) {
    const ms = Math.round(performance.now() - t0);
    resBox.innerHTML = '<div style="color:var(--bad); font-weight:700;">✕ Network / API Failure (' + ms + ' ms)</div>' +
      '<div style="font-size:11px; color:var(--text-muted);">' + err.message + '</div>';
  }
}

async function probe(url, method = 'GET', body = null) {
  const t0 = performance.now();
  try {
    const r = await fetch(url, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined
    });
    const ms = Math.round(performance.now() - t0);
    const data = await r.json().catch(() => null);
    return { ok: r.ok, status: r.status, ms, data };
  } catch (e) {
    return { ok: false, status: 0, ms: Math.round(performance.now() - t0), data: null };
  }
}

async function tick() {
  const statusRes = await probe(API + '/status');
  const healthRes = await probe(API + '/health');
  const prodRes = await probe(API + '/products');
  const checkRes = await probe(API + '/checkout', 'POST', { items: [{ sku: 'probe', qty: 1 }] });

  const faultMode = (statusRes.data && statusRes.data.faultMode) || 'none';

  // Update fault buttons
  document.querySelectorAll('.btn-fault').forEach(b => b.classList.remove('active'));
  if (faultMode === 'none') el('btnFaultNone').classList.add('active');
  if (faultMode === 'spike') el('btnFaultSpike').classList.add('active');
  if (faultMode === 'failure') el('btnFaultFail').classList.add('active');

  // Matrix Card: Checkout
  const coCard = el('card-checkout');
  if (!checkRes.ok) {
    coCard.className = 'matrix-card impacted';
    el('val-checkout').innerHTML = '<span class="dot bad"></span> FAILING';
    el('sub-checkout').textContent = 'POST /checkout · 500 Error (' + checkRes.ms + 'ms)';
  } else if (checkRes.ms > 250 || faultMode === 'spike') {
    coCard.className = 'matrix-card degraded';
    el('val-checkout').innerHTML = '<span class="dot warn"></span> ' + checkRes.ms + ' ms';
    el('sub-checkout').textContent = 'POST /checkout · Degraded Latency';
  } else {
    coCard.className = 'matrix-card';
    el('val-checkout').innerHTML = '<span class="dot ok"></span> ' + checkRes.ms + ' ms';
    el('sub-checkout').textContent = 'POST /checkout · 200 OK';
  }

  // Matrix Card: Catalog
  el('val-catalog').innerHTML = (prodRes.ok ? '<span class="dot ok"></span> ' : '<span class="dot bad"></span> ') + prodRes.ms + ' ms';

  // Matrix Card: Health
  el('val-health').innerHTML = healthRes.ok ? '<span class="dot ok"></span> Healthy' : '<span class="dot bad"></span> Down';

  // IncidentTwin correlation
  let activeInc = null;
  let resolvedInc = null;
  try {
    const incRes = await probe(BACKEND + '/api/incidents?limit=50');
    if (incRes.ok && Array.isArray(incRes.data)) {
      activeInc = incRes.data.find(i => ['DETECTED', 'RUNNING', 'WAITING_APPROVAL', 'REMEDIATING'].includes(i.status) && (i.service_id === 'checkout-api' || i.service_id === 'checkout-db'));
      resolvedInc = incRes.data.find(i => i.status === 'RESOLVED' && (i.service_id === 'checkout-api' || i.service_id === 'checkout-db'));
      if (activeInc) {
        el('incCorrelate').innerHTML = '<div style="color:var(--warn); font-weight:700; margin-bottom:4px;">● Active Incident ' + (activeInc.inc_num || activeInc.incident_id.slice(0,8)) + '</div>' +
          '<div style="font-size:11px; color:var(--text);">' + (activeInc.symptom_description || activeInc.service_id) + '</div>' +
          '<div class="muted" style="margin-top:4px; font-size:11px;">Status: <b style="color:var(--text)">' + activeInc.status + '</b></div>';
      } else if (resolvedInc) {
        el('incCorrelate').innerHTML = '<div style="color:var(--ok); font-weight:700; margin-bottom:4px;">✓ Incident ' + (resolvedInc.inc_num || resolvedInc.incident_id.slice(0,8)) + ' RESOLVED</div>' +
          '<div style="font-size:11px; color:var(--text);">' + (resolvedInc.symptom_description || resolvedInc.service_id) + '</div>' +
          '<div style="margin-top:4px; font-size:11px; color:var(--ok);"><b>Corrected Metric:</b> latency ' + checkRes.ms + 'ms (within SLA &lt; 100ms)</div>';
      } else {
        el('incCorrelate').innerHTML = '<div style="color:var(--ok); font-weight:600;">✓ No active incidents on checkout services</div><div class="muted" style="font-size:11px; margin-top:2px;">Autonomous agents standing by.</div>';
      }
    }
  } catch (e) {}

  // Overall banner
  const banner = el('impactBanner');
  const headerPill = el('headerStatus');
  const headerText = el('headerStatusText');

  if (!healthRes.ok) {
    banner.className = 'impact-banner bad';
    headerPill.className = 'status-pill bad';
    headerText.textContent = 'SERVICE DOWN';
    el('bannerMain').textContent = 'CRITICAL OUTAGE: Service Unreachable';
    el('bannerSub').textContent = 'The checkout-api server is down or unresponsive to health probes.';
    el('bannerBadge').className = 'status-pill bad';
    el('bannerBadge').textContent = '0% Availability';
  } else if (!checkRes.ok || faultMode === 'failure') {
    banner.className = 'impact-banner bad';
    headerPill.className = 'status-pill bad';
    headerText.textContent = 'CHECKOUT IMPACTED';
    el('bannerMain').textContent = 'IMPACTED FUNCTIONALITY: Order Checkout Failing';
    el('bannerSub').textContent = 'POST /checkout is returning 500 errors. Customers cannot place orders.';
    el('bannerBadge').className = 'status-pill bad';
    el('bannerBadge').textContent = 'Checkout Down';
  } else if (checkRes.ms > 250 || faultMode === 'spike') {
    banner.className = 'impact-banner warn';
    headerPill.className = 'status-pill warn';
    headerText.textContent = 'DEGRADED LATENCY';
    el('bannerMain').textContent = 'DEGRADED FUNCTIONALITY: Elevated Latency on Checkout';
    el('bannerSub').textContent = 'POST /checkout response times elevated (' + checkRes.ms + 'ms). Transactions are slow but completing.';
    el('bannerBadge').className = 'status-pill warn';
    el('bannerBadge').textContent = 'High Latency';
  } else if (resolvedInc && !activeInc) {
    banner.className = 'impact-banner ok';
    headerPill.className = 'status-pill ok';
    headerText.textContent = 'OPERATIONAL (RESOLVED)';
    el('bannerMain').textContent = 'All Customer Workflows Operational · Restored';
    el('bannerSub').innerHTML = 'Impacted metric corrected: <b style="color:var(--ok)">POST /checkout response time restored to ' + checkRes.ms + ' ms</b> (Incident ' + (resolvedInc.inc_num || resolvedInc.incident_id.slice(0,8)) + ' remediated).';
    el('bannerBadge').className = 'status-pill ok';
    el('bannerBadge').textContent = 'Resolved · 100% Health';
  } else {
    banner.className = 'impact-banner ok';
    headerPill.className = 'status-pill ok';
    headerText.textContent = 'OPERATIONAL';
    el('bannerMain').textContent = 'All Customer Workflows Operational';
    el('bannerSub').textContent = 'Storefront catalog, shopping cart, and payment checkout endpoints are healthy.';
    el('bannerBadge').className = 'status-pill ok';
    el('bannerBadge').textContent = '100% Availability';
  }
}

tick();
setInterval(tick, 4000);
</script>
</body>
</html>`;
}

module.exports = { createUiServer };
