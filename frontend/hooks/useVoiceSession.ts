"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { PCMPlaybackQueue } from "@/lib/audio";

export type ConnectionState = "disconnected" | "connecting" | "connected" | "error";
export type TranscriptTurn = {
  id: string;
  role: "user" | "assistant";
  text: string;
};

const SOCKET_URL =
  process.env.NEXT_PUBLIC_VOXFLOW_WS_URL ?? "ws://localhost:8000/ws/voice";

export function useVoiceSession() {
  const [connection, setConnection] = useState<ConnectionState>("disconnected");
  const [mode, setMode] = useState<"mock" | "gemini" | null>(null);
  const [level, setLevel] = useState(0);
  const [transcript, setTranscript] = useState<TranscriptTurn[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const socketRef = useRef<WebSocket | null>(null);
  const captureContextRef = useRef<AudioContext | null>(null);
  const captureNodeRef = useRef<AudioWorkletNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const muteNodeRef = useRef<GainNode | null>(null);
  const playbackRef = useRef<PCMPlaybackQueue | null>(null);
  const connectionRef = useRef<ConnectionState>("disconnected");
  const modeRef = useRef<"mock" | "gemini" | null>(null);

  const setStatus = useCallback((value: ConnectionState) => {
    connectionRef.current = value;
    setConnection(value);
  }, []);

  const stopLocalAudio = useCallback(async () => {
    captureNodeRef.current?.disconnect();
    muteNodeRef.current?.disconnect();
    captureNodeRef.current = null;
    muteNodeRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (captureContextRef.current && captureContextRef.current.state !== "closed") {
      await captureContextRef.current.close();
    }
    captureContextRef.current = null;
    const playback = playbackRef.current;
    playbackRef.current = null;
    if (playback) {
      await playback.close();
    }
    window.speechSynthesis?.cancel();
    setLevel(0);
  }, []);

  const startCapture = useCallback(async (socket: WebSocket) => {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true
      }
    });
    const context = new AudioContext();
    await context.audioWorklet.addModule("/audio-worklets/pcm-capture.js");
    const source = context.createMediaStreamSource(stream);
    const captureNode = new AudioWorkletNode(context, "pcm-capture", {
      processorOptions: { targetSampleRate: 16_000 }
    });
    const muteNode = context.createGain();
    muteNode.gain.value = 0;
    captureNode.port.onmessage = (event: MessageEvent) => {
      const message = event.data as
        | { type: "pcm"; data: ArrayBuffer }
        | { type: "level"; value: number }
        | { type: "activity_start" | "activity_end" };
      if (message.type === "pcm" && socket.readyState === WebSocket.OPEN) {
        socket.send(message.data);
      } else if (message.type === "level") {
        setLevel(message.value);
      } else if (message.type === "activity_start") {
        playbackRef.current?.flush();
        window.speechSynthesis?.cancel();
        if (socket.readyState === WebSocket.OPEN) {
          socket.send(JSON.stringify({ type: "interrupt" }));
        }
      } else if (message.type === "activity_end" && socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "activity_end" }));
      }
    };
    source.connect(captureNode);
    captureNode.connect(muteNode);
    muteNode.connect(context.destination);
    await context.resume();
    streamRef.current = stream;
    captureContextRef.current = context;
    captureNodeRef.current = captureNode;
    muteNodeRef.current = muteNode;
  }, []);

  const connect = useCallback(async () => {
    if (connectionRef.current === "connecting" || connectionRef.current === "connected") {
      return;
    }
    setError(null);
    setTranscript([]);
    setDrafts({});
    setMode(null);
    modeRef.current = null;
    setStatus("connecting");

    const socket = new WebSocket(SOCKET_URL);
    socket.binaryType = "arraybuffer";
    socketRef.current = socket;
    socket.onmessage = (event: MessageEvent<ArrayBuffer | string>) => {
      if (event.data instanceof ArrayBuffer) {
        playbackRef.current?.enqueue(event.data);
        return;
      }
      try {
        const message = JSON.parse(event.data) as {
          type: string;
          status?: string;
          mode?: "mock" | "gemini";
          role?: "user" | "assistant";
          text?: string;
          final?: boolean;
          message?: string;
        };
        if (message.type === "status" && message.status === "connected") {
          modeRef.current = message.mode ?? null;
          setMode(message.mode ?? null);
          setStatus("connected");
        } else if (message.type === "interrupted") {
          playbackRef.current?.flush();
          window.speechSynthesis?.cancel();
        } else if (message.type === "transcript" && message.role && message.text) {
          if (message.final) {
            setTranscript((current) => [
              ...current,
              { id: `${Date.now()}-${current.length}`, role: message.role!, text: message.text! }
            ]);
            setDrafts((current) => {
              const next = { ...current };
              delete next[message.role!];
              return next;
            });
            if (message.role === "assistant" && modeRef.current === "mock" && "speechSynthesis" in window) {
              const utterance = new SpeechSynthesisUtterance(message.text);
              window.speechSynthesis.speak(utterance);
            }
          } else {
            setDrafts((current) => ({ ...current, [message.role!]: message.text! }));
          }
        } else if (message.type === "error") {
          setError(message.message ?? "The voice session encountered an error.");
          setStatus("error");
        }
      } catch {
        setError("Received an invalid response from the voice service.");
        setStatus("error");
      }
    };
    socket.onerror = () => {
      setError("Could not connect to VoxFlow. Check that the backend is running.");
      setStatus("error");
    };
    socket.onclose = () => {
      if (connectionRef.current !== "disconnected") {
        setStatus("disconnected");
        void stopLocalAudio();
      }
    };

    try {
      await new Promise<void>((resolve, reject) => {
        socket.addEventListener("open", () => resolve(), { once: true });
        socket.addEventListener(
          "error",
          () => reject(new Error("WebSocket connection failed")),
          { once: true }
        );
      });
      const playback = new PCMPlaybackQueue();
      playbackRef.current = playback;
      await playback.start();
      socket.send(JSON.stringify({ type: "start" }));
      await startCapture(socket);
    } catch (caught) {
      const message =
        caught instanceof Error ? caught.message : "Unable to start microphone capture.";
      setError(message);
      setStatus("error");
      socket.close();
      await stopLocalAudio();
    }
  }, [setStatus, startCapture, stopLocalAudio]);

  const disconnect = useCallback(async () => {
    setStatus("disconnected");
    const socket = socketRef.current;
    socketRef.current = null;
    if (socket && socket.readyState < WebSocket.CLOSING) {
      if (socket.readyState === WebSocket.OPEN) {
        socket.send(JSON.stringify({ type: "stop" }));
      }
      socket.close(1000, "Session ended by user");
    }
    await stopLocalAudio();
  }, [setStatus, stopLocalAudio]);

  useEffect(() => {
    return () => {
      socketRef.current?.close();
      void stopLocalAudio();
    };
  }, [stopLocalAudio]);

  const displayedTranscript = [
    ...transcript,
    ...(["user", "assistant"] as const)
      .filter((role) => drafts[role])
      .map((role) => ({ id: `draft-${role}`, role, text: drafts[role] }))
  ];

  return {
    connection,
    mode,
    level,
    transcript: displayedTranscript,
    error,
    connect,
    disconnect
  };
}
