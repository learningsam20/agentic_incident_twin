// Load injector for the demo: hammers the checkout-api to generate real MELT
// telemetry spikes, optionally toggles a fault mode first.
//
//   node load.js [mode] [durationSec] [ratePerSec]
//     mode: none | spike | failure   (also sets checkout-api fault mode)
//     durationSec: how long to run (default 60)
//     ratePerSec: requests per second (default 20)
'use strict';
const axios = require('axios');

const API = process.env.TARGET_APP_URL || 'http://localhost:5094';
const mode = process.argv[2] || process.env.FAULT_MODE || 'spike';
const durationSec = Number(process.argv[3] || 60);
const ratePerSec = Number(process.argv[4] || 20);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function main() {
  const start = Date.now();
  let sent = 0, ok = 0, errs = 0;

  try {
    await axios.post(`${API}/fault/${mode}`);
    console.log(`[loadgen] fault mode set to "${mode}" on ${API}`);
  } catch (e) {
    console.error(`[loadgen] could not set fault mode (${e.message}) - continuing`);
  }

  console.log(`[loadgen] firing ${ratePerSec} req/s at ${API} for ${durationSec}s`);
  const iv = setInterval(() => {
    for (let i = 0; i < ratePerSec; i++) {
      sent++;
      const req = Math.random() < 0.35
        ? axios.get(`${API}/products`)
        : axios.post(`${API}/checkout`, { items: Array(Math.ceil(Math.random() * 5)).fill({ sku: 'x' }) });
      req.then(() => ok++).catch(() => errs++);
    }
  }, 1000);

  await sleep(durationSec * 1000);
  clearInterval(iv);

  console.log(`[loadgen] done: sent=${sent} ok=${ok} errors=${errs} in ${((Date.now() - start) / 1000).toFixed(1)}s`);
  console.log('[loadgen] CloudWatch alarm will fire when p99 > threshold - watch the Command Center');
  process.exit(0);
}

main().catch((e) => { console.error(e); process.exit(1); });
