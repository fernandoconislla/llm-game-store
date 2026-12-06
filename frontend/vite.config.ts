import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';
const target = process.env.STORE_API_TARGET || 'http://127.0.0.1:8100';
export default defineConfig({
  plugins: [react()],
  publicDir: fileURLToPath(new URL('../public', import.meta.url)),
  server: { host: '127.0.0.1', proxy: { '/api': target, '/images': target } },
  preview: { host: '127.0.0.1', proxy: { '/api': target, '/images': target } },
});
