# VoxFlow Phase 1 architecture

```mermaid
sequenceDiagram
    participant B as Browser / AudioWorklet
    participant F as FastAPI WebSocket
    participant G as Gemini Live API
    participant S as Supabase
    B->>F: start event
    F->>S: create voice session (when configured)
    F-->>B: connected status
    loop Microphone capture
        B->>F: 16 kHz little-endian PCM frames
        F->>G: realtime audio input
        G-->>F: 24 kHz PCM, transcription events
        F-->>B: audio frames, transcript/status events
    end
    B->>B: flush playback immediately on local speech onset
    B->>F: interrupt control event
    F->>S: persist completed transcript turns
    B->>F: stop event / disconnect
    F->>S: mark session ended
```

The `mock` backend uses the same WebSocket contract without Gemini. When Supabase credentials are absent in mock mode, sessions and transcript turns are held in memory and disappear when the backend stops.
