"""LangGraph + Groq AI workflow for role-based roadmaps and interview prep."""

import json
import re
from typing import Any, TypedDict

from app.config import settings
from app.models import RoadmapRequest, RoadmapResponse

try:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_groq import ChatGroq
    from langgraph.graph import END, StateGraph

    LANGGRAPH_AVAILABLE = True
except ImportError:  # pragma: no cover
    LANGGRAPH_AVAILABLE = False


class RoadmapGraphState(TypedDict):
    target_role: str
    experience_level: str
    current_skills: list[str]
    weekly_hours: int
    repo_context: str
    skill_gaps: list[str]
    summary: str
    phases: list[dict[str, Any]]
    interview_questions: list[dict[str, Any]]
    system_design_prompts: list[str]


ROLE_BLUEPRINTS: dict[str, dict[str, Any]] = {
    "backend": {
        "core_skills": ["Python/FastAPI", "PostgreSQL & Indexing", "Redis Caching", "REST & Auth (JWT/OAuth2)", "Docker & CI/CD"],
        "system_design": [
            "Design a rate-limited API Gateway handling 50k RPS with Redis sliding windows.",
            "Design an asynchronous job queue for repository indexing and LLM webhook retries.",
        ],
    },
    "ai": {
        "core_skills": ["LangChain & LangGraph", "RAG & Vector Databases", "Prompt & Eval Harnesses", "FastAPI Streaming", "LLM Cost/Latency Optimization"],
        "system_design": [
            "Design a multi-agent RAG architecture with hybrid dense+BM25 retrieval and citation verification.",
            "Design an LLM evaluation & guardrail gateway with fallback routing across providers.",
        ],
    },
    "fullstack": {
        "core_skills": ["React / TypeScript", "REST/GraphQL APIs", "State Management", "Database Modeling", "Cloud Deployment & Testing"],
        "system_design": [
            "Design a collaborative real-time workspace using WebSockets and optimistic UI updates.",
            "Design a multi-tenant SaaS dashboard with RBAC and edge caching.",
        ],
    },
}


def _extract_json_block(text: str) -> Any:
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    return json.loads(cleaned)


def _create_llm() -> Any:
    return ChatGroq(
        api_key=settings.groq_api_key,
        model=settings.groq_model,
        temperature=0.3,
    )


def _run_langgraph_workflow(req: RoadmapRequest) -> dict[str, Any]:
    """Execute a 3-node LangGraph workflow backed by Groq LLM."""
    llm = _create_llm()

    def analyze_profile_node(state: RoadmapGraphState) -> dict[str, Any]:
        prompt = (
            f"Target Role: {state['target_role']}\n"
            f"Experience Level: {state['experience_level']}\n"
            f"Current Skills: {', '.join(state['current_skills']) or 'None specified'}\n"
            f"Repo Context: {state['repo_context'] or 'None'}\n\n"
            "Return valid JSON only with keys: "
            '{"summary": "<2 sentence career assessment>", "skill_gaps": ["gap1", "gap2", "gap3", "gap4"]}'
        )
        res = llm.invoke(
            [
                SystemMessage(content="You are a principal engineering career mentor. Output strict JSON only."),
                HumanMessage(content=prompt),
            ]
        )
        parsed = _extract_json_block(str(res.content))
        return {
            "summary": parsed.get("summary", ""),
            "skill_gaps": parsed.get("skill_gaps", []),
        }

    def generate_roadmap_node(state: RoadmapGraphState) -> dict[str, Any]:
        prompt = (
            f"Build a 4-phase learning roadmap for {state['target_role']} ({state['experience_level']}), "
            f"at {state['weekly_hours']} hours/week, closing gaps: {', '.join(state['skill_gaps'])}.\n"
            "Return valid JSON array only of 4 objects with keys: "
            'phase, duration, focus, topics (list of 3 strings), milestone_project.'
        )
        res = llm.invoke(
            [
                SystemMessage(content="You are a technical curriculum architect. Output strict JSON array only."),
                HumanMessage(content=prompt),
            ]
        )
        phases = _extract_json_block(str(res.content))
        return {"phases": phases if isinstance(phases, list) else []}

    def generate_interview_node(state: RoadmapGraphState) -> dict[str, Any]:
        prompt = (
            f"Role: {state['target_role']} ({state['experience_level']}). "
            f"Repo context: {state['repo_context'] or 'General production systems'}.\n"
            "Return valid JSON object only with keys: "
            '"interview_questions" (list of 5 objects: {category, question, difficulty, key_points}), '
            '"system_design_prompts" (list of 2 strings).'
        )
        res = llm.invoke(
            [
                SystemMessage(content="You are a staff technical interviewer. Output strict JSON only."),
                HumanMessage(content=prompt),
            ]
        )
        parsed = _extract_json_block(str(res.content))
        return {
            "interview_questions": parsed.get("interview_questions", []),
            "system_design_prompts": parsed.get("system_design_prompts", []),
        }

    graph = StateGraph(RoadmapGraphState)
    graph.add_node("analyze_profile", analyze_profile_node)
    graph.add_node("generate_roadmap", generate_roadmap_node)
    graph.add_node("generate_interview", generate_interview_node)

    graph.set_entry_point("analyze_profile")
    graph.add_edge("analyze_profile", "generate_roadmap")
    graph.add_edge("generate_roadmap", "generate_interview")
    graph.add_edge("generate_interview", END)

    compiled = graph.compile()
    initial_state: RoadmapGraphState = {
        "target_role": req.target_role,
        "experience_level": req.experience_level,
        "current_skills": req.current_skills,
        "weekly_hours": req.weekly_hours,
        "repo_context": req.repo_context or "",
        "skill_gaps": [],
        "summary": "",
        "phases": [],
        "interview_questions": [],
        "system_design_prompts": [],
    }
    return compiled.invoke(initial_state)


def _build_offline_roadmap(req: RoadmapRequest) -> dict[str, Any]:
    """Deterministic fallback roadmap when GROQ_API_KEY is not configured."""
    role_lower = req.target_role.lower()
    if any(k in role_lower for k in ("ai", "ml", "llm", "gen")):
        blueprint = ROLE_BLUEPRINTS["ai"]
    elif any(k in role_lower for k in ("full", "front", "react")):
        blueprint = ROLE_BLUEPRINTS["fullstack"]
    else:
        blueprint = ROLE_BLUEPRINTS["backend"]

    existing = {s.lower() for s in req.current_skills}
    gaps = [s for s in blueprint["core_skills"] if s.lower() not in existing]
    if not gaps:
        gaps = ["Distributed Tracing & Observability", "Production Load Testing", "System Architecture Trade-offs"]

    weeks_per_phase = max(2, round(24 / max(req.weekly_hours, 4)))
    phases = [
        {
            "phase": "Phase 1: Core Foundations & Tooling",
            "duration": f"{weeks_per_phase} weeks",
            "focus": gaps[0],
            "topics": ["Architecture fundamentals", "Clean API contracts", "Automated unit & integration tests"],
            "milestone_project": f"Build a production-ready {req.target_role} starter service with CI checks.",
        },
        {
            "phase": "Phase 2: Data Modeling & Performance",
            "duration": f"{weeks_per_phase} weeks",
            "focus": gaps[1] if len(gaps) > 1 else "Query Optimization",
            "topics": ["Indexing & query plans", "Caching strategies", "Async task processing"],
            "milestone_project": "Benchmark p95 latency and optimize slow endpoints by >50%.",
        },
        {
            "phase": "Phase 3: AI & Service Orchestration",
            "duration": f"{weeks_per_phase} weeks",
            "focus": gaps[2] if len(gaps) > 2 else "Resilient Workflows",
            "topics": ["Stateful agent graphs", "Structured outputs & retries", "Rate limiting & security"],
            "milestone_project": f"Integrate observability and automated evals{f' on {req.repo_context}' if req.repo_context else ''}.",
        },
        {
            "phase": "Phase 4: System Design & Mock Interviews",
            "duration": "2 weeks",
            "focus": "Interview Readiness",
            "topics": ["Trade-off articulation", "Failure-mode walkthroughs", "Behavioral STAR stories"],
            "milestone_project": "Complete 4 timed system design + coding mock interviews.",
        },
    ]

    interview_questions = [
        {
            "category": "Architecture",
            "question": f"How would you scale a {req.target_role} service when traffic spikes 10x?",
            "difficulty": "Medium",
            "key_points": "Horizontal stateless scaling, connection pooling, caching, backpressure queues.",
        },
        {
            "category": "API & Reliability",
            "question": "How do you design idempotent endpoints and safe retry mechanisms for external LLM/API calls?",
            "difficulty": "Medium",
            "key_points": "Idempotency keys, exponential backoff with jitter, circuit breakers, timeouts.",
        },
        {
            "category": "Data & Storage",
            "question": "When would you choose MongoDB vs. a relational database, and how do you index queries?",
            "difficulty": "Easy-Medium",
            "key_points": "Access patterns, schema flexibility vs ACID joins, compound indexes, explain plans.",
        },
        {
            "category": "Codebase Deep-Dive",
            "question": (
                f"Walk through the API boundaries and potential bottlenecks in {req.repo_context}."
                if req.repo_context
                else "Walk through how you structure modular services and isolate business logic for testing."
            ),
            "difficulty": "Hard",
            "key_points": "Separation of concerns, dependency injection, error boundaries, testability.",
        },
    ]

    return {
        "summary": (
            f"Tailored {req.experience_level} roadmap for {req.target_role} ({req.weekly_hours} hrs/week). "
            "Configure GROQ_API_KEY in .env to switch from offline mode to live Groq + LangGraph generation."
        ),
        "skill_gaps": gaps,
        "phases": phases,
        "interview_questions": interview_questions,
        "system_design_prompts": blueprint["system_design"],
    }


def generate_career_roadmap(req: RoadmapRequest, storage_backend: str = "in-memory") -> RoadmapResponse:
    """Run the LangGraph + Groq workflow, or deterministic offline fallback if unconfigured."""
    if settings.has_groq_key and LANGGRAPH_AVAILABLE:
        result = _run_langgraph_workflow(req)
        mode = "groq-langgraph"
    elif req.use_demo_fallback:
        result = _build_offline_roadmap(req)
        mode = "demo-offline"
    else:
        raise RuntimeError("GROQ_API_KEY is not configured and demo fallback is disabled.")

    return RoadmapResponse(
        target_role=req.target_role,
        experience_level=req.experience_level,
        summary=result["summary"],
        skill_gaps=result["skill_gaps"],
        phases=result["phases"],
        interview_questions=result["interview_questions"],
        system_design_prompts=result["system_design_prompts"],
        mode=mode,
        storage_backend=storage_backend,
    )
