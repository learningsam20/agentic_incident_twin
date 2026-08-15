// OpenTelemetry bootstrap - MUST be loaded before express/pg so the
// auto-instrumentations can patch them. Exports MELT (traces, metrics, logs)
// to the CloudWatch simulator (backend) and (optionally) a real OTLP collector.
'use strict';

const { NodeSDK } = require('@opentelemetry/sdk-node');
const { getNodeAutoInstrumentations } = require('@opentelemetry/auto-instrumentations-node');
const { BatchSpanProcessor } = require('@opentelemetry/sdk-trace-base');
const { PeriodicExportingMetricReader } = require('@opentelemetry/sdk-metrics');
const { LoggerProvider, BatchLogRecordProcessor } = require('@opentelemetry/sdk-logs');
const { logs } = require('@opentelemetry/api-logs');
const { resourceFromAttributes } = require('@opentelemetry/resources');
const { HttpTraceExporter, HttpMetricExporter, HttpLogExporter } = require('./exporters');

// Logs: wired directly (0.221 config shape) so every structured log record
// reaches the CloudWatch-simulator exporter.
const logProvider = new LoggerProvider({
  resource: resourceFromAttributes({ 'service.name': 'checkout-api' }),
  processors: [new BatchLogRecordProcessor({ exporter: new HttpLogExporter() })],
});
logs.setGlobalLoggerProvider(logProvider);

const sdk = new NodeSDK({
  serviceName: 'checkout-api',
  instrumentations: [
    getNodeAutoInstrumentations({
      '@opentelemetry/instrumentation-http': {
        enabled: true,
        // Don't create spans for the app's own telemetry export POSTs to the
        // CloudWatch simulator (avoids self-instrumentation noise in traces).
        ignoreOutgoingRequestHook: (req) => (req.path || '').includes('/telemetry/ingest'),
      },
      '@opentelemetry/instrumentation-undici': {
        enabled: true,
        ignoreRequestHook: (request) => (request.path || '').includes('/telemetry/ingest'),
      },
      '@opentelemetry/instrumentation-express': { enabled: true },
      '@opentelemetry/instrumentation-pg': { enabled: true },
    }),
  ],
  spanProcessor: new BatchSpanProcessor(new HttpTraceExporter()),
  // Export cadence is a cost knob: faster = fresher charts, slower = fewer
  // ingest POSTs, fewer CRDB writes and fewer CloudWatch put_metric_data calls.
  metricReader: new PeriodicExportingMetricReader({
    exporter: new HttpMetricExporter(),
    exportIntervalMillis: Number(process.env.METRIC_EXPORT_INTERVAL_MS || 15000),
  }),
});

sdk.start();

console.log('[otel] checkout-api instrumented: traces+metrics+logs -> CloudWatch simulator');
module.exports = sdk;
