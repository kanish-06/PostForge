# PostForge

Turn a blog article into ready-to-edit drafts for X, LinkedIn, and Instagram.

This repository is being built phase by phase from `PLAN.md`. The backend is a
FastAPI app; the frontend is a Vite + React app.

## Local setup (coming as phases land)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env   # add your LLM key
uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

The backend reads `backend/.env`. Never commit that file or a real API key.
