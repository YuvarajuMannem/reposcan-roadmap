# RepoScan Roadmap

**Live App:** https://reposcan-roadmap-yuvarajus-projects-e7a6bfc9.vercel.app

RepoScan Roadmap helps developers understand any public GitHub codebase in seconds and generate a personalized learning roadmap and interview prep plan for their target engineering role.

---

## What It Does

1. **GitHub Repo Visualizer:** Paste any public GitHub URL or `owner/repo` slug (for example, `tiangolo/fastapi`) and get an interactive folder-structure diagram plus a language breakdown.
2. **Automatic API Endpoint Finder:** Scans Python (`FastAPI`, `Flask`), JavaScript/TypeScript (`Express.js`), and Java (`Spring Boot`) files to list every REST route, HTTP method, handler name, and file location.
3. **Personalized Role Roadmap & Interview Prep:** Uses a 3-step **LangGraph** workflow powered by **Groq** (`llama-3.3-70b-versatile`) to spot your skill gaps, build a 4-phase study plan, and generate technical + system design interview questions tailored to the repo you analyzed.
4. **MongoDB History:** Saves past repository scans and roadmaps to MongoDB (and automatically falls back to in-memory storage when no database URI is set, so it still runs locally with zero setup).

---

## How It Works

```text
Browser UI  --->  FastAPI Backend  --->  GitHub REST API (Tree + AST/Regex Scan)
                       |
                       +--->  LangGraph Agent (Profile -> Roadmap -> Interview Prep) ---> Groq API
                       |
                       +--->  MongoDB (Saved Analyses & Roadmaps)
```

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, Pydantic, HTTPX
- **AI Workflow:** LangChain, LangGraph, Groq API (`langchain-groq`)
- **Database:** MongoDB (`motor` / `pymongo`)
- **Frontend:** HTML, Tailwind CSS, Mermaid.js

---

## Run It Locally

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Then open `http://localhost:8000` in your browser.

### Environment Variables (`.env`)

- `GROQ_API_KEY` — Your Groq API key from [console.groq.com](https://console.groq.com) *(without it, the app runs in built-in offline demo mode)*
- `GROQ_MODEL` — Defaults to `llama-3.3-70b-versatile`
- `MONGODB_URI` — Your MongoDB Atlas URI *(optional locally; uses in-memory fallback if omitted)*
- `MONGODB_DB` — Database name (default: `codeatlas`)
- `GITHUB_TOKEN` — Optional GitHub token to avoid GitHub's 60 requests/hour unauthenticated limit

---

## Main API Endpoints

- `GET /api/health` — Check backend status, Groq config, and storage backend
- `POST /api/repo/analyze` — Analyze any public GitHub repository and extract API routes
- `GET /api/repo/sample` — Load a sample repository analysis
- `POST /api/roadmap/generate` — Generate a role-based roadmap and interview questions
- `GET /api/history` — View recent analyses and generated roadmaps

---

## Run Tests

```bash
python -m unittest discover -s tests -v
```
