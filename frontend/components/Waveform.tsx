"use client";

type WaveformProps = {
  level: number;
  active: boolean;
};

export function Waveform({ level, active }: WaveformProps) {
  return (
    <div className="waveform" aria-label={active ? "Microphone audio level" : "Audio visualizer"}>
      {Array.from({ length:  thirtyTwo }, (_, index) => {
        const distance = Math.abs(index - 15.5) / 15.5;
        const variation = 0.35 + ((index * 17) % 11) / 20;
        const height = active ? 5 + level * variation * (1 - distance * 0.54) : 5 + variation * 9;
        return (
          <span
            className="wave-bar"
            key={index}
            style={{ height: `${height}px`, opacity: active ? 0.45 + level * 0.55 : 0.45 }}
          />
        );
      })}
    </div>
  );
}

const thirtyTwo = 32;
