"""MongoDB persistence layer with automatic in-memory fallback."""

from datetime import datetime, timezone
from typing import Any

from app.config import settings

try:
    from motor.motor_asyncio import AsyncIOMotorClient
except ImportError:  # pragma: no cover
    AsyncIOMotorClient = None  # type: ignore[assignment]


class StorageRepository:
    """Stores repository analyses and generated roadmaps in MongoDB or memory."""

    def __init__(self) -> None:
        self._client = None
        self._db = None
        self._memory_analyses: list[dict[str, Any]] = []
        self._memory_roadmaps: list[dict[str, Any]] = []

        if settings.has_mongodb_uri and AsyncIOMotorClient is not None:
            self._client = AsyncIOMotorClient(
                settings.mongodb_uri,
                serverSelectionTimeoutMS=4000,
            )
            self._db = self._client[settings.mongodb_db]

    @property
    def backend_name(self) -> str:
        return "mongodb" if self._db is not None else "in-memory"

    async def save_repo_analysis(self, payload: dict[str, Any]) -> str:
        record = {
            **payload,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if self._db is not None:
            try:
                await self._db["repo_analyses"].insert_one(dict(record))
                return "mongodb"
            except Exception:
                pass
        self._memory_analyses.insert(0, record)
        self._memory_analyses = self._memory_analyses[:25]
        return "in-memory"

    async def save_roadmap(self, payload: dict[str, Any]) -> str:
        record = {
            **payload,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        if self._db is not None:
            try:
                await self._db["roadmaps"].insert_one(dict(record))
                return "mongodb"
            except Exception:
                pass
        self._memory_roadmaps.insert(0, record)
        self._memory_roadmaps = self._memory_roadmaps[:25]
        return "in-memory"

    async def get_history(self, limit: int = 10) -> dict[str, Any]:
        if self._db is not None:
            try:
                analyses = (
                    await self._db["repo_analyses"]
                    .find({}, {"_id": 0, "nodes": 0, "edges": 0})
                    .sort("created_at", -1)
                    .to_list(length=limit)
                )
                roadmaps = (
                    await self._db["roadmaps"]
                    .find({}, {"_id": 0})
                    .sort("created_at", -1)
                    .to_list(length=limit)
                )
                return {
                    "backend": "mongodb",
                    "analyses": analyses,
                    "roadmaps": roadmaps,
                }
            except Exception:
                pass

        return {
            "backend": "in-memory",
            "analyses": [
                {k: v for k, v in item.items() if k not in {"nodes", "edges"}}
                for item in self._memory_analyses[:limit]
            ],
            "roadmaps": self._memory_roadmaps[:limit],
        }


storage = StorageRepository()
