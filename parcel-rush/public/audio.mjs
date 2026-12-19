let audio, bus, ambience, nextNote = 0, note = 0, timer;
let mix = {};
const enabled = () => audio && audio.state === 'running' && !mix.muted;
function tone(freq, duration, volume, type = 'sine') {
  if (!enabled() || !volume) return;
  const osc = audio.createOscillator();
  const gain = audio.createGain();
  const now = audio.currentTime;
  osc.type = type;
  osc.frequency.value = freq;
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(Math.max(volume, 0.0001), now + 0.024);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
  osc.connect(gain).connect(bus);
  osc.start(now);
  osc.stop(now + duration);
}
export function updateAudio(settings, playing) {
  mix = settings || {};
  if (!audio) return;
  bus.gain.setTargetAtTime(mix.muted ? 0 : 0.7, audio.currentTime, 0.05);
  ambience.gain.setTargetAtTime(playing && !mix.muted ? 0.020 * (mix.ambient || 0) / 100 : 0, audio.currentTime, 0.15);
  if (playing && enabled() && mix.music > 0) {
    if (!timer) timer = setInterval(() => {
      if (!enabled() || audio.currentTime < nextNote) return;
      const phrase = [82.41, 110, 98, 82.41, 73.42, 98, 110, 65.41];
      tone(phrase[note++ % phrase.length], 0.73, 0.052 * (mix.music || 0) / 100, 'triangle');
      nextNote = audio.currentTime + 0.76;
    }, 180);
  } else {
    clearInterval(timer);
    timer = undefined;
  }
}
export async function unlockAudio() {
  const Audio = window.AudioContext || window.webkitAudioContext;
  if (!Audio) return;
  try {
    if (!audio) {
      audio = new Audio();
      bus = audio.createGain();
      bus.connect(audio.destination);
      const hum = audio.createOscillator();
      hum.type = 'triangle';
      hum.frequency.value = 52;
      ambience = audio.createGain();
      ambience.gain.value = 0;
      hum.connect(ambience).connect(bus);
      hum.start();
    }
    if (audio.state === 'suspended') await audio.resume();
  } catch { /* Audio is optional. */ }
}
export function signalAudio(signal) {
  const volume = (mix.sfx || 0) / 100;
  if (signal === 'good') tone(660, 0.24, 0.09 * volume, 'triangle');
  if (signal === 'bad') tone(118, 0.28, 0.10 * volume, 'triangle');
  if (signal === 'scan') tone(1024, 0.13, 0.05 * volume);
}