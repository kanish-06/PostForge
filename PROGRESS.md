# PostForge progress

- Step 1: repo skeleton, env templates, `.gitignore`, README stub; real `.env` ignored.
- Step 2: FastAPI skeleton with `/api/health`, CORS for `http://localhost:5173`; missing `LLM_API_KEY` fails startup clearly.
- Step 3: Vite/React page pings `/api/health` through the dev proxy; Vitest/RTL health test passes; build passes.
- Step 4: Pydantic contracts + platform metadata, `/api/platforms`, error envelope; tests pass. `POST /api/generate` is a 501 stub until Phase C.
- Step 5: URL guard rejects bad schemes, credentials, ports, local/metadata names, legacy numeric IPs, and any non-public DNS answer; 46 tests pass without network.
- Step 6: `SafeSession` validates every redirect hop, caps bodies at 2 MB, rejects non-text types, times out, and ignores proxy env; 17 tests pass.
- Step 7: `scrape_url` runs `WebBaseLoader.scrape()` through `SafeSession`, extracts title/main text, maps 403/empty pages, and blocks private URLs/redirects; 5 local-server tests pass.
- Step 8: `prepare_article` normalizes whitespace, enforces 200/8,000/100,000 limits, condenses via an injected function, truncates with a warning, and returns a `Document`; 7 tests pass.
