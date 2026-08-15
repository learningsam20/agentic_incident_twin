// CockroachDB connection for the checkout app (Postgres wire protocol).
'use strict';
const { Client } = require('pg');

// 'require' disables cert pinning (CockroachDB Cloud serves a private CA).
function pgSsl(mode) {
  if (mode === 'verify-full') return true;
  if (mode === 'require' || mode === 'verify-ca') return { rejectUnauthorized: false };
  return undefined;
}

const pg = new Client({
  host: process.env.COCKROACH_HOST || process.env.CHECKOUT_DB_HOST || 'localhost',
  port: Number(process.env.COCKROACH_PORT || process.env.CHECKOUT_DB_PORT || 26257),
  user: process.env.COCKROACH_USER || 'root',
  password: process.env.COCKROACH_PASSWORD || undefined,
  database: process.env.CHECKOUT_DB || 'checkout',
  ssl: pgSsl(process.env.COCKROACH_SSLMODE),
});

async function init() {
  await pg.connect();
  await pg.query(`CREATE TABLE IF NOT EXISTS products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name STRING NOT NULL,
    price DECIMAL(10,2) NOT NULL
  )`);
  const { rows } = await pg.query('SELECT count(*) AS n FROM products');
  if (Number(rows[0].n) === 0) {
    await pg.query(`INSERT INTO products (name, price) VALUES
      ('Wireless Mouse', 29.99), ('Mechanical Keyboard', 129.00), ('4K Monitor', 499.99),
      ('USB-C Hub', 49.50), ('Standing Desk', 649.00), ('Webcam 1080p', 89.99)`);
  }
  console.log('[checkout-api] CockroachDB connected, products table ready');
}

init().catch((err) => {
  console.error('[checkout-api] DB init failed:', err.message);
});

module.exports = { pg, init };
