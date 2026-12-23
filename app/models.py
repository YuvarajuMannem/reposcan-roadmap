"""Pydantic schemas for CodeAtlas requests and responses."""

from typing import Any
from pydantic import BaseModel, Field


class RepoAnalyzeRequest(BaseModel):
    repo_url: str = Field(..., description="GitHub repository URL or owner/repo slug")
    max_files_to_scan: int = Field(default=35, ge=5, le=100)


class DetectedEndpoint(BaseModel):
    method: str
    path: str
    framework: str
    handler: str
    file_path: str
    line: int


class RepoNode(BaseModel):
    id: str
    label: str
    node_type: str  # "repo", "directory", "file"
    parent: str | None = None
    language: str | None = None
    size: int = 0


class RepoAnalyzeResponse(BaseModel):
    repo: str
    default_branch: str
    total_files: int
    total_directories: int
    languages: dict[str, int]
    nodes: list[RepoNode]
    edges: list[dict[str, str]]
    endpoints: list[DetectedEndpoint]
    mermaid_diagram: str
    storage_backend: str


class RoadmapRequest(BaseModel):
    target_role: str = Field(..., min_length=2, description="Target engineering role")
    experience_level: str = Field(default="Intermediate")
    current_skills: list[str] = Field(default_factory=list)
    weekly_hours: int = Field(default=12, ge=1, le=80)
    repo_context: str | None = Field(
        default=None,
        description="Optional owner/repo slug to tailor interview questions to a codebase",
    )
    use_demo_fallback: bool = Field(
        default=True,
        description="Fallback to deterministic structured output if GROQ_API_KEY is not configured",
    )


class RoadmapResponse(BaseModel):
    target_role: str
    experience_level: str
    summary: str
    skill_gaps: list[str]
    phases: list[dict[str, Any]]
    interview_questions: list[dict[str, Any]]
    system_design_prompts: list[str]
    mode: str  # "groq-langgraph" or "demo-offline"
    storage_backend: str
