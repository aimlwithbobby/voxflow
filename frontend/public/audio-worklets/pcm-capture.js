class PCMCaptureProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    this.targetSampleRate = options.processorOptions.targetSampleRate || 16000;
    this.sampleBuffer = [];
    this.samplePhase = 0;
    this.speechActive = false;
    this.silenceSamples = 0;
    this.levelFrames = 0;
  }

  process(inputs) {
    const input = inputs[0] && inputs[0][0];
    if (!input || input.length === 0) return true;

    let squared = 0;
    for (let index = 0; index < input.length; index += 1) {
      const sample = input[index];
      squared += sample * sample;
      this.samplePhase += this.targetSampleRate;
      if (this.samplePhase >= sampleRate) {
        this.samplePhase -= sampleRate;
        const clamped = Math.max(-1, Math.min(1, sample));
        this.sampleBuffer.push(Math.round(clamped * (clamped < 0 ? 32768 : 32767)));
      }
    }
    const rms = Math.sqrt(squared / input.length);
    if (this.sampleBuffer.length >= 1024) {
      const chunk = new ArrayBuffer(2048);
      const view = new DataView(chunk);
      const samples = this.sampleBuffer.splice(0, 1024);
      for (let index = 0; index < samples.length; index += 1) {
        view.setInt16(index * 2, samples[index], true);
      }
      this.port.postMessage({ type: "pcm", data: chunk }, [chunk]);
    }

    if (rms > 0.022) {
      this.silenceSamples = 0;
      if (!this.speechActive) {
        this.speechActive = true;
        this.port.postMessage({ type: "activity_start" });
      }
    } else if (this.speechActive) {
      this.silenceSamples += input.length;
      if (this.silenceSamples > sampleRate * 0.55) {
        this.speechActive = false;
        this.silenceSamples = 0;
        this.port.postMessage({ type: "activity_end" });
      }
    }

    this.levelFrames += 1;
    if (this.levelFrames >= 6) {
      this.levelFrames = 0;
      this.port.postMessage({ type: "level", value: Math.min(1, rms * 14) });
    }
    return true;
  }
}

registerProcessor("pcm-capture", PCMCaptureProcessor);
