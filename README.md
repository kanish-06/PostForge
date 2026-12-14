# PostForge

Turn a blog article into editable drafts for X, LinkedIn and Instagram.

Built with FastAPI, LangChain, React and Vite. PostForge doesn’t store your articles or drafts, but it sends the article text to your LLM provider.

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

Adjust these in `backend/.env` to suit your model, then restart the backend:

- `MAX_ARTICLE_CHARS`: longer articles are split, using one request per chunk. Raise it if your model allows many tokens but few requests.
- `LLM_MAX_RETRIES`: lower it if you have few requests per minute.
- `LLM_MAX_TOKENS`: raise it if### My setup

### My setup

I use a model provider, where requests run out much sooner than tokens. So I send more in each request and retry less, which helps me avoid rate limits. Change these settings to suit your own model.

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

1. Paste an article URL, pick your platforms and click **Generate drafts**.
2. If the page can’t be read, paste the article text instead.
3. Edit, copy or regenerate each draft.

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