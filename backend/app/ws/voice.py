import json
import logging
from asyncio import Lock
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.agent.gemini_live import run_gemini_live, validate_pcm16_frame
from app.db.client import InMemorySessionStore, SessionStore

logger = logging.getLogger(__name__)
router = APIRouter()


class WebSocketSender:
    def __init__(self, websocket: WebSocket) -> None:
        self._websocket = websocket
        self._lock = Lock()

    async def __call__(self, message: bytes | dict[str, object]) -> None:
        async with self._lock:
            if isinstance(message, bytes):
                await self._websocket.send_bytes(message)
            else:
                await self._websocket.send_json(message)


@router.websocket("/ws/voice")
async def voice_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    sender = WebSocketSender(websocket)
    store: SessionStore = websocket.app.state.session_store
    session_id: UUID | None = None
    try:
        first_message = await websocket.receive_text()
        if _parse_start_message(first_message) is False:
            await websocket.close(code=1003, reason="Send a start event to begin a session")
            return

        settings = websocket.app.state.settings
        mode = settings.voice_mode
        session_id = await store.create_session(mode)
        if mode == "gemini":
            await sender(
                {
                    "type": "status",
                    "status": "connecting",
                    "mode": mode,
                    "session_id": str(session_id),
                }
            )
            await run_gemini_live(
                websocket,
                sender,
                store,
                session_id,
                settings,
            )
        else:
            await sender(
                {
                    "type": "status",
                    "status": "connected",
                    "mode": mode,
                    "session_id": str(session_id),
                }
            )
            await _run_mock_session(websocket, sender, store, session_id)
    except WebSocketDisconnect:
        logger.info("Voice WebSocket disconnected")
    except (ValueError, RuntimeError) as error:
        logger.warning("Voice session rejected", extra={"reason": str(error)})
        try:
            await sender({"type": "error", "message": str(error)})
            await websocket.close(code=1003, reason="Invalid voice session message")
        except RuntimeError:
            pass
    except Exception:
        logger.exception("Voice session failed")
        try:
            await sender({"type": "error", "message": "Voice session failed. Please reconnect."})
            await websocket.close(code=1011, reason="Voice session failed")
        except RuntimeError:
            pass
    finally:
        if session_id is not None:
            await store.finish_session(session_id)


async def _run_mock_session(
    websocket: WebSocket,
    send: WebSocketSender,
    store: SessionStore,
    session_id: UUID,
) -> None:
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return
        if message.get("bytes") is not None:
            validate_pcm16_frame(message["bytes"])
            continue
        if message.get("text") is None:
            continue

        event = _parse_control_message(message["text"])
        if event == "interrupt":
            await send({"type": "interrupted"})
        elif event == "activity_end":
            user_text = "Voice input received (mock mode)."
            assistant_text = "Thanks for trying VoxFlow. Your voice connection is working."
            await store.append_turn(session_id, "user", user_text)
            await send(
                {"type": "transcript", "role": "user", "text": user_text, "final": True}
            )
            await store.append_turn(session_id, "assistant", assistant_text)
            await send(
                {
                    "type": "transcript",
                    "role": "assistant",
                    "text": assistant_text,
                    "final": True,
                }
            )
        elif event == "stop":
            return


def _parse_start_message(text: str) -> bool:
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return False
    return isinstance(value, dict) and value.get("type") == "start"


def _parse_control_message(text: str) -> str:
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError("WebSocket control messages must be valid JSON") from error
    if not isinstance(value, dict) or value.get("type") not in {
        "interrupt",
        "activity_end",
        "stop",
    }:
        raise ValueError("Unsupported WebSocket control message")
    return value["type"]
