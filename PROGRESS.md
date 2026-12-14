# PostForge progress

- Step 1: repo skeleton, env templates, `.gitignore`, README stub; real `.env` ignored.
- Step 2: FastAPI skeleton with `/api/health`, CORS for `http://localhost:5173`; missing `LLM_API_KEY` fails startup clearly.
- Step 3: Vite/React page pings `/api/health` through the dev proxy; Vitest/RTL health test passes; build passes.
- Step 4: Pydantic contracts + platform metadata, `/api/platforms`, error envelope; tests pass. `POST /api/generate` is a 501 stub until Phase C.
