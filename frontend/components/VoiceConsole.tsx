"use client";

import { useVoiceSession } from "@/hooks/useVoiceSession";
import { Waveform } from "@/components/Waveform";

function MicrophoneIcon() {
  return (
    <svg aria-hidden="true" width="30" height="30" viewBox="0 0 24 24" fill="none">
      <rect x="9" y="3" width="6" height="12" rx="3" stroke="currentColor" strokeWidth="1.7" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3m-4 0h8" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}

export function VoiceConsole() {
  const { connection, mode, level, transcript, error, connect, disconnect } = useVoiceSession();
  const isConnected = connection === "connected";
  const isConnecting = connection === "connecting";

  return (
    <div className="page-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">v.</span>
          VoxFlow
        </div>
        <span className="topbar-note">A little more human, every time.</span>
      </header>

      <main className="main-grid">
        <section className="welcome" aria-labelledby="welcome-title">
          <p className="eyebrow">Here when you need us</p>
          <h1 id="welcome-title">Let&apos;s get things sorted.</h1>
          <p className="welcome-copy">
            Talk to us naturally. Ask a question, tell us what&apos;s going on, or just say hello.
          </p>
        </section>

        <section className="voice-card" aria-label="Voice support">
          <div className="connection-line" aria-live="polite">
            <span className={`status-dot ${isConnected ? "connected" : ""}`} />
            <span>
              {isConnecting ? "Connecting…" : isConnected ? "Listening" : connection === "error" ? "Connection issue" : "Ready when you are"}
            </span>
            {mode && <span className="mode-label">{mode} mode</span>}
          </div>

          <Waveform level={level} active={isConnected} />

          <button
            aria-label={isConnected ? "End voice session" : "Start voice session"}
            aria-pressed={isConnected}
            className={`mic-button ${isConnected ? "active" : ""}`}
            disabled={isConnecting}
            onClick={() => (isConnected ? void disconnect() : void connect())}
            type="button"
          >
            {isConnected ? <span aria-hidden="true" style={{ fontSize: 26 }}>■</span> : <MicrophoneIcon />}
          </button>
          <p className="voice-hint">
            {isConnected ? "Speak naturally — you can interrupt any time" : "Tap to start a voice conversation"}
          </p>

          {error && <p className="error-message" role="alert">{error}</p>}

          <div className="transcript" aria-live="polite" aria-label="Live transcript">
            <p className="transcript-label">Conversation</p>
            {transcript.length === 0 ? (
              <p className="transcript-empty">Your conversation will appear here.</p>
            ) : (
              transcript.slice(-4).map((turn) => (
                <p className="transcript-turn" key={turn.id}>
                  <strong>{turn.role === "user" ? "You" : "VoxFlow"}:</strong> {turn.text}
                </p>
              ))
            )}
          </div>
        </section>
      </main>

      <footer className="footer">
        <span className="footer-note">Session transcripts are saved when durable storage is configured.</span>
        <span className="footer-note">English · हिन्दी · Hinglish coming soon</span>
      </footer>
    </div>
  );
}
