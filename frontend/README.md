# LLM Game Store frontend

React + TypeScript + Vite. Node.js 20.19+ or 22.12+.

Start the existing API on port 8100 first, then:

```sh
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173. Vite proxies /api and /images to the existing local API. Override STORE_API_TARGET if necessary. npm run build creates dist; preview is for local inspection only. The root public directory is reused for assets. Production Docker integration is not included yet.

Implemented: public catalog, title search, loading/error/empty states, game detail and platform offers, responsive design. Authentication, cart, orders, library and LevelUp are not implemented yet. No mock purchases or fabricated catalog data. No backend changes. Covers use the current API image paths or a brand fallback.
