"""FastAPI entrypoint for CodeAtlas."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.db import storage
from app.models import RepoAnalyzeRequest, RepoAnalyzeResponse, RoadmapRequest, RoadmapResponse
from app.services.github_analyzer import analyze_github_repository, get_sample_repo_analysis
from app.services.langgraph_agent import generate_career_roadmap

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="RepoScan Roadmap API",
    description="Role-based roadmap, interview prep, GitHub visualization & API endpoint identifier.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "RepoScan Roadmap",
        "groq_configured": settings.has_groq_key,
        "storage_backend": storage.backend_name,
    }


@app.post("/api/repo/analyze", response_model=RepoAnalyzeResponse)
async def analyze_repo(req: RepoAnalyzeRequest) -> RepoAnalyzeResponse:
    try:
        result = await analyze_github_repository(
            req.repo_url,
            max_files_to_scan=req.max_files_to_scan,
            storage_backend=storage.backend_name,
        )
        backend = await storage.save_repo_analysis(
            {
                "repo": result.repo,
                "total_files": result.total_files,
                "endpoint_count": len(result.endpoints),
                "languages": result.languages,
            }
        )
        result.storage_backend = backend
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to analyze repository: {exc}") from exc


@app.get("/api/repo/sample", response_model=RepoAnalyzeResponse)
async def sample_repo() -> RepoAnalyzeResponse:
    result = get_sample_repo_analysis(storage_backend=storage.backend_name)
    await storage.save_repo_analysis(
        {
            "repo": result.repo,
            "total_files": result.total_files,
            "endpoint_count": len(result.endpoints),
            "languages": result.languages,
        }
    )
    return result


@app.post("/api/roadmap/generate", response_model=RoadmapResponse)
async def create_roadmap(req: RoadmapRequest) -> RoadmapResponse:
    try:
        result = generate_career_roadmap(req, storage_backend=storage.backend_name)
        backend = await storage.save_roadmap(
            {
                "target_role": result.target_role,
                "experience_level": result.experience_level,
                "mode": result.mode,
                "phase_count": len(result.phases),
            }
        )
        result.storage_backend = backend
        return result
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/history")
async def get_history() -> dict[str, object]:
    return await storage.get_history()
