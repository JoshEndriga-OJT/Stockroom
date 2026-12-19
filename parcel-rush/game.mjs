import { createHash, randomUUID } from 'node:crypto';

export const LANES = ['Metro Manila', 'Luzon', 'Visayas', 'Mindanao', 'Express', 'Returns', 'Damaged', 'Inspection'];
export const MODES = ['career', 'endless', 'time', 'challenge', 'relaxed', 'tutorial'];
export const CHALLENGES = {
  perfect: 'Perfect accuracy', express: 'Express rush', fragile: 'Fragile handling', survival: 'No mistakes',
  inspection: 'Barcode inspection', sale: 'Mega sale', overload: 'Warehouse overload',
};
const PLACES = ['Quezon City', 'Baguio', 'Cebu City', 'Davao City'];
const CUSTOMERS = ['Amihan D.', 'Tala V.', 'Isla T.', 'Mayumi Q.', 'Lakan F.', 'Bayani M.', 'Alon B.'];
const TYPES = ['Electronics', 'Clothing', 'Food', 'Documents', 'Cash on delivery', 'Mystery'];
const OBJECTIVES = [
  'First day on the dock', 'The northern route', 'Manifest check', 'Neighborhood dispatch', 'Garage graduation',
  'A shipment to Cebu', 'Mindanao connection', 'Handle with care', 'Island network', 'Four-lane relay',
  'Priority intake', 'Express manifest', 'The reverse route', 'Return to sender', 'Rush-hour checkpoint',
  'Damage assessment', 'Crushed cargo', 'Priority triage', 'Customer confidence', 'Regional dispatch',
  'Unreadable shipment', 'Manual verification', 'Twin belt induction', 'Second intake', 'Payday peak',
  'Night dispatch', 'Barcode blackout', 'Queue coordination', 'Regional surge', 'Transfer window',
  'Warehouse handover', 'Dock supervisor', 'High-volume intake', 'Capacity planning', 'A tighter deadline',
  'Freight rotation', 'National relay', 'Cross-dock pressure', 'Operations review', 'Hub certification',
  'Island-wide sale', 'Morning backlog', 'Flash sale marathon', 'Express takeover', 'Holiday overflow',
  'Blackout recovery', 'National sales event', 'Midnight dispatch', 'Final audit', 'Logistics legend',
];
export const EVENTS = ['Payday Sale', 'Flash Sale', '9.9 Mega Sale', '10.10 Shopping Festival', '11.11 Mega Sale', '12.12 Christmas Sale', 'Holiday Rush', 'Heavy Rain Delivery Delay', 'Conveyor Belt Breakdown', 'Barcode Scanner Malfunction', 'VIP Customer Delivery', 'Unexpected Bulk Orders', 'Power Interruption'];

function scheduledEvent(now) {
  const date = new Date(now + 8 * 3600000);
  const month = date.getUTCMonth() + 1;
  const day = date.getUTCDate();
  if (month >= 9 && day === month) return EVENTS[month - 7];
  if (month === 12 && day >= 20) return EVENTS[6];
  if (day === 15 || day === 30) return EVENTS[0];
  return null;
}

export function levelFor(level) {
  const stage = level <= 5 ? 0 : level <= 10 ? 1 : level <= 20 ? 2 : level <= 30 ? 3 : level <= 40 ? 4 : 5;
  return { level, objective: OBJECTIVES[level - 1], lanes: [1, 2, 3, 4, 5, 6, 7, 8].slice(0, [2, 4, level < 13 ? 5 : level < 16 ? 6 : 7, 8, 8, 8][stage]),
    duration: (61 + level) * 1000, quota: 6 + Math.floor(level * 0.62), accuracy: 65 + stage * 5,
    interval: Math.max(900, 4100 - 61 * level), belts: level < 23 ? 1 : 2,
    money: 140 + level * 30, xp: 40 + level * 12,
    unlock: level === 50 ? 'Logistics Legend' : `Career level ${level + 1}` };
}

export function laneFor(p) {
  return p.damaged ? 7 : p.returned ? 6 : p.unreadable ? 8 : p.express ? 5 : p.region;
}

export function multiplier(combo) {
  return combo >= 50 ? 5 : combo >= 30 ? 4 : combo >= 20 ? 3 : combo >= 10 ? 2 : combo >= 5 ? 1.5 : 1;
}

function random(seed, index) {
  const bytes = createHash('sha256').update(`${seed}:${index}`).digest();
  return i => bytes[i] / 256;
}

export function start({ mode, level = 1, now, seed = randomUUID(), duration = 60, challenge = 'perfect', upgrades = {}, warehouse = 0, durability = 100, employees = [], config, forcedEvent }) {
  if (!MODES.includes(mode)) throw new Error('Unknown game mode.');
  if (mode === 'time' && ![60, 120, 300].includes(duration)) throw new Error('Invalid time attack duration.');
  if (mode === 'challenge' && !Object.hasOwn(CHALLENGES, challenge)) throw new Error('Unknown challenge.');
  const career = mode === 'career';
  const lesson = mode === 'tutorial';
  if (lesson) { upgrades = {}; employees = []; }
  const base = career ? config || levelFor(level) : levelFor(26);
  const s = { id: randomUUID(), seed, mode, level, challenge, state: 'playing', elapsed: 0, clock: now,
    duration: career ? base.duration + 5000 * (upgrades.time || 0) : mode === 'time' ? duration * 1000 : mode === 'challenge' ? 75000 : null,
    quota: career ? base.quota : lesson ? 3 : mode === 'challenge' ? 15 : null,
    minAccuracy: career ? base.accuracy : mode === 'challenge' && ['perfect', 'survival'].includes(challenge) ? 100 : 70,
    objective: career ? base.objective : lesson ? 'Scanner orientation' : mode === 'challenge' ? CHALLENGES[challenge] : { time: `${duration}-second sprint`, relaxed: 'Training floor', endless: 'Open-ended dispatch' }[mode],
    lanes: lesson ? [1, 2, 8] : base.lanes, interval: lesson ? 0 : mode === 'endless' ? 4200 : mode === 'challenge' && ['sale', 'overload'].includes(challenge) ? 1350 : base.interval,
    belts: lesson ? 1 : Math.min(3, base.belts + (upgrades.belts || 0)),
    lives: lesson || mode === 'relaxed' || mode === 'time' ? null : mode === 'challenge' && challenge === 'survival' ? 1 : 5 + (upgrades.lives || 0),
    score: 0, correct: 0, wrong: 0, missed: 0, combo: 0, best: 0, express: 0, fragile: 0, inspections: 0, scans: 0,
    packages: [], history: [], seq: 0, next: 0, earn: 0, processing: 0, event: null, eventCount: 0,
    nextEvent: !lesson && mode !== 'relaxed' && (forcedEvent || level >= 21 || mode === 'endless' || mode === 'challenge') ? 27000 : null,
    scheduled: forcedEvent || scheduledEvent(now), upgrades, warehouse, durability, employees, staffActions: [], reward: career ? { money: base.money, xp: base.xp, unlock: base.unlock } : null,
  };
  spawn(s, 0);
  s.next = s.interval;
  return s;
}

function spawn(s, at) {
  const index = ++s.seq;
  const r = random(s.seed, index);
  const lesson = s.mode === 'tutorial';
  const region = lesson ? (index === 3 ? 2 : 1) : 1 + Math.floor(r(0) * Math.min(4, s.lanes.length));
  const featured = s.mode === 'challenge' ? s.challenge : '';
  const damaged = s.lanes.includes(7) && r(1) < 0.10;
  const returned = s.lanes.includes(6) && r(2) < 0.12;
  const unreadable = s.lanes.includes(8) && (lesson ? index === 2 : featured === 'inspection' || r(3) < (s.event?.name === EVENTS[9] ? 0.4 : 0.13));
  const express = s.lanes.includes(5) && (featured === 'express' || r(4) < 0.23);
  const fragile = !lesson && s.lanes.length >= 4 && (featured === 'fragile' || r(5) < 0.24);
  const oversize = (s.upgrades.storage || 0) > 0 && r(6) > 0.85;
  const size = oversize ? 'Oversized' : ['Small', 'Medium', 'Large'][Math.floor(r(6) * 3)];
  const wear = Math.max(0, 55 - (s.durability ?? 100)) * 36;
  const ttl = lesson || s.mode === 'relaxed' ? null : Math.max(7500, (express ? 13500 : 19000) - s.level * 110 + (s.upgrades.speed || 0) * 2000 + s.warehouse * 450 - wear);
  const tracking = `PR-${s.id.replaceAll('-', '').slice(0, 16).toUpperCase()}-${String(index).padStart(4, '0')}`;
  const p = { id: index, tracking, order: `ORD-${tracking.slice(3)}`, barcode: createHash('sha256').update(tracking).digest('hex').slice(0, 12),
    region, city: PLACES[region - 1], customer: CUSTOMERS[Math.floor(r(7) * CUSTOMERS.length)],
    address: `Simulated Unit ${1 + Math.floor(r(8) * 200)}, Parcel District, ${PLACES[region - 1]}`, category: oversize ? 'Oversized cargo' : TYPES[Math.floor(r(9) * TYPES.length)],
    size, weight: Math.round((oversize ? 15 + r(10) * 12 : 0.2 + r(10) * 9) * 10) / 10,
    value: Math.round(30 + r(11) * 90), damaged, returned, unreadable, express, fragile,
    spawned: at, ttl, belt: (index - 1) % s.belts, scanned: Boolean(s.upgrades.autoScan),
    handled: Boolean(s.upgrades.autoScan && s.upgrades.inspection && unreadable && !damaged && !fragile) };
  if (p.scanned) s.scans++;
  s.packages.push(p);
  return p;
}

function accuracy(s) {
  const total = s.correct + s.wrong + s.missed;
  return total ? 100 * s.correct / total : 100;
}

function finish(s, completed) {
  s.state = completed ? 'completed' : 'failed';
  const acc = accuracy(s);
  const perfect = s.correct > 0 && acc === 100;
  const bonus = perfect && completed && !['relaxed', 'tutorial'].includes(s.mode) ? 1000 : 0;
  s.score += bonus;
  const gross = s.earn + (completed ? s.reward?.money || 0 : 0) + (bonus ? 100 : 0);
  const salaries = Math.ceil(s.employees.filter(e => e.active).reduce((n, e) => n + e.salary, 0));
  const maintenance = s.correct || s.wrong ? Math.max(0, 10 + s.warehouse * 23 - s.staffActions.filter(x => x.role === 'Technician').length * 3) : 0;
  const penalties = 10 * s.wrong + 5 * s.missed + 15 * (s.damage || 0);
  s.report = { accuracy: acc, stars: completed ? (perfect ? 3 : acc >= 90 ? 2 : 1) : 0,
    received: s.seq, processed: s.correct + s.wrong, average: (s.correct + s.wrong) ? s.processing / (s.correct + s.wrong) / 1000 : 0,
    satisfaction: Math.round(acc), bonus, gross, salaries, maintenance, penalties, profit: gross - salaries - maintenance - penalties,
    xp: 3 * s.correct + (completed ? s.reward?.xp || 0 : 0), unlock: completed ? s.reward?.unlock : null };
}

function consumeLife(s) {
  s.combo = 0;
  if (s.lives != null) s.lives--;
  if (s.lives === 0) finish(s, false);
}

function advance(s, now) {
  if (s.state !== 'playing') return;
  const elapsed = s.elapsed + Math.max(0, now - s.clock);
  s.clock = Math.max(now, s.clock);
  const target = s.duration != null ? Math.min(elapsed, s.duration) : elapsed;
  while (s.state === 'playing') {
    const due = s.packages.reduce((v, p) => p.ttl == null ? v : Math.min(v, p.spawned + p.ttl), Infinity);
    const arrival = s.mode === 'tutorial' || (s.duration != null && s.next >= s.duration) ? Infinity : s.next;
    const eventAt = s.nextEvent ?? Infinity;
    const at = Math.min(due, arrival, eventAt);
    if (at > target) break;
    s.elapsed = at;
    if (eventAt === at) {
      const count = s.eventCount++;
      s.nextEvent = s.mode === 'endless' ? at + 45000 : null;
      const choice = random(s.seed, `event-${count}`)(0);
      s.event = { name: (count === 0 && s.scheduled) || EVENTS[Math.floor(choice * EVENTS.length)], until: at + 14000 };
    }
    for (const p of [...s.packages]) if (p.ttl != null && p.spawned + p.ttl <= at && s.state === 'playing') {
      s.packages.splice(s.packages.indexOf(p), 1);
      s.history.push({ ...p, outcome: 'missed', at });
      s.last = { id: p.id, text: 'Parcel missed', points: -50 };
      s.score -= 50;
      s.missed++;
      consumeLife(s);
    }
    if (at === arrival && s.state === 'playing') {
      if (s.mode === 'endless' && s.interval > 850) s.interval = Math.max(850, s.interval - 34);
      const event = s.event?.until > at ? s.event.name : null;
      const slow = [EVENTS[7], EVENTS[8], EVENTS[12]].includes(event);
      const surge = event && !slow && event !== EVENTS[9];
      if (s.packages.length < s.belts * 5 + (s.upgrades.storage || 0)) {
        const p = spawn(s, at);
        if (event === EVENTS[10]) p.value *= 2;
        if (event === EVENTS[9] && p.unreadable && p.scanned) { p.scanned = false; s.scans--; }
        staff(s, at, p);
      }
      s.next = at + Math.max(700, Math.round(s.interval * (slow ? 1.4 : surge ? 0.74 : 1)));
    }
  }
  if (s.state === 'playing') {
    s.elapsed = target;
    if (s.duration != null && target >= s.duration) finish(s, !s.quota || (s.correct >= s.quota && accuracy(s) >= s.minAccuracy));
  }
}

function staff(s, at, parcel) {
  for (const e of s.employees) {
    if (!e.active || e.energy <= 0 || s.seq % Math.max(2, 8 - e.skill) !== 0) continue;
    const target = s.packages.find(p => p !== parcel && p.scanned && (p.handled || !(p.fragile || p.unreadable || p.damaged)));
    if (e.role === 'Scanner' && !parcel.scanned) {
      parcel.scanned = true; s.scans++;
    } else if (e.role === 'Inspector' && parcel.scanned && (parcel.fragile || parcel.unreadable || parcel.damaged)) {
      parcel.handled = true;
    } else if (e.role === 'Sorter' && target) {
      sort(s, target, laneFor(target));
    } else if (e.role === 'Assistant' && parcel.ttl !== null) {
      parcel.ttl += 2500;
    } else if (e.role === 'Supervisor' && s.combo >= 3) {
      s.earn += 10;
    } else if (!['Driver', 'Technician'].includes(e.role)) continue;
    e.energy--;
    s.staffActions.push({ id: e.id, role: e.role, at });
    if (s.state !== 'playing') break;
  }
  if (s.state === 'playing' && s.upgrades.autoSort && s.seq % (6 - s.upgrades.autoSort) === 0) {
    const p = s.packages.find(x => x.scanned && (x.handled || !(x.fragile || x.unreadable || x.damaged)));
    if (p) sort(s, p, laneFor(p));
  }
}

function sort(s, p, lane) {
  const playerDamage = p.fragile && !p.handled;
  const correct = !playerDamage && laneFor(p) === lane;
  const points = correct ? Math.round((lane === 8 ? 100 : lane === 5 ? 150 : p.fragile ? 125 : 100) * multiplier(s.combo + 1)) : playerDamage ? -100 : -75;
  s.packages.splice(s.packages.indexOf(p), 1);
  s.processing += s.elapsed - p.spawned;
  s.score += points;
  s.last = { id: p.id, text: correct ? 'Routed correctly' : playerDamage ? 'Fragile parcel damaged' : `Wrong lane · ${LANES[laneFor(p) - 1]}`, points };
  s.history.push({ ...p, lane, outcome: correct ? 'correct' : 'wrong', playerDamage, at: s.elapsed });
  if (correct) {
    s.correct++;
    s.combo++;
    s.best = Math.max(s.best, s.combo);
    s.earn += Math.floor(p.value / 3);
    if (lane === 5) s.express++;
    if (lane === 8) s.inspections++;
    if (p.fragile) s.fragile++;
  } else {
    if (playerDamage) s.damage = (s.damage || 0) + 1;
    s.wrong++;
    consumeLife(s);
  }
  if (s.state === 'playing' && s.quota && s.correct >= s.quota && accuracy(s) >= s.minAccuracy) finish(s, true);
  if (s.state === 'playing' && s.mode === 'tutorial') spawn(s, s.elapsed);
}

export function act(s, action, now) {
  if (action.type === 'resume' && s.state === 'paused') {
    s.state = 'playing'; s.clock = now; return;
  }
  advance(s, now);
  if (action.type === 'tick' || s.state === 'completed' || s.state === 'failed') return;
  if (s.state !== 'playing') throw new Error('Resume the shift first.');
  if (action.type === 'pause') { s.state = 'paused'; return; }
  if (action.type === 'finish' && s.mode === 'relaxed') { finish(s, true); return; }
  const p = s.packages.find(p => p.id === action.id);
  if (!p) throw new Error('That parcel is no longer active.');
  if (action.type === 'scan') {
    if (!p.scanned) {
      p.scanned = true;
      p.ready = s.elapsed + Math.max(0, 450 - (s.upgrades.scanner || 0) * 150);
      if (s.upgrades.inspection && p.unreadable && !p.damaged && !p.fragile) p.handled = true;
      s.scans++;
    }
    return;
  }
  if (!p.scanned || (p.ready || 0) > s.elapsed) throw new Error('Scan the barcode and wait for the label first.');
  if (action.type === 'handle') {
    if (!(p.unreadable || p.damaged || p.fragile)) throw new Error('This parcel needs no special handling.');
    p.handled = true; return;
  }
  if (action.type !== 'sort' || !s.lanes.includes(action.lane)) throw new Error('Select an open sorting lane.');
  if (!p.handled && p.damaged) throw new Error('File a damage report first.');
  if (!p.handled && p.unreadable) throw new Error('Manually inspect this label first.');
  if (s.mode === 'tutorial' && laneFor(p) !== action.lane) throw new Error(`No penalty. Try the ${LANES[laneFor(p) - 1]} lane.`);
  sort(s, p, action.lane);
}

export function view(s) {
  if (!s) return null;
  const { seed, clock, history, seq, earn, employees, upgrades, scheduled, nextEvent, staffActions, ...rest } = s;
  return { ...rest, received: seq, accuracy: accuracy(s), multiplier: multiplier(s.combo), staffCount: staffActions.length,
    packages: s.packages.map(p => {
      if (p.scanned && (p.ready || 0) <= s.elapsed) return p;
      const { id, tracking, size, belt, spawned, ttl, scanned } = p;
      return { id, tracking, size, belt, spawned, ttl, scanning: scanned };
    }) };
}
