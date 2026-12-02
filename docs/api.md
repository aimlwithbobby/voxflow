# VoxFlow Phase 1 API

## Health

`GET /health` returns the configured service mode:

```json
{ "status": "ok", "mode": "mock" }
```

## Voice WebSocket

Connect to `/ws/voice`, then send the JSON start event:

```json
{ "type": "start" }
```

After the connection status event, send binary frames containing mono, signed 16-bit little-endian PCM at 16 kHz. Frames must be non-empty, even-sized, and no larger than 64 KiB.

Client control events:

| Event | Meaning |
| --- | --- |
| `{"type":"interrupt"}` | Local voice activity interrupted current playback. The browser has already flushed its playback queue; Gemini's input VAD handles the audio interruption. |
| `{"type":"activity_end"}` | Local speech detector saw the end of a phrase. In mock mode this produces a sample transcript/response; Gemini mode relies on server-side transcription and turn detection. |
| `{"type":"stop"}` | End the voice session. |

Server messages are JSON status/transcript/interruption/error events or binary mono PCM audio frames at 24 kHz. Transcript events use `role` (`user` or `assistant`), `text`, and `final`. In Gemini mode, transcript text is persisted when the model marks the turn complete. Session start/end and transcript records are written to Supabase when configured.

In mock mode without Supabase credentials, the same protocol runs with in-memory session storage; these records are intentionally non-durable.
