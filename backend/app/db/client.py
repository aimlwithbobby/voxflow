import logging
from datetime import datetime, timezone
from typing import Protocol
from uuid import UUID, uuid4

import httpx

logger = logging.getLogger(__name__)


class SessionStore(Protocol):
    async def create_session(self, mode: str) -> UUID: ...

    async def append_turn(self, session_id: UUID, role: str, content: str) -> None: ...

    async def finish_session(self, session_id: UUID) -> None: ...

    async def close(self) -> None: ...


class InMemorySessionStore:
    """Non-durable store for local mock mode only."""

    def __init__(self) -> None:
        self.sessions: dict[UUID, dict[str, str]] = {}
        self.transcript_turns: list[dict[str, str]] = []

    async def create_session(self, mode: str) -> UUID:
        session_id = uuid4()
        self.sessions[session_id] = {
            "mode": mode,
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        return session_id

    async def append_turn(self, session_id: UUID, role: str, content: str) -> None:
        if session_id not in self.sessions:
            raise ValueError("Cannot append a transcript turn to an unknown session")
        self.transcript_turns.append(
            {
                "session_id": str(session_id),
                "role": role,
                "content": content,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    async def finish_session(self, session_id: UUID) -> None:
        if session_id in self.sessions:
            self.sessions[session_id]["ended_at"] = datetime.now(timezone.utc).isoformat()

    async def close(self) -> None:
        return None


class SupabaseSessionStore:
    def __init__(self, url: str, key: str) -> None:
        self._base_url = f"{url.rstrip('/')}/rest/v1"
        self._client = httpx.AsyncClient(
            headers={
                "apikey": key,
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "Prefer": "return=minimal",
            },
            timeout=httpx.Timeout(10.0, connect=5.0),
        )

    async def create_session(self, mode: str) -> UUID:
        session_id = uuid4()
        await self._request(
            "POST",
            "/sessions",
            json={
                "id": str(session_id),
                "mode": mode,
                "started_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        return session_id

    async def append_turn(self, session_id: UUID, role: str, content: str) -> None:
        await self._request(
            "POST",
            "/transcript_turns",
            json={
                "session_id": str(session_id),
                "role": role,
                "content": content,
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )

    async def finish_session(self, session_id: UUID) -> None:
        await self._request(
            "PATCH",
            f"/sessions?id=eq.{session_id}",
            json={"ended_at": datetime.now(timezone.utc).isoformat()},
        )

    async def _request(self, method: str, path: str, **kwargs: object) -> None:
        response = await self._client.request(method, f"{self._base_url}{path}", **kwargs)
        if response.is_error:
            logger.error(
                "Supabase request failed",
                extra={"status_code": response.status_code, "resource": path.split("?")[0]},
            )
            response.raise_for_status()

    async def close(self) -> None:
        await self._client.aclose()
