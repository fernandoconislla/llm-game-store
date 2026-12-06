# LLM Game Store frontend

React, TypeScript and Vite. Use Node.js 20.19+ or 22.12+.

Start the store API (see the repository README) on port 8800, then for frontend development:

```sh
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. Vite proxies `/api` and `/images` to the API. Set `STORE_API_TARGET` to override the default `http://127.0.0.1:8800`. Run `npm run build` to generate `dist/`; Vite reuses the root `public/` directory for shared assets.

The prototype includes title search, game detail and platform offers, account sign-in, single-game demo checkout, order history, licenses in the account library, and LevelUp with conversation history. Data comes from the local store API. Demo accounts are fictional, purchases don't collect payment, and there is no account registration. The frontend keeps the access token in memory only, so refreshing the page requires signing in again. LevelUp needs the API and the configured Ollama model.
