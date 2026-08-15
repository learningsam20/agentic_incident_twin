import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const BACKEND = process.env.BACKEND_PORT || '5091';

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: Number(process.env.FRONTEND_PORT || 5090),
    proxy: {
      '/api': { target: `http://localhost:${BACKEND}`, changeOrigin: true },
      '/telemetry': { target: `http://localhost:${BACKEND}`, changeOrigin: true },
      '/ws': { target: `ws://localhost:${BACKEND}`, ws: true },
    },
  },
});
