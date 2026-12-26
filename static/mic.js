// Microphone sound to 16 kHz, 16 bit, in pieces of 100 ms. Averages the samples in between, so speech stays clean.
class Mic extends AudioWorkletProcessor {
  constructor() { super(); this.step = sampleRate / 16000; this.sum = 0; this.n = 0; this.pos = 0; this.out = new Int16Array(1600); this.fill = 0 }
  process([input]) {
    const ch = input[0]
    if (!ch) return true
    for (const x of ch) {
      this.sum += x; this.n++; this.pos++
      if (this.pos >= this.step) {
        this.pos -= this.step
        this.out[this.fill++] = Math.max(-1, Math.min(1, this.sum / this.n)) * 32767
        this.sum = this.n = 0
        if (this.fill === 1600) { this.port.postMessage(this.out.slice().buffer); this.fill = 0 }
      }
    }
    return true
  }
}
registerProcessor('mic', Mic)
