# PostForge

Turn a blog article into editable drafts for X, LinkedIn and Instagram.

Built with FastAPI, LangChain, React and Vite. PostForge doesn’t store your articles or drafts on the server, but it sends the article text to your LLM provider. An optional voice profile (below) is kept only in your browser’s local storage.

## Setup

You need Ubuntu (or WSL2), Python 3 and Node 22 (install it with [nvm](https://github.com/nvm-sh/nvm)).

```bash
sudo apt install -y python3 python3-venv git curl
```

Backend:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
```

Set these in `backend/.env`. See `.env.example` for other options.

```env
LLM_BASE_URL=your-openai-compatible-url
LLM_API_KEY=your-api-key
LLM_MODEL=your-model-name
```

Never commit your key or put it in the frontend.

Frontend:

```bash
cd frontend
npm install
```

### Model limits

Generating drafts uses **one structured-output request for all selected
platforms** (plus at most one joint repair request if a draft is too long
or contains a banned word), rather than one request per platform.
Regenerate still makes one request for its single draft. Your provider must
support JSON-schema structured outputs (`response_format`).

Adjust these in `backend/.env` to suit your model, then restart the backend:

- `MAX_ARTICLE_CHARS`: longer articles are split, using one request per chunk. Raise it if your model allows many tokens but few requests.
- `LLM_MAX_RETRIES`: lower it if you have few requests per minute.
- `LLM_MAX_TOKENS`: defaults to 4096, because all selected drafts are returned in a single response. Raise it if drafts come back truncated.

> My setup: I use a model provider where requests run out much sooner than
> tokens. So I send more in each request and retry less, which helps me avoid
> rate limits. Change these settings to suit your own model.

## Run

Terminal 1:

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

Terminal 2:

```bash
cd frontend
npm run dev
```

Open http://localhost:5173.

## Use

**Voice profile (optional):** click **Add a voice profile**, paste 1–5 of your own posts (3–5 work best) and confirm you wrote them. It takes one request and is saved in your browser, where you can edit, disable or delete it.

1. Paste an article URL and pick your platforms.
2. Optionally set a tone, point of view and your take.
3. Generate, then edit, copy or regenerate.

If a page can’t be read, paste its text instead.

## Tests

```bash
cd backend && .venv/bin/pytest -q
cd ../frontend && npm test && npm run build
```

These tests don’t call a real LLM.

## Known limits

- DNS rebinding isn’t fully prevented, so don’t host this publicly as is.
- The 1 MB request limit relies on the `Content-Length` header.
- Rate limits are stored in memory, per process.
- Character counts can be off for emoji and links.
- JavaScript-heavy or paywalled pages may not load.
- Draft generation needs a provider that supports JSON-schema structured
  outputs, because all platforms are written in one response.
- A voice profile is only as good as its samples: 1 sample works, 3–5 are
  recommended, and it describes style — it cannot reproduce your voice exactly.
