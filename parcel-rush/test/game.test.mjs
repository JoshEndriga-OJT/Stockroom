import { test } from 'node:test';
import assert from 'node:assert/strict';

const game = () => import('../game.mjs');

test('sorting precedence provides exactly one lane for each combination', async () => {
  const { laneFor } = await game();
  for (let flags = 0; flags < 16; flags++) {
    const p = { damaged: flags & 8, returned: flags & 4, unreadable: flags & 2, express: flags & 1, region: 3 };
    assert.equal(laneFor(p), flags >= 8 ? 7 : flags >= 4 ? 6 : flags >= 2 ? 8 : flags ? 5 : 3);
  }
});

test('a package must be scanned and may only be scored once', async () => {
  const { start, act, laneFor } = await game();
  const s = start({ mode: 'relaxed', now: 1000, seed: 'test', upgrades: { scanner: 3 } });
  const { id } = s.packages[0];
  assert.throws(() => act(s, { type: 'sort', id, lane: 1 }, 1000), /scan/i);
  act(s, { type: 'scan', id }, 1000);
  if (s.packages[0].unreadable || s.packages[0].fragile || s.packages[0].damaged) act(s, { type: 'handle', id }, 1000);
  act(s, { type: 'sort', id, lane: laneFor(s.packages[0]) }, 1000);
  assert.equal(s.correct, 1);
  const prior = s.score;
  assert.throws(() => act(s, { type: 'sort', id, lane: 1 }, 1000), /active/i);
  assert.equal(s.score, prior);
});

test('pausing freezes shift and parcel deadlines across a long gap', async () => {
  const { start, act } = await game();
  const s = start({ mode: 'career', now: 1000, seed: 'pause' });
  act(s, { type: 'pause' }, 2000);
  act(s, { type: 'tick' }, 99000);
  assert.equal(s.elapsed, 1000);
  assert.equal(s.missed, 0);
  act(s, { type: 'resume' }, 100000);
  act(s, { type: 'tick' }, 101000);
  assert.equal(s.elapsed, 2000);
});

test('all fifty levels can be won with their available lanes and equipment', async () => {
  const { start, act, laneFor, levelFor } = await game();
  for (let level = 1; level <= 50; level++) {
    const s = start({ mode: 'career', level, now: 0, seed: `level-${level}` });
    const config = levelFor(level);
    for (let now = 0; now <= s.duration && s.state === 'playing'; now += 500) {
      act(s, { type: 'tick' }, now);
      if (s.state !== 'playing') break;
      for (const p of [...s.packages]) {
        assert.ok(config.lanes.includes(laneFor(p)), `level ${level}, parcel ${p.id}`);
        act(s, { type: 'scan', id: p.id }, now);
        if (p.unreadable || p.fragile || p.damaged) act(s, { type: 'handle', id: p.id }, now + 450);
        act(s, { type: 'sort', id: p.id, lane: laneFor(p) }, now + 450);
        if (s.state !== 'playing') break;
      }
    }
    assert.equal(s.state, 'completed', `level ${level}`);
    assert.equal(s.report.stars, 3, `level ${level}`);
    assert.ok(s.correct >= config.quota);
  }
});

test('a mistake resets a combo and its penalty is never multiplied', async () => {
  const { start, act, laneFor } = await game();
  const s = start({ mode: 'endless', now: 0, seed: 'combo', upgrades: { scanner: 3 } });
  for (let i = 0; i < 5; i++) {
    const now = i === 0 ? 0 : s.next;
    act(s, { type: 'tick' }, now);
    const p = s.packages[0];
    act(s, { type: 'scan', id: p.id }, now);
    if (p.unreadable || p.fragile || p.damaged) act(s, { type: 'handle', id: p.id }, now);
    act(s, { type: 'sort', id: p.id, lane: laneFor(p) }, now);
    if (i === 4) assert.ok(s.last.points >= 150);
  }
  const now = s.next;
  act(s, { type: 'tick' }, now);
  const p = s.packages[0];
  const before = s.score;
  act(s, { type: 'scan', id: p.id }, now);
  if (p.unreadable || p.fragile || p.damaged) act(s, { type: 'handle', id: p.id }, now);
  act(s, { type: 'sort', id: p.id, lane: laneFor(p) === 1 ? 2 : 1 }, now);
  assert.equal(s.score, before - 75);
  assert.equal(s.combo, 0);
});

test('tutorial stays untimed and covers scanning and manual inspection', async () => {
  const { start, act, laneFor } = await game();
  const s = start({ mode: 'tutorial', now: 0, seed: 'lesson' });
  let p = s.packages[0];
  act(s, { type: 'tick' }, 60000);
  assert.equal(s.missed, 0);
  for (let i = 0; i < 3; i++) {
    p = s.packages[0];
    const scanAt = 60000 + i * 450;
    act(s, { type: 'scan', id: p.id }, scanAt);
    if (i === 1) {
      assert.ok(p.unreadable);
      assert.throws(() => act(s, { type: 'sort', id: p.id, lane: 8 }, scanAt + 450), /inspect/i);
      act(s, { type: 'handle', id: p.id }, scanAt + 450);
    }
    act(s, { type: 'sort', id: p.id, lane: laneFor(p) }, scanAt + 450);
  }
  assert.equal(s.state, 'completed');
});

test('labels remain unreadable during the 450ms base scan', async () => {
  const { start, act, view } = await game();
  const s = start({ mode: 'career', now: 0 });
  act(s, { type: 'scan', id: 1 }, 0);
  act(s, { type: 'tick' }, 449);
  assert.equal(view(s).packages[0].scanning, true);
  assert.equal(view(s).packages[0].city, undefined);
  act(s, { type: 'tick' }, 450);
  assert.ok(view(s).packages[0].city);
});

test('training ignores automation and lets the player retry a wrong bin without a penalty', async () => {
  const { start, act, view } = await game();
  const s = start({ mode: 'tutorial', now: 0, upgrades: { autoScan: 1, inspection: 1 } });
  assert.equal(view(s).packages[0].city, undefined);
  act(s, { type: 'scan', id: 1 }, 0);
  assert.throws(() => act(s, { type: 'sort', id: 1, lane: 2 }, 450), /Metro Manila/);
  assert.equal(s.score, 0);
  assert.equal(s.packages[0].id, 1);
});

test('dispatching an unsecured fragile parcel breaks it for a 100-point penalty', async () => {
  const { start, act, laneFor } = await game();
  const s = start({ mode: 'challenge', challenge: 'fragile', now: 0, seed: 'fragile', upgrades: { scanner: 3 } });
  const p = s.packages[0];
  assert.ok(p.fragile);
  act(s, { type: 'scan', id: p.id }, 0);
  if (p.damaged || p.unreadable) {
    // Advance to a fragile parcel with an intact, readable label.
    act(s, { type: 'tick' }, s.next);
  }
  const target = s.packages.find(p => p.fragile && !p.damaged && !p.unreadable);
  assert.ok(target);
  act(s, { type: 'scan', id: target.id }, s.elapsed);
  act(s, { type: 'sort', id: target.id, lane: laneFor(target) }, s.elapsed);
  assert.equal(s.score, -100);
  assert.equal(s.history[0].playerDamage, true);
});

test('unattended endless gameplay ends when all lives are lost', async () => {
  const { start, act } = await game();
  const s = start({ mode: 'endless', now: 0, seed: 'unattended' });
  act(s, { type: 'tick' }, 45000);
  assert.equal(s.state, 'failed');
  assert.equal(s.lives, 0);
  assert.equal(s.score, -250);
});

test('scheduled sale events affect arrivals on their matching calendar day', async () => {
  const { start, act, laneFor } = await game();
  const now = Date.UTC(2026, 11, 12);
  const s = start({ mode: 'career', level: 25, now, seed: 'sale-day', upgrades: { scanner: 3 } });
  for (let elapsed = 0; elapsed <= 32000; elapsed += 1000) {
    act(s, { type: 'tick' }, now + elapsed);
    for (const p of [...s.packages]) {
      act(s, { type: 'scan', id: p.id }, now + elapsed);
      if (p.unreadable || p.fragile || p.damaged) act(s, { type: 'handle', id: p.id }, now + elapsed);
      act(s, { type: 'sort', id: p.id, lane: laneFor(p) }, now + elapsed);
    }
  }
  assert.equal(s.event.name, '12.12 Christmas Sale');
  assert.ok(s.next - s.elapsed <= s.interval * 0.74 + 1);
});
