const OUTPUT_SAMPLE_RATE = 24_000;

export class PCMPlaybackQueue {
  private readonly context: AudioContext;
  private readonly sources = new Set<AudioBufferSourceNode>();
  private nextStartTime = 0;

  constructor() {
    this.context = new AudioContext({ sampleRate: OUTPUT_SAMPLE_RATE });
  }

  async start(): Promise<void> {
    if (this.context.state === "suspended") {
      await this.context.resume();
    }
  }

  enqueue(data: ArrayBuffer): void {
    if (data.byteLength < 2 || data.byteLength % 2 !== 0) {
      return;
    }
    const sampleCount = data.byteLength / 2;
    const samples = new DataView(data);
    const audioBuffer = this.context.createBuffer(1, sampleCount, OUTPUT_SAMPLE_RATE);
    const channel = audioBuffer.getChannelData(0);
    for (let index = 0; index < sampleCount; index += 1) {
      channel[index] = samples.getInt16(index * 2, true) / 32_768;
    }

    const source = this.context.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(this.context.destination);
    source.onended = () => this.sources.delete(source);
    const startAt = Math.max(this.context.currentTime, this.nextStartTime);
    source.start(startAt);
    this.nextStartTime = startAt + audioBuffer.duration;
    this.sources.add(source);
  }

  flush(): void {
    for (const source of this.sources) {
      source.onended = null;
      source.stop();
    }
    this.sources.clear();
    this.nextStartTime = this.context.currentTime;
  }

  async close(): Promise<void> {
    this.flush();
    if (this.context.state !== "closed") {
      await this.context.close();
    }
  }
}
