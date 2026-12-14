# PostForge

Turn a blog article into ready-to-edit drafts for X, LinkedIn, and Instagram.
Paste a public article URL (or the article text if scraping fails), pick the
platforms, and copy or regenerate each draft.

Stack: FastAPI + LangChain (backend), Vite + React (frontend). Nothing is
saved on the server: the article text and drafts live only in the browser.

## Setup (Ubuntu / WSL2 Ubuntu)

Prerequisites:

```bash
sudo apt update
sudo apt install -y python3 python3-venv git curl
```

For Node, use a current LTS (22 recommended; the Vite version used here needs
Node 20.19+ or 22.12+). Ubuntu's packaged `nodejs` can be too old, so install
Node with [nvm](https://github.com/nvm-sh/nvm) and then:

```bash
nvm install 22
nvm use 22
node -v   # should print v22.x
```

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

### Add your LLM settings (not committed)

```bash
cp .env.example .env
nano .env    # fill in your real values
```

`backend/.env` is git-ignored (verify with `git check-ignore -v backend/.env`)
and must never be committed. The backend refuses to start without a key.
Settings (see `backend/.env.example` for the full list):

| Variable | Meaning |
|---|---|
| `LLM_BASE_URL` | OpenAI-compatible API base URL |
| `LLM_API_KEY` | **Secret.** Backend only — never put it in the frontend or any `VITE_*` variable |
| `LLM_MODEL` | Model identifier |
| `LLM_TEMPERATURE` / `LLM_MAX_TOKENS` / `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | Generation defaults |
| `MAX_ARTICLE_CHARS` / `MAX_INPUT_CHARS` | Condense threshold (8000) / hard input cap (100000) |
| `SCRAPE_TIMEOUT_SECONDS` / `MAX_SCRAPE_BYTES` | Scrape timeout and 2 MB page cap |
| `ALLOWED_ORIGINS` | CORS origins, default `http://localhost:5173` |
| `RATE_LIMIT_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | Per-IP limit, default 10 per 600 s |

If a key is ever committed or printed, rotate it — deleting the commit is not
enough.

### Frontend

```bash
cd frontend
npm install
```

Only public configuration belongs in the frontend (`VITE_API_BASE_URL=/api`,
see `frontend/.env.example`). Vite exposes every `VITE_*` variable to the
browser, so no secrets there.

## Run

Two terminals:

```bash
# terminal 1 — backend on http://localhost:8000
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

```bash
# terminal 2 — frontend on http://localhost:5173 (proxies /api to the backend)
cd frontend
npm run dev
```

Open http://localhost:5173 in your browser (on WSL2, `localhost` normally
works from Windows too).

## Use

1. Choose **URL** mode, paste a public `http(s)` article URL, tick at least
   one platform, and click **Generate drafts**.
2. If the page blocks scraping or has too little readable text, the form
   switches to text mode, keeps your URL as the source link, and focuses the
   textarea — paste the article text and generate again.
3. Edit any draft, watch its character count, and click **Copy** (copies the
   exact text shown, hashtags included).
4. **Regenerate** rewrites only that one card.

## Tests

```bash
cd backend && pytest -q          # no network, no real LLM (integration deselected)
cd frontend && npm test          # Vitest + React Testing Library
cd frontend && npm run build     # production build
```

The real-LLM integration test is opt-in and makes real API calls:

```bash
cd backend && pytest -q -m integration   # requires a real key in backend/.env
```

### Manual end-to-end checklist

- [ ] Page loads at `localhost:5173`, health status shows API ok.
- [ ] URL mode: valid article URL + one platform → drafts appear, counts fit.
- [ ] Empty/invalid URL or no platform → submit stays disabled with a hint.
- [ ] Blocked/empty page → switches to text mode, URL kept, textarea focused.
- [ ] Text mode generates drafts; long articles show the condensed notice.
- [ ] Editing a draft updates its count (over-limit is flagged); Copy puts
      exactly the shown text — hashtags included — on the clipboard.
- [ ] Regenerate changes only the clicked card; a failure keeps the old draft.
- [ ] Whole flow works with the keyboard only; check the layout at 375 px.

## Known limits

- **DNS rebinding (residual risk).** URLs are validated (scheme, credentials,
  ports, hostnames, and every resolved IP must be public) immediately before
  each fetch/redirect hop, but validation and connecting are separate steps:
  a short-TTL hostname could resolve to a public address during validation
  and a private one during connection. For a public deployment, use an
  egress proxy or IP-pinning fetch instead of relying on the guard alone.
- **Body-size check.** The 1 MB request cap is enforced from the
  `Content-Length` header at middleware level. Requests sent without a
  `Content-Length` (e.g. chunked) are not counted by that check, although
  Pydantic field limits still apply (article text ≤ 100,000 chars, URLs
  ≤ 2,048 chars).
- **Rate limiting is per-process and in memory** (10 requests / 10 min per
  IP by default, `429` + `Retry-After`); multi-worker deployments need a
  shared store such as Redis.
- **Character counts are approximate** for emoji and some Unicode sequences
  (the UI counts what will be copied; X counts a source link as 23 chars).
- **JavaScript-rendered pages** scrape as empty — paste the text instead
  (that is the built-in fallback). `robots.txt` is not parsed in v1, and
  paywalls/CAPTCHAs are never bypassed.
- Scraped pages are capped at 2 MB / 10 s with at most 3 redirects, each
  redirect re-validated.
