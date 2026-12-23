"""GitHub repository visualization and multi-framework API endpoint detection."""

import ast
import base64
import re
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.models import DetectedEndpoint, RepoAnalyzeResponse, RepoNode

EXTENSION_LANGUAGES: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".go": "Go",
    ".rs": "Rust",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
    ".md": "Markdown",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".json": "JSON",
}

SCAN_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".java"}
SKIP_DIR_PARTS = {"node_modules", ".git", "dist", "build", ".venv", "__pycache__", "target"}

EXPRESS_PATTERN = re.compile(
    r"\b(?:app|router)\.(get|post|put|delete|patch)\s*\(\s*['\"`]([^'\"`]+)['\"`]",
    re.IGNORECASE,
)
SPRING_MAPPING_PATTERN = re.compile(
    r"@(Get|Post|Put|Delete|Patch|Request)Mapping\s*\((?:[^)]*?(?:value|path)\s*=\s*)?['\"]([^'\"]+)['\"]",
)


def parse_repo_slug(repo_input: str) -> tuple[str, str]:
    """Extract (owner, repo) from a GitHub URL or 'owner/repo' string."""
    cleaned = repo_input.strip().rstrip("/")
    if cleaned.endswith(".git"):
        cleaned = cleaned[:-4]

    if cleaned.startswith(("http://", "https://")):
        parsed = urlparse(cleaned)
        parts = [p for p in parsed.path.split("/") if p]
    else:
        parts = [p for p in cleaned.split("/") if p]

    if len(parts) < 2:
        raise ValueError("Provide a valid GitHub repository URL or 'owner/repo' slug.")
    return parts[0], parts[1]


def detect_python_endpoints(source: str, file_path: str) -> list[DetectedEndpoint]:
    """Use Python AST to extract FastAPI / Flask route decorators and handlers."""
    endpoints: list[DetectedEndpoint] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return endpoints

    http_methods = {"get", "post", "put", "delete", "patch", "options", "head"}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                continue
            attr = dec.func.attr.lower()
            route_path = _extract_first_str_arg(dec)
            if not route_path:
                continue

            if attr in http_methods:
                endpoints.append(
                    DetectedEndpoint(
                        method=attr.upper(),
                        path=route_path,
                        framework="FastAPI/Starlette",
                        handler=node.name,
                        file_path=file_path,
                        line=node.lineno,
                    )
                )
            elif attr == "route":
                methods = _extract_methods_kwarg(dec) or ["GET"]
                for method in methods:
                    endpoints.append(
                        DetectedEndpoint(
                            method=method.upper(),
                            path=route_path,
                            framework="Flask",
                            handler=node.name,
                            file_path=file_path,
                            line=node.lineno,
                        )
                    )
    return endpoints


def _extract_first_str_arg(call: ast.Call) -> str | None:
    if call.args and isinstance(call.args[0], ast.Constant) and isinstance(call.args[0].value, str):
        return call.args[0].value
    for kw in call.keywords:
        if kw.arg == "path" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
            return kw.value.value
    return None


def _extract_methods_kwarg(call: ast.Call) -> list[str]:
    for kw in call.keywords:
        if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
            return [
                elt.value
                for elt in kw.value.elts
                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
            ]
    return []


def detect_endpoints_in_source(source: str, file_path: str) -> list[DetectedEndpoint]:
    """Detect API endpoints in Python, JS/TS (Express), and Java (Spring Boot) code."""
    suffix = Path(file_path).suffix.lower()
    if suffix == ".py":
        return detect_python_endpoints(source, file_path)

    endpoints: list[DetectedEndpoint] = []
    lines = source.splitlines()

    if suffix in {".js", ".jsx", ".ts", ".tsx"}:
        for idx, line in enumerate(lines, start=1):
            for match in EXPRESS_PATTERN.finditer(line):
                endpoints.append(
                    DetectedEndpoint(
                        method=match.group(1).upper(),
                        path=match.group(2),
                        framework="Express.js",
                        handler=f"route_line_{idx}",
                        file_path=file_path,
                        line=idx,
                    )
                )
    elif suffix == ".java":
        for idx, line in enumerate(lines, start=1):
            for match in SPRING_MAPPING_PATTERN.finditer(line):
                raw_method = match.group(1).upper()
                method = "ANY" if raw_method == "REQUEST" else raw_method
                handler_name = _find_next_java_method(lines, idx)
                endpoints.append(
                    DetectedEndpoint(
                        method=method,
                        path=match.group(2),
                        framework="Spring Boot",
                        handler=handler_name,
                        file_path=file_path,
                        line=idx,
                    )
                )

    return endpoints


def _find_next_java_method(lines: list[str], start_line_1based: int) -> str:
    method_re = re.compile(r"\b(?:public|private|protected)\s+[\w<>?,\s]+\s+(\w+)\s*\(")
    for line in lines[start_line_1based : start_line_1based + 5]:
        match = method_re.search(line)
        if match:
            return match.group(1)
    return f"handler_line_{start_line_1based}"


def build_tree_graph(repo_slug: str, tree_items: list[dict[str, Any]], max_nodes: int = 80) -> tuple[
    list[RepoNode], list[dict[str, str]], dict[str, int], str, int, int
]:
    """Convert flat GitHub tree entries into graph nodes, edges, language counts, and Mermaid."""
    nodes: list[RepoNode] = [
        RepoNode(id="root", label=repo_slug, node_type="repo", parent=None)
    ]
    edges: list[dict[str, str]] = []
    seen_ids = {"root"}
    languages: Counter[str] = Counter()
    total_files = 0
    total_dirs = 0

    for item in tree_items:
        path = item.get("path", "")
        item_type = item.get("type", "")
        parts = path.split("/")
        if any(part in SKIP_DIR_PARTS for part in parts):
            continue

        if item_type == "tree":
            total_dirs += 1
        elif item_type == "blob":
            total_files += 1
            lang = EXTENSION_LANGUAGES.get(Path(path).suffix.lower())
            if lang:
                languages[lang] += 1

        if len(nodes) >= max_nodes or len(parts) > 3:
            continue

        parent_id = "root" if len(parts) == 1 else f"dir:{'/'.join(parts[:-1])}"
        node_id = f"{'dir' if item_type == 'tree' else 'file'}:{path}"
        if parent_id not in seen_ids:
            parent_id = "root"
        if node_id not in seen_ids:
            seen_ids.add(node_id)
            nodes.append(
                RepoNode(
                    id=node_id,
                    label=parts[-1],
                    node_type="directory" if item_type == "tree" else "file",
                    parent=parent_id,
                    language=EXTENSION_LANGUAGES.get(Path(path).suffix.lower()),
                    size=int(item.get("size") or 0),
                )
            )
            edges.append({"source": parent_id, "target": node_id})

    mermaid_lines = ["flowchart TD", f'  root["{repo_slug}"]']
    for idx, node in enumerate(nodes[1:30], start=1):
        safe_id = f"n{idx}"
        parent_safe = "root"
        for p_idx, candidate in enumerate(nodes[1:30], start=1):
            if candidate.id == node.parent:
                parent_safe = f"n{p_idx}"
                break
        icon = "/" if node.node_type == "directory" else ""
        label = node.label.replace('"', "'") + icon
        mermaid_lines.append(f'  {parent_safe} --> {safe_id}["{label}"]')

    return nodes, edges, dict(languages.most_common(10)), "\n".join(mermaid_lines), total_files, total_dirs


def _github_headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "CodeAtlas-Analyzer"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


def _prioritize_endpoint_files(tree_items: list[dict[str, Any]], limit: int) -> list[str]:
    candidates: list[tuple[int, str]] = []
    keywords = ("route", "router", "api", "controller", "main", "app", "server", "endpoint", "views")
    for item in tree_items:
        if item.get("type") != "blob":
            continue
        path = item.get("path", "")
        if any(part in SKIP_DIR_PARTS for part in path.split("/")):
            continue
        if Path(path).suffix.lower() not in SCAN_EXTENSIONS:
            continue
        if int(item.get("size") or 0) > 120_000:
            continue
        score = 0 if any(k in path.lower() for k in keywords) else 1
        candidates.append((score, path))

    candidates.sort(key=lambda pair: (pair[0], len(pair[1])))
    return [path for _, path in candidates[:limit]]


async def analyze_github_repository(
    repo_input: str,
    max_files_to_scan: int = 35,
    storage_backend: str = "in-memory",
) -> RepoAnalyzeResponse:
    """Fetch repository metadata/tree from GitHub and detect API endpoints."""
    owner, repo = parse_repo_slug(repo_input)
    repo_slug = f"{owner}/{repo}"
    headers = _github_headers()

    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        repo_res = await client.get(f"https://api.github.com/repos/{owner}/{repo}")
        if repo_res.status_code == 404:
            raise ValueError(f"Repository '{repo_slug}' was not found or is private.")
        if repo_res.status_code == 403:
            raise ValueError("GitHub API rate limit exceeded. Configure GITHUB_TOKEN in .env.")
        repo_res.raise_for_status()
        repo_meta = repo_res.json()
        default_branch = repo_meta.get("default_branch", "main")

        tree_res = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/git/trees/{default_branch}?recursive=1"
        )
        tree_res.raise_for_status()
        tree_items = tree_res.json().get("tree", [])

        nodes, edges, languages, mermaid_diagram, total_files, total_dirs = build_tree_graph(
            repo_slug, tree_items
        )

        endpoints: list[DetectedEndpoint] = []
        for file_path in _prioritize_endpoint_files(tree_items, max_files_to_scan):
            content_res = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/contents/{file_path}?ref={default_branch}"
            )
            if content_res.status_code != 200:
                continue
            payload = content_res.json()
            encoded = payload.get("content", "")
            if not encoded:
                continue
            decoded = base64.b64decode(encoded).decode("utf-8", errors="ignore")
            endpoints.extend(detect_endpoints_in_source(decoded, file_path))

    return RepoAnalyzeResponse(
        repo=repo_slug,
        default_branch=default_branch,
        total_files=total_files,
        total_directories=total_dirs,
        languages=languages,
        nodes=nodes,
        edges=edges,
        endpoints=endpoints,
        mermaid_diagram=mermaid_diagram,
        storage_backend=storage_backend,
    )


def get_sample_repo_analysis(storage_backend: str = "in-memory") -> RepoAnalyzeResponse:
    """Return a rich offline sample analysis for instant UI preview."""
    sample_tree = [
        {"path": "app", "type": "tree"},
        {"path": "app/main.py", "type": "blob", "size": 2400},
        {"path": "app/routers", "type": "tree"},
        {"path": "app/routers/auth.py", "type": "blob", "size": 1900},
        {"path": "app/routers/roadmap.py", "type": "blob", "size": 3100},
        {"path": "frontend", "type": "tree"},
        {"path": "frontend/src", "type": "tree"},
        {"path": "frontend/src/App.tsx", "type": "blob", "size": 4200},
        {"path": "tests", "type": "tree"},
        {"path": "tests/test_api.py", "type": "blob", "size": 1500},
        {"path": "Dockerfile", "type": "blob", "size": 450},
    ]
    sample_py = '''
from fastapi import APIRouter
router = APIRouter()

@router.get("/api/v1/health")
async def health_check():
    return {"status": "ok"}

@router.post("/api/v1/roadmaps/generate")
async def generate_roadmap():
    return {}

@router.get("/api/v1/repos/endpoints")
async def list_endpoints():
    return []
'''
    nodes, edges, languages, mermaid_diagram, total_files, total_dirs = build_tree_graph(
        "yuvaraju/codeatlas-demo", sample_tree
    )
    endpoints = detect_endpoints_in_source(sample_py, "app/routers/roadmap.py")
    return RepoAnalyzeResponse(
        repo="yuvaraju/codeatlas-demo",
        default_branch="main",
        total_files=total_files,
        total_directories=total_dirs,
        languages=languages,
        nodes=nodes,
        edges=edges,
        endpoints=endpoints,
        mermaid_diagram=mermaid_diagram,
        storage_backend=storage_backend,
    )
