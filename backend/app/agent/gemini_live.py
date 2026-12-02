import asyncio
import base64
import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import WebSocket
from google import genai
from google.genai import types

from app.config import Settings
from app.db.client import SessionStore

logger = logging.getLogger(__name__)

MAX_AUDIO_FRAME_BYTES = 64 * 1024
Sender = Callable[[bytes | dict[str, object]], Awaitable[None]]


def validate_pcm16_frame(data: bytes) -> None:
    if not data or len(data) % 2:
        raise ValueError("Audio frames must contain non-empty 16-bit PCM samples")
    if len(data) > MAX_AUDIO_FRAME_BYTES:
        raise ValueError("Audio frame exceeds the 64 KiB limit")


async def run_gemini_live(
    websocket: WebSocket,
    send: Sender,
    store: SessionStore,
    session_id: UUID,
    settings: Settings,
) -> None:
    client = genai.Client(api_key=settings.gemini_api_key)
    config = {
        "response_modalities": ["AUDIO"],
        "input_audio_transcription": {},
        "output_audio_transcription": {},
        "system_instruction": (
            "You are VoxFlow, a concise customer support voice assistant. "
            "Keep spoken replies short and natural. Do not claim facts you do not know."
        ),
    }

    try:
        async with client.aio.live.connect(
            model=settings.gemini_live_model,
            config=config,
        ) as session:
            await send({"type": "status", "status": "connected", "mode": "gemini"})

            async def receive_from_browser() -> None:
                while True:
                    message = await websocket.receive()
                    if message["type"] == "websocket.disconnect":
                        return
                    if message.get("bytes") is not None:
                        audio = message["bytes"]
                        validate_pcm16_frame(audio)
                        await session.send_realtime_input(
                            audio=types.Blob(data=audio, mime_type="audio/pcm;rate=16000")
                        )
                    elif message.get("text") is not None:
                        event = _parse_control_message(message["text"])
                        if event == "interrupt":
                            await send({"type": "interrupted"})
                        elif event == "stop":
                            return

            async def forward_to_browser() -> None:
                user_text: list[str] = []
                assistant_text: list[str] = []
                async for response in session.receive():
                    content = response.server_content
                    if content is None:
                        continue

                    if content.interrupted:
                        await send({"type": "interrupted"})

                    input_transcription = content.input_transcription
                    if input_transcription and input_transcription.text:
                        user_text.append(input_transcription.text)
                        await send(
                            {
                                "type": "transcript",
                                "role": "user",
                                "text": "".join(user_text),
                                "final": False,
                            }
                        )

                    output_transcription = content.output_transcription
                    if output_transcription and output_transcription.text:
                        assistant_text.append(output_transcription.text)
                        await send(
                            {
                                "type": "transcript",
                                "role": "assistant",
                                "text": "".join(assistant_text),
                                "final": False,
                            }
                        )

                    model_turn = content.model_turn
                    if model_turn:
                        for part in model_turn.parts:
                            if part.inline_data and part.inline_data.data:
                                audio_data = part.inline_data.data
                                if isinstance(audio_data, str):
                                    audio_data = base64.b64decode(audio_data)
                                await send(audio_data)

                    if content.turn_complete:
                        await _persist_and_publish_turn(
                            store, session_id, send, "user", user_text
                        )
                        await _persist_and_publish_turn(
                            store, session_id, send, "assistant", assistant_text
                        )
                        user_text.clear()
                        assistant_text.clear()

            browser_task = asyncio.create_task(receive_from_browser())
            model_task = asyncio.create_task(forward_to_browser())
            done, pending = await asyncio.wait(
                {browser_task, model_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                task.result()
    finally:
        client.close()


async def _persist_and_publish_turn(
    store: SessionStore,
    session_id: UUID,
    send: Sender,
    role: str,
    fragments: list[str],
) -> None:
    text = "".join(fragments).strip()
    if not text:
        return
    await store.append_turn(session_id, role, text)
    await send({"type": "transcript", "role": role, "text": text, "final": True})


def _parse_control_message(text: str) -> str:
    import json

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
