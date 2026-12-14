# PostForge progress

- Step 1: repo skeleton, env templates, `.gitignore`, README stub; real `.env` ignored.
- Step 2: FastAPI skeleton with `/api/health`, CORS for `http://localhost:5173`; missing `LLM_API_KEY` fails startup clearly.
- Step 3: Vite/React page pings `/api/health` through the dev proxy; Vitest/RTL health test passes; build passes.
- Step 4: Pydantic contracts + platform metadata, `/api/platforms`, error envelope; tests pass. `POST /api/generate` is a 501 stub until Phase C.
- Step 5: URL guard rejects bad schemes, credentials, ports, local/metadata names, legacy numeric IPs, and any non-public DNS answer; 46 tests pass without network.
- Step 6: `SafeSession` validates every redirect hop, caps bodies at 2 MB, rejects non-text types, times out, and ignores proxy env; 17 tests pass.
- Step 7: `scrape_url` runs `WebBaseLoader.scrape()` through `SafeSession`, extracts title/main text, maps 403/empty pages, and blocks private URLs/redirects; 5 local-server tests pass.
- Step 8: `prepare_article` normalizes whitespace, enforces 200/8,000/100,000 limits, condenses via an injected function, truncates with a warning, and returns a `Document`; 7 tests pass.
- Step 9: `llm.py` builds `ChatOpenAI` only from settings (`use_responses_api=False`) and maps provider errors; `python -m app.llm_smoke` is added. Real-LLM smoke/integration check **passed**; 9 fake-model tests pass.
- Step 10: one prompt template wraps the article in a random boundary token, fills platform rules from a single source, and adds the regeneration block; 11 tests pass.
- Step 11: the generator cleans fences/labels/HTML/URLs, dedupes hashtags, appends the source link only if it fits, and runs one length repair; 16 tests pass.
- Step 12: `/api/generate` wires the URL guard, scraper, article condensing, and generator; partial per-platform errors are returned, and both/missing sources or no platforms return 400; 14 API tests pass.
- Step 13: `/api/regenerate` runs one chain at temperature 0.9 from stored text, never scrapes, and returns exactly one draft; full suite is 125 passed, 1 integration deselected.
- Follow-up: `GenerateRequest` and `RegenerateRequest` accept optional `source_url`; it must be a normal http(s) URL, is used only as the draft link, and is never fetched or resolved. Full suite now 136 passed, 1 integration deselected.
- Step 14: request-ID middleware echoes `X-Request-ID`, logs one privacy-safe summary line, and a generic handler keeps unexpected errors at 500 `INTERNAL_ERROR`.
- Step 14: expected scrape/LLM failures (403, timeout, 429, 401) keep their documented status/code; responses never echo the key or article text. 7 error tests pass.
- Step 15: per-IP sliding-window limiter (`RATE_LIMITED`/429 + `Retry-After`, settings-driven) on `POST /api/generate` and `/api/regenerate`, plus a 1 MB `Content-Length` body cap (413); `/api/health` stays exempt. 4 tests pass.
- Step 16: per-platform sequential generation with partial failures (already covered in step 12) plus an LLM semaphore (4 slots, 5 s queue timeout → 503 `BUSY`; slot released on failure). 5 tests pass; full suite 152 passed, 1 integration deselected.
