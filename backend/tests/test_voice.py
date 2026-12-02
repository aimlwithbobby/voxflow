import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db.client import InMemorySessionStore
from app.main import create_app
from app.agent.gemini_live import validate_pcm16_frame


def test_mock_voice_session_records_turns_and_handles_interruptions() -> None:
    store = InMemorySessionStore()
    app = create_app(Settings(voice_mode="mock"), session_store=store)

    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok", "mode": "mock"}
        with client.websocket_connect("/ws/voice") as websocket:
            websocket.send_json({"type": "start"})
            connected = websocket.receive_json()
            assert connected["status"] == "connected"
            assert connected["mode"] == "mock"

            websocket.send_bytes(b"\x00\x00")
            websocket.send_json({"type": "interrupt"})
            assert websocket.receive_json() == {"type": "interrupted"}

            websocket.send_json({"type": "activity_end"})
            user_turn = websocket.receive_json()
            assistant_turn = websocket.receive_json()
            assert user_turn["role"] == "user"
            assert user_turn["final"] is True
            assert assistant_turn["role"] == "assistant"

    assert len(store.sessions) == 1
    assert "ended_at" in next(iter(store.sessions.values()))
    assert [turn["role"] for turn in store.transcript_turns] == ["user", "assistant"]


@pytest.mark.parametrize("frame", [b"", b"\x00"])
def test_pcm_frame_rejects_empty_or_incomplete_samples(frame: bytes) -> None:
    with pytest.raises(ValueError):
        validate_pcm16_frame(frame)


def test_pcm_frame_rejects_oversized_payload() -> None:
    with pytest.raises(ValueError):
        validate_pcm16_frame(b"\x00\x00" * 32_769)
