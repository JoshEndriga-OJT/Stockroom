import { coachStep, keyAction, parcelRoute } from './controls.mjs';
import { signalAudio, unlockAudio, updateAudio } from './audio.mjs';
import { makePanels } from './panels.mjs';

export const $ = id => document.getElementById(id);
const names = { career: 'Career', tutorial: 'Tutorial', endless: 'Endless', time: 'Time Attack', challenge: 'Challenge', relaxed: 'Relaxed' };
let state, selected = null, selectionShift, busy = false, queue = Promise.resolve(), lastFeedback, failures = 0, switchShift = false;
let coachNotice, nextDelivery, shownWin;
const cards = new Map();
const size = { Small: [55, 38], Medium: [65, 45], Large: [76, 51], Oversized: [90, 57] };
const number = value => value == null ? '—' : new Intl.NumberFormat('en-PH', { maximumFractionDigits: 1 }).format(value);
const money = value => `₱${number(value)}`;
const put = (id, value) => { const node = $(id); if (node.textContent !== String(value)) node.textContent = value; };
function element(tag, text, className) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (className) el.className = className;
  return el;
}
function definition(target, list) {
  target.replaceChildren();
  for (const [key, val] of list) target.append(element('dt', key), element('dd', val));
}
function showError(message) {
  $('error').hidden = !message;
  put('error', message || '');
}
function connected(value) {
  $('connection').dataset.state = value ? 'online' : 'offline';
  $('connection').lastElementChild.textContent = value ? 'System online' : 'Reconnecting';
}
async function api(path, data) {
  const options = { credentials: 'same-origin', signal: AbortSignal.timeout(8000) };
  if (data !== undefined) Object.assign(options, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
  try {
    const response = await fetch(`/api/${path}`, options);
    const payload = await response.json();
    if (payload.profile) {
      const { recoveryCode, error, ...snapshot } = payload;
      state = snapshot;
      render();
    }
    connected(true);
    if (!response.ok || payload.error) throw Object.assign(new Error(payload.error || `Request failed (${response.status}).`), { fromServer: true });
    return payload;
  } catch (error) {
    if (error.fromServer) throw error;
    connected(false);
    throw new Error('Connection interrupted. Try again once the system reconnects.');
  }
}
function serial(path, data) {
  const pending = queue.then(() => api(path, data));
  queue = pending.catch(() => {});
  return pending;
}
const shift = () => state?.shift;
const active = () => shift()?.state === 'playing';
const currentParcel = () => shift()?.packages.find(p => p.id === selected);
const panels = makePanels({ getState: () => state, request: serial, element, money, number, names });
let lastStartOptions;
function renderStart() {
  if (state) {
    const { profile, catalog } = state;
    const signature = JSON.stringify([profile.level, profile.progress, catalog.levels, catalog.challenges]);
    if (signature !== lastStartOptions) {
      lastStartOptions = signature;
      const prior = $('level').value;
      const oldLevel = $('level').dataset.max;
      const levels = catalog.levels.map(l => {
        const saved = profile.progress?.find(row => row.level === l.level);
        const text = `${String(l.level).padStart(2, '0')} · ${l.objective}${saved ? ` · ${saved.stars}★` : ''}${l.level > profile.level ? ' (locked)' : ''}`;
        const option = new Option(text, l.level);
        option.disabled = l.level > profile.level;
        return option;
      });
      $('level').replaceChildren(...levels);
      $('level').value = oldLevel === String(profile.level) && prior ? prior : String(profile.level);
      $('level').dataset.max = profile.level;
      const challenge = $('challenge').value;
      $('challenge').replaceChildren(...Object.entries(catalog.challenges).map(([id, label]) => new Option(label, id)));
      if (challenge && Object.hasOwn(catalog.challenges, challenge)) $('challenge').value = challenge;
    }
  }
  const mode = $('mode').value;
  $('level-field').hidden = mode !== 'career';
  $('duration-field').hidden = mode !== 'time';
  $('challenge-field').hidden = mode !== 'challenge';
  $('start-shift').disabled = !state || busy;
  $('start-shift').firstChild.nodeValue = mode === 'tutorial' ? 'Start training ' : 'Start shift ';
}
function renderLaunch(s, playing) {
  const paused = s?.state === 'paused';
  const result = s?.report;
  $('launch').hidden = playing;
  $('launch').classList.toggle('results', Boolean(result));
  $('resume').hidden = !paused;
  $('resume').disabled = busy;
  $('switch-shift').hidden = !paused;
  $('switch-shift').disabled = busy;
  put('switch-shift', switchShift ? 'Keep this shift' : 'Choose another shift');
  $('start-form').hidden = paused && !switchShift;
  const trained = result && s.mode === 'tutorial' && s.state === 'completed';
  put('launch-title', paused ? 'Shift paused' : trained ? 'Training complete!' : result ? (s.state === 'completed' ? 'Shift complete' : 'Shift ended') : 'Clock in. Sort fast.');
  put('launch-info', paused ? (switchShift ? 'Starting another shift abandons this one.' : 'The belt is stopped. Resume when you’re ready.') : trained ? 'Three parcels delivered. You’re ready for your first career shift.' : result ? `${s.objective} · ${result.stars} / 3 stars${result.unlock ? ` · Unlocked: ${result.unlock}` : ''}` : 'New here? Train first with Coach Ria. Three practice parcels, no timer.');
  $('shift-report').hidden = !result;
  const reportKey = result ? s.id : '';
  if ($('shift-report').dataset.shift !== reportKey) {
    $('shift-report').dataset.shift = reportKey;
    if (trained) $('mode').value = 'career';
    definition($('shift-report'), result ? [
      ['Score / accuracy', `${number(s.score)} / ${number(result.accuracy)}%`], ['Processed', `${number(result.processed)} / ${number(result.received)} received`],
      ['Average time', `${number(result.average)} s`], ['Wrong / missed', `${s.wrong} / ${s.missed}`], ['Best combo', `×${s.best}`],
      ['Gross / net', `${money(result.gross)} / ${money(result.profit)}`], ['Operating costs', `${money(result.salaries + result.maintenance + result.penalties)}`],
      ['XP / perfect bonus', `${number(result.xp)} XP / ${number(result.bonus)} pts`], ...(result.newGoals?.length ? [['Rewards ready', result.newGoals.join(', ')]] : []),
    ] : []);
  }
  renderStart();
}
function renderLanes(s, route, lesson) {
  const list = state?.catalog.lanes || [];
  const root = $('lanes');
  if (root.dataset.names !== JSON.stringify(list)) {
    root.dataset.names = JSON.stringify(list);
    root.replaceChildren(...list.map((name, i) => {
      const lane = element('button', null, 'lane');
      lane.type = 'button';
      lane.dataset.lane = i + 1;
      lane.append(element('kbd', i + 1), element('span', ['MM', 'LZ', 'VS', 'MD', 'EX', 'RT', 'DM', 'IN'][i], 'lane-code'), element('span', name));
      return lane;
    }));
  }
  for (const button of root.children) {
    const open = s?.lanes.includes(Number(button.dataset.lane));
    button.disabled = !active() || !open;
    button.title = open ? button.lastChild.textContent : `${button.lastChild.textContent} — closed this shift`;
    button.classList.toggle('routable', Boolean(route && !route.handling));
    button.classList.toggle('coach-target', lesson?.action === 'sort' && lesson.lane === Number(button.dataset.lane));
    button.classList.toggle('coach-other', Boolean(lesson && lesson.lane !== Number(button.dataset.lane)));
  }
}
function setSelection(id) {
  if (!active() || !shift().packages.some(p => p.id === id)) return;
  selected = id;
  render();
}
function drawParcels(s) {
  const tracks = $('tracks');
  if (selectionShift !== s?.id) {
    selectionShift = s?.id;
    selected = null;
    coachNotice = null;
    switchShift = false;
    tracks.replaceChildren();
    $('game-effects').replaceChildren();
    cards.clear();
  }
  const num = s?.belts || 1;
  while (tracks.children.length < num) {
    const track = element('div', null, 'track');
    track.append(element('span', `CV-0${tracks.children.length + 1}`, 'track-id'));
    tracks.append(track);
  }
  const parcels = s?.packages || [];
  if (!parcels.some(p => p.id === selected)) selected = parcels[0]?.id ?? null;
  const remaining = new Set(parcels.map(p => p.id));
  for (const [id, node] of cards) if (!remaining.has(id)) {
    if (drag?.id === id) endDrag();
    cards.delete(id);
    node.remove();
  }
  while (tracks.children.length > num) tracks.lastChild.remove();
  tracks.dataset.count = num;
  let queued = {};
  for (const p of parcels) {
    let node = cards.get(p.id);
    if (!node) {
      node = element('button', null, 'parcel');
      node.type = 'button';
      node.dataset.parcelId = p.id;
      node.setAttribute('aria-label', `Parcel ${p.tracking}`);
      node.append(element('span', p.tracking.split('-').at(-1), 'label'), element('span', '', 'flag'));
      const [w, h] = size[p.size] || size.Medium;
      node.style.setProperty('--box-w', `${w}px`);
      node.style.setProperty('--box-h', `${h}px`);
      tracks.children[p.belt].append(node);
      cards.set(p.id, node);
      if (active() && !motionReduced()) node.animate([{ opacity: 0, transform: 'translate(-65%, -130%) scale(.8)' }, { opacity: 1, transform: 'translate(-50%, -47%) scale(1.06)', offset: .72 }, { transform: 'translate(-50%, -53%)' }], { duration: 320, easing: 'ease-out' });
    }
    const age = Math.max(0, s.elapsed - p.spawned);
    const beltIndex = queued[p.belt] = (queued[p.belt] || 0) + 1;
    const fraction = p.ttl ? age / p.ttl : null;
    const x = fraction == null ? s.mode === 'tutorial' ? 48 : Math.max(13, 87 - (beltIndex - 1) * 17) : 11 + Math.min(1, fraction) * 77;
    node.style.setProperty('--x', `${x}%`);
    node.classList.toggle('near-end', fraction > .75);
    node.classList.toggle('reading', Boolean(p.scanning));
    node.setAttribute('aria-pressed', String(selected === p.id));
    const flag = p.scanning ? '…' : p.damaged ? 'DMG' : p.fragile ? 'CARE' : p.express ? 'EXP' : p.scanned ? 'OK' : '';
    node.lastChild.hidden = !flag;
    node.lastChild.textContent = flag;
  }
}
let stationKey;
function renderStation(p, route) {
  const key = [shift()?.id, p?.id, p?.scanning, p?.scanned, p?.handled, active(), busy].join(':');
  if (key === stationKey) return;
  stationKey = key;
  $('station').dataset.state = !p ? 'idle' : p.scanning ? 'reading' : route ? 'scanned' : 'waiting';
  put('tracking', p?.tracking || 'NO PARCEL SELECTED');
  put('route', route?.name || (p?.scanning ? 'Reading label…' : p ? 'Unscanned parcel' : 'Awaiting parcel'));
  put('label-help', route?.handling ? (p.fragile && !p.damaged && !p.unreadable ? 'Secure this fragile parcel. Routing it unsecured incurs a penalty.' : 'Complete special handling before routing.') : route ? 'Tap a bin, press its number, or drag the parcel there.' : p ? (p.scanning ? 'Waiting for scan results.' : 'Scan to reveal the destination and handling instructions.') : active() ? 'The next parcel will arrive on the conveyor.' : 'Select a parcel from the conveyor, then scan its barcode.');
  $('parcel-details').hidden = !route;
  if (route) definition($('parcel-details'), [['Customer', p.customer], ['City', p.city], ['Category', p.category], ['Size / weight', `${p.size} / ${p.weight} kg`], ['Barcode', p.unreadable ? 'Unreadable' : p.barcode]]);
  const scan = $('scan');
  scan.firstChild.nodeValue = p?.scanned ? 'Barcode scanned ' : p?.scanning ? 'Scanning… ' : 'Scan barcode ';
  scan.disabled = Boolean(!active() || !p || p.scanned || p.scanning || busy);
  const handle = $('handle');
  handle.hidden = !route?.handling;
  handle.disabled = !active() || busy;
  put('handle', route?.handling || 'Handle parcel');
}
function renderCoach(s, parcel, lesson) {
  $('coach').hidden = !lesson;
  if (!lesson) return;
  $('coach').dataset.step = lesson.action;
  put('coach-progress', `COACH RIA  /  PARCEL ${Math.min(s.correct + 1, s.quota)} OF ${s.quota}`);
  put('coach-title', lesson.title);
  put('coach-text', coachNotice?.id === parcel.id && lesson.action === 'sort' ? coachNotice.text : lesson.text);
  $('coach-action').hidden = !lesson.button && lesson.action !== 'wait';
  $('coach-action').disabled = busy || lesson.action === 'wait';
  $('coach-action').dataset.action = lesson.action;
  put('coach-action-label', lesson.button || 'Scanning…');
  $('coach-key').hidden = !lesson.key;
  put('coach-key', lesson.key || '');
}

const motionReduced = () => state?.profile.settings.reducedMotion || matchMedia('(prefers-reduced-motion: reduce)').matches;
function playFeedback(s, feedback) {
  const effects = $('game-effects');
  const stamp = element('div', feedback.points > 0 ? `+${number(feedback.points)}` : number(feedback.points), 'score-pop');
  stamp.dataset.tone = feedback.points > 0 ? 'success' : 'error';
  effects.append(stamp);
  setTimeout(() => stamp.remove(), 1100);
  const delivery = nextDelivery;
  if (delivery?.shift === s.id && delivery.id === feedback.id) {
    nextDelivery = null;
    const bin = $('lanes').querySelector(`[data-lane="${delivery.lane}"]`);
    if (motionReduced()) return;
    const from = delivery.from;
    const to = bin.getBoundingClientRect();
    const parcel = delivery.sprite;
    parcel.classList.add('parcel-flight');
    document.body.append(parcel);
    const landed = parcel.animate([
      { transform: `translate(${from.x}px,${from.y}px) scale(1)`, opacity: 1 },
      { transform: `translate(${(from.x + to.x) / 2}px,${Math.min(from.y, to.y) - 20}px) rotate(18deg) scale(.8)`, opacity: 1, offset: .47 },
      { transform: `translate(${to.x + to.width / 3}px,${to.y + to.height / 2}px) rotate(32deg) scale(.2)`, opacity: 0 },
    ], { duration: 420, easing: 'ease-in-out' });
    landed.finished.then(() => {
      parcel.remove();
      if (shift()?.id === s.id) bin.animate([{ transform: 'translateY(0)' }, { transform: 'translateY(5px)' }, { transform: 'translateY(-2px)' }, { transform: 'translateY(0)' }], 260);
    }, () => parcel.remove());
  }
}
function celebrate() {
  if (motionReduced()) return;
  const effects = $('game-effects');
  for (let i = 0; i < 22; i++) {
    const bit = element('i', null, 'confetti');
    bit.style.setProperty('--burst-x', `${((i * 103) % 600) - 300}px`);
    bit.style.setProperty('--burst-y', `${-20 - ((i * 47) % 160)}px`);
    bit.style.setProperty('--burst-turn', `${i * 58}deg`);
    bit.style.setProperty('--burst-hue', `${[32, 49, 175, 350][i % 4]}`);
    effects.append(bit);
    setTimeout(() => bit.remove(), 1500);
  }
}

function render() {
  const s = shift();
  const playing = active();
  const p = state?.profile;
  const flags = p?.settings || {};
  const feedback = s?.last;
  const fbKey = `${s?.id}:${feedback?.id}:${feedback?.points}`;
  const seconds = s?.duration != null ? Math.max(0, Math.ceil((s.duration - s.elapsed) / 1000)) : null;
  const event = s?.event?.until > s?.elapsed ? s.event.name : null;
  const status = s ? `${names[s.mode]}${s.mode === 'career' ? ` ${s.level}` : ''} · ${event || s.objective}` : 'Standby';
  put('operator-name', p?.name || 'Operator');
  put('avatar', p?.avatar || 'OP');
  put('balance', p ? money(p.money) : '—');
  put('progress', p ? `Level ${p.level} · ${number(p.xp)} XP` : 'Level —');
  const announcement = state?.announcement;
  $('announcement').hidden = !announcement;
  put('announcement', announcement || '');
  document.querySelector('[data-panel=admin]').hidden = !p?.admin;
  $('mute').setAttribute('aria-pressed', String(Boolean(flags.muted)));
  $('mute').firstChild.nodeValue = flags.muted ? 'Muted ' : 'Sound ';
  document.body.classList.toggle('reduced-motion', Boolean(flags.reducedMotion));
  $('scene').dataset.state = s?.state || 'idle';
  $('scene').classList.toggle('is-live', playing);
  $('scene').classList.toggle('training', playing && s.mode === 'tutorial');
  $('learn').disabled = !state || busy;
  $('signal').dataset.state = s?.state || 'idle';
  $('shift-status').title = status;
  put('shift-status', status);
  put('score', number(s?.score));
  put('sorted', s ? `${s.correct}${s.quota ? ` / ${s.quota}` : ''}` : '—');
  put('accuracy', s ? `${number(s.accuracy)}%` : '—');
  $('accuracy').title = s?.quota ? `Minimum accuracy: ${s.minAccuracy}%` : 'Sorting accuracy';
  put('combo', s ? `${s.combo} · ×${s.multiplier}` : '—');
  put('lives', s ? s.lives ?? '∞' : '—');
  put('time', s ? seconds == null ? '∞' : `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}` : '—');
  $('pause').disabled = !s || !['playing', 'paused'].includes(s.state) || busy;
  $('pause').firstChild.nodeValue = s?.state === 'paused' ? 'Resume ' : 'Pause ';
  $('finish').hidden = s?.mode !== 'relaxed' || !playing;
  $('finish').disabled = busy;
  drawParcels(s);
  renderLaunch(s, playing);
  const parcel = currentParcel();
  const route = parcel && parcelRoute(parcel, state.catalog.lanes);
  const lesson = coachStep(s, parcel, route);
  renderCoach(s, parcel, lesson);
  renderLanes(s, route, lesson);
  renderStation(parcel, route);
  updateAudio(flags, playing);
  if (fbKey !== lastFeedback) {
    lastFeedback = fbKey;
    const tone = feedback ? feedback.points > 0 ? 'good' : 'bad' : '';
    $('feedback').dataset.tone = tone;
    put('feedback', feedback ? `${feedback.text} · ${feedback.points > 0 ? '+' : ''}${feedback.points} pts` : s ? 'Intake open. Scan your first parcel.' : 'Shift not started.');
    if (tone && (playing || nextDelivery)) { signalAudio(tone); playFeedback(s, feedback); }
  }
  if (s?.state === 'completed' && shownWin !== s.id) {
    shownWin = s.id;
    if (busy) celebrate();
  }
}
async function command(path, payload) {
  if (busy) return null;
  busy = true;
  render();
  showError();
  try { return await serial(path, payload); }
  catch (error) { showError(error.message); return null; }
  finally { busy = false; render(); }
}
async function action(type, args = {}) {
  if (!shift()) return;
  const response = await command('act', { type, shiftId: shift().id, ...args });
  if (type === 'scan' && response) signalAudio('scan');
}
function sortLane(lane, id = selected) {
  if (!active() || busy || !shift().lanes.includes(lane)) return;
  const parcel = shift().packages.find(p => p.id === id);
  if (!parcel) return;
  const route = parcelRoute(parcel, state.catalog.lanes);
  if (!route || (route.handling && (parcel.damaged || parcel.unreadable))) {
    $('feedback').dataset.tone = 'bad';
    put('feedback', route?.handling ? `${route.handling} before routing.` : 'Scan this parcel before routing.');
    return;
  }
  if (shift().mode === 'tutorial' && lane !== route.lane) {
    coachNotice = { id, text: `No penalty. Try the glowing ${route.name} bin, or press ${route.lane}.` };
    render();
    return;
  }
  const node = cards.get(id);
  if (node) {
    const sprite = node.cloneNode(true);
    sprite.removeAttribute('data-parcel-id');
    sprite.setAttribute('aria-hidden', 'true');
    sprite.tabIndex = -1;
    nextDelivery = { shift: shift().id, id, lane, sprite, from: node.getBoundingClientRect() };
  }
  void action('sort', { id, lane }).finally(() => { if (nextDelivery?.id === id) nextDelivery = null; });
}
function scan() {
  const p = currentParcel();
  if (!active() || !p || p.scanned || p.scanning) return;
  void action('scan', { id: p.id });
}
function pause() {
  if (active()) void action('pause');
  else if (shift()?.state === 'paused') { switchShift = false; void action('resume'); }
}
async function toggleMute() {
  if (!state || busy) return;
  void unlockAudio();
  await command('profile', { settings: { muted: !state.profile.settings.muted } });
  if ($('drawer').open && panels.current() === 'settings') panels.refresh();
}
$('mode').addEventListener('change', renderStart);
$('start-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (!state) return;
  void unlockAudio();
  const mode = $('mode').value;
  const payload = { mode };
  if (mode === 'career') payload.level = Number($('level').value);
  if (mode === 'time') payload.duration = Number($('duration').value);
  if (mode === 'challenge') payload.challenge = $('challenge').value;
  if (await command('start', payload)) $('main').focus({ preventScroll: true });
});
$('scan').addEventListener('click', scan);
$('handle').addEventListener('click', () => { if (active() && currentParcel()) void action('handle', { id: selected }); });
$('coach-action').addEventListener('click', () => {
  if ($('coach-action').dataset.action === 'scan') scan();
  else if ($('coach-action').dataset.action === 'handle' && active() && currentParcel()) void action('handle', { id: selected });
});
$('learn').addEventListener('click', async () => {
  if (active() && shift().mode === 'tutorial') { $('coach').scrollIntoView({ block: 'nearest' }); return; }
  if (shift()?.state === 'paused' && shift().mode === 'tutorial') { pause(); return; }
  if (['playing', 'paused'].includes(shift()?.state) && !window.confirm('Leave your current shift to start training?')) return;
  void unlockAudio();
  $('mode').value = 'tutorial';
  if (await command('start', { mode: 'tutorial' })) $('main').focus({ preventScroll: true });
});
$('pause').addEventListener('click', pause);
$('resume').addEventListener('click', pause);
$('finish').addEventListener('click', () => void action('finish'));
$('switch-shift').addEventListener('click', () => { switchShift = !switchShift; renderLaunch(shift(), false); });
$('lanes').addEventListener('click', event => { const lane = event.target.closest('[data-lane]'); if (lane) sortLane(Number(lane.dataset.lane)); });
$('tracks').addEventListener('click', event => { const node = event.target.closest('[data-parcel-id]'); if (node) setSelection(Number(node.dataset.parcelId)); });
$('mute').addEventListener('click', toggleMute);
function openPanel(panel) {
  if (active() && !busy) void action('pause');
  panels.open(panel);
}
$('help').addEventListener('click', () => openPanel('help'));
$('floor-nav').addEventListener('click', () => $('main').focus());
for (const button of document.querySelectorAll('[data-panel]')) button.addEventListener('click', () => openPanel(button.dataset.panel));
document.addEventListener('keydown', event => {
  if (event.repeat || event.altKey || event.ctrlKey || event.metaKey || $('drawer').open || event.target.closest?.('input,select,textarea,[contenteditable]')) return;
  const input = keyAction(event.key, { id: selected, paused: shift()?.state === 'paused', lanes: shift()?.lanes });
  if (!input) return;
  if (event.key === ' ' && event.target.closest?.('button:not(.parcel):not(#scan)')) return;
  event.preventDefault();
  if (input.type === 'mute') void toggleMute();
  else if (input.type === 'pause' || input.type === 'resume') pause();
  else if (input.type === 'scan') scan();
  else if (input.type === 'sort') sortLane(input.lane, input.id);
});
document.addEventListener('pointerdown', () => { void unlockAudio().then(() => updateAudio(state?.profile.settings, active())); }, { once: true });

let drag;
function underLane(x, y) {
  const node = document.elementFromPoint(x, y)?.closest('[data-lane]');
  return node?.disabled ? null : node;
}
function endDrag() {
  if (!drag) return;
  const { node, pointer, ghost, target } = drag;
  drag = null;
  ghost?.remove();
  target?.classList.remove('drop-target');
  node.classList.remove('is-dragging');
  if (node.hasPointerCapture(pointer)) node.releasePointerCapture(pointer);
}
$('tracks').addEventListener('pointerdown', event => {
  const node = event.target.closest('[data-parcel-id]');
  if (!node || !active() || !event.isPrimary || event.button !== 0) return;
  const id = Number(node.dataset.parcelId);
  setSelection(id);
  drag = { id, node, pointer: event.pointerId, x: event.clientX, y: event.clientY, target: null, ghost: null };
  node.setPointerCapture(event.pointerId);
});
$('tracks').addEventListener('pointermove', event => {
  if (!drag || drag.pointer !== event.pointerId) return;
  if (!drag.ghost && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) >= 6) {
    drag.ghost = drag.node.cloneNode(true);
    drag.ghost.classList.add('drag-ghost');
    drag.ghost.removeAttribute('data-parcel-id');
    drag.ghost.setAttribute('aria-hidden', 'true');
    drag.ghost.tabIndex = -1;
    document.body.append(drag.ghost);
    drag.node.classList.add('is-dragging');
  }
  if (!drag.ghost) return;
  drag.ghost.style.left = `${event.clientX}px`;
  drag.ghost.style.top = `${event.clientY}px`;
  const target = underLane(event.clientX, event.clientY);
  if (target === drag.target) return;
  drag.target?.classList.remove('drop-target');
  target?.classList.add('drop-target');
  drag.target = target;
});
$('tracks').addEventListener('pointerup', event => {
  if (!drag || drag.pointer !== event.pointerId) return;
  const lane = drag.ghost && underLane(event.clientX, event.clientY);
  const { id } = drag;
  endDrag();
  if (lane) sortLane(Number(lane.dataset.lane), id);
});
for (const type of ['pointercancel', 'lostpointercapture']) $('tracks').addEventListener(type, event => { if (drag?.pointer === event.pointerId) endDrag(); });

async function pump() {
  try {
    if (!state || failures && !active()) await serial('state');
    else if (active() && !busy) await serial('act', { type: 'tick', shiftId: shift().id });
    if (failures && $('error').textContent.startsWith('Connection interrupted')) showError();
    failures = 0;
  } catch (error) {
    failures++;
    if (failures === 1) showError(error.message);
    if (error.fromServer) try { await serial('state'); } catch { /* Retry after backoff. */ }
  }
  setTimeout(pump, failures ? Math.min(8000, 800 * 2 ** failures) : active() ? 600 : 1100);
}
render();
void pump();