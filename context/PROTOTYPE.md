# LLM Game Store storefront prototype

- React/TypeScript and the commercial API are kept in separate directories. Production serves the built React app and JSON API on one origin (port 8800 by default). Ollama remains internal in Docker.
- The main brand stays LLM Game Store, with the approved green, black and white palette. Each of the 20 original SIMA Store covers is matched by numeric ID and title from SIMA Store commit `1608b861f70e2fc2d55dff47615e9faf989c8a21`. The startup migration replaces only the standard placeholder on matching catalog entries and leaves custom images alone.
- Guest browsing, catalog search, detail, demo sign-in, simulated checkout, orders, library and LevelUp are in scope. No registration, payment processor, refunds, coupons or support tickets.
- RAG retrieves public store documents; optional native tools obtain current commercial data without giving the model access to SQLite, credentials, or another account.
- No intentional vulnerabilities are part of this prototype.
