# Frontend implementation — phase 1

Brand: Neural Play, LLM Game Store. Active palette: Neural Azure (approved 2026-12-07). React / TypeScript / Vite selected for the initial implementation; plain CSS to avoid unnecessary UI dependencies. Three base colors #00B4FF, #11151D, #FFFFFF; interface uses opacity-derived neutrals for hierarchy and borders, while brand assets remain strictly solid. Responsive grid, 2:3 game cards, keyboard focus, accessible search, loading/error/empty states. English UI.

Catalog uses GET /api/games?q= and detail GET /api/games/{id}; offers are rendered from actual data. No invented genre fields, prices or stock. Public browsing only at this stage. Authentication, shopping cart/checkout, account, library, orders and LevelUp remain pending. Existing backend and orchestrator untouched. Root public assets reused via Vite. Original SIMA Store covers not transferred in this change. Local build and browser validation pending; Docker integration pending.

The implementation status above describes phase 1 only; see ../PROTOTYPE.md for current capabilities. The palette revision updates brand assets and frontend styles only.
