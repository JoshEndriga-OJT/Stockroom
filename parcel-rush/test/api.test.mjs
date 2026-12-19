import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import { setTimeout as delay } from 'node:timers/promises';

async function harness(t, filename = ':memory:', opts = {}) {
  const { createApp } = await import('../server.mjs');
  const server = createApp({ filename, ...opts });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const base = `http://127.0.0.1:${server.address().port}`;
  const close = () => new Promise(resolve => { server.close(resolve); server.closeAllConnections(); });
  t.after(close);
  const client = (session = '') => {
    let cookie = session;
    return { get cookie() { return cookie; }, async request(route, payload, extra = {}) {
      const response = await fetch(`${base}/api/${route}`, { headers: {
        ...(cookie && { cookie }), ...(payload && { 'content-type': 'application/json', origin: base }), ...extra,
      }, ...(payload && { method: 'POST', body: JSON.stringify(payload) }) });
      if (response.headers.has('set-cookie')) cookie = response.headers.get('set-cookie').split(';')[0];
      return { code: response.status, ...(await response.json()) };
    } };
  };
  return { client, close };
}

async function firstParcel(c) {
  const a = await c.request('start', { mode: 'career' });
  assert.equal(a.code, 200);
  assert.equal(a.shift.packages[0].region, undefined);
  const id = a.shift.packages[0].id;
  await c.request('act', { type: 'scan', id });
  await delay(475);
  const b = await c.request('act', { type: 'tick' });
  const { tracking, region } = b.shift.packages[0];
  assert.ok(region);
  const d = await c.request('act', { type: 'sort', id, lane: region, score: 1e9 });
  assert.equal(d.shift.score, 100);
  return { id, tracking };
}

test('guest profile survives registration, logout, and login', async t => {
  const { client } = await harness(t);
  const c = client();
  const guest = await c.request('state');
  assert.equal(guest.profile.registered, false);
  const { tracking } = await firstParcel(c);
  const signup = await c.request('register', { username: 'DockPilot', email: 'pilot@example.test', password: 'local-test-password' });
  assert.equal(signup.profile.registered, true);
  assert.ok(signup.recoveryCode);
  await c.request('logout', {});
  assert.equal((await c.request('state')).profile.registered, false);
  const signin = await c.request('login', { username: 'DockPilot', password: 'local-test-password' });
  assert.equal(signin.profile.name, 'DockPilot');
  assert.equal((await c.request('orders')).items[0].tracking, tracking);
  await c.request('logout', {});
  assert.equal((await c.request('recover', { username: 'DockPilot', code: signup.recoveryCode, password: 'replacement-password' })).code, 200);
  assert.equal((await c.request('login', { username: 'DockPilot', password: 'local-test-password' })).code, 401);
  assert.equal((await c.request('login', { username: 'DockPilot', password: 'replacement-password' })).code, 200);
});

test('sort history and dispatch transitions persist across a server reboot', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'parcel-rush-'));
  const filename = join(dir, 'test.sqlite');
  const first = await harness(t, filename);
  t.after(() => rm(dir, { recursive: true, force: true }));
  const c = first.client();
  await c.request('state');
  const { tracking, id } = await firstParcel(c);
  assert.equal((await c.request('act', { type: 'sort', id, lane: 1 })).code, 400);
  assert.equal((await c.request('order', { tracking, action: 'deliver' })).code, 400);
  for (const action of ['load', 'dispatch', 'deliver']) assert.equal((await c.request('order', { tracking, action })).code, 200);
  await first.close();
  const second = await harness(t, filename);
  const recovered = second.client(c.cookie);
  assert.equal((await recovered.request('state')).shift.correct, 1);
  const orders = await recovered.request(`orders?q=${tracking}&status=Delivered`);
  assert.equal(orders.total, 1);
  assert.deepEqual(orders.items[0].history.map(e => e.status), ['Order Placed', 'Confirmed', 'Packed', 'Received at Warehouse', 'Scanned', 'Sorted', 'Loaded', 'Out for Delivery', 'Delivered']);
  await second.close();
  await rm(dir, { recursive: true, force: true });
});

test('server refuses cross-origin mutations, administrative reads, and overspending', async t => {
  const { client } = await harness(t);
  const c = client();
  await c.request('state');
  assert.equal((await c.request('purchase', { id: 'scanner' }, { origin: 'https://not-parcel.example' })).code, 403);
  assert.equal((await c.request('admin')).code, 403);
  assert.equal((await c.request('purchase', { id: 'autoSort' })).code, 400);
  assert.equal((await c.request('start', { mode: 'career', level: 50 })).code, 400);
  const bought = await c.request('purchase', { id: 'scanner' });
  const upgrade = bought.catalog.upgrades.find(x => x.id === 'scanner');
  assert.equal(bought.profile.money, 500 - upgrade.base);
  assert.equal(bought.profile.upgrades.scanner, 1);
  assert.equal((await c.request('state')).profile.money, bought.profile.money);
});

test('a successful shift settles rewards once and only registered players rank', async t => {
  let now = Date.now();
  const { client } = await harness(t, ':memory:', { clock: () => now });
  const c = client();
  await c.request('state');
  await c.request('register', { username: 'RankingPilot', email: 'ranking@example.test', password: 'local-test-password' });
  let s = await c.request('start', { mode: 'career' });
  for (let i = 0; i < s.shift.quota; i++) {
    if (!s.shift.packages.length) { now += s.shift.interval; s = await c.request('act', { type: 'tick' }); }
    const id = s.shift.packages[0].id;
    s = await c.request('act', { type: 'scan', id });
    now += 450;
    s = await c.request('act', { type: 'tick' });
    s = await c.request('act', { type: 'sort', id, lane: s.shift.packages[0].region });
  }
  assert.equal(s.shift.state, 'completed');
  assert.equal(s.profile.level, 2);
  const retry = await c.request('act', { type: 'tick' });
  assert.equal(retry.profile.money, s.profile.money);
  const rank = await c.request('leaderboard?mode=career&period=all&metric=score');
  assert.equal(rank.entries.length, 1);
  assert.equal(rank.entries[0].value, s.shift.score);
  const claim = await c.request('claim', { id: 'first' });
  assert.ok(claim.profile.money > s.profile.money);
  assert.equal((await c.request('claim', { id: 'first' })).code, 400);
});

test('a trained scanner contributes to a shift and spends saved energy', async t => {
  let now = Date.now();
  const { client } = await harness(t, ':memory:', { clock: () => now });
  const c = client();
  await c.request('state');
  let r = await c.request('employee', { action: 'hire', role: 'Scanner' });
  const id = r.employees[0].id;
  await c.request('employee', { action: 'train', id });
  await c.request('employee', { action: 'train', id });
  r = await c.request('employee', { action: 'promote', id });
  assert.equal(r.employees[0].skill, 2);
  r = await c.request('start', { mode: 'relaxed' });
  for (let i = 0; i < 5; i++) {
    now += r.shift.interval;
    r = await c.request('act', { type: 'tick' });
  }
  assert.ok(r.shift.staffCount >= 1);
  assert.ok(r.shift.packages.some(p => p.scanned));
  await c.request('act', { type: 'finish' });
  assert.equal((await c.request('state')).employees[0].energy, 9);
  r = await c.request('employee', { action: 'rest', id });
  assert.equal(r.employees[0].energy, 10);
  assert.equal(r.employees[0].active, false);
  await c.request('employee', { action: 'assign', id, role: 'Inspector', active: true });
  assert.equal((await c.request('state')).employees[0].role, 'Inspector');
  await c.request('employee', { action: 'dismiss', id });
  assert.equal((await c.request('state')).employees.length, 0);
});

test('administrators can change prices and suspend players with durable audit entries', async t => {
  const dir = await mkdtemp(join(tmpdir(), 'parcel-admin-'));
  const filename = join(dir, 'test.sqlite');
  const { client, close } = await harness(t, filename);
  t.after(() => rm(dir, { recursive: true, force: true }));
  const a = client();
  const p = client();
  for (const [c, name] of [[a, 'AdminTester'], [p, 'PlayerTester']]) {
    await c.request('state');
    await c.request('register', { username: name, email: `${name}@sample.test`, password: 'local-test-password' });
  }
  const { openDatabase } = await import('../db.mjs');
  const db = openDatabase(filename);
  db.run("UPDATE users SET role='admin' WHERE username='AdminTester'");
  db.close();
  const data = await a.request('admin');
  const { id } = data.players.find(u => u.name === 'PlayerTester');
  assert.equal(await p.request('admin').then(r => r.code), 403);
  assert.equal(await a.request('admin', { action: 'price', id: 'scanner', price: 111 }).then(r => r.code), 200);
  assert.equal((await p.request('state')).catalog.upgrades.find(u => u.id === 'scanner').base, 111);
  assert.equal((await a.request('admin', { action: 'level', id: 1, quota: 70 })).code, 400);
  assert.equal((await a.request('admin', { action: 'level', id: 1, quota: 8, objective: 'Practice Dispatch' })).code, 200);
  assert.equal((await p.request('start', { mode: 'career' })).shift.quota, 8);
  assert.equal((await a.request('admin', { action: 'goal', id: 'daily-sort', target: 90 })).code, 200);
  assert.equal((await p.request('state')).missions.find(g => g.id === 'daily-sort').target, 90);
  assert.equal((await a.request('admin', { action: 'event', name: 'Not an event' })).code, 400);
  assert.equal((await a.request('admin', { action: 'event', name: 'Flash Sale' })).code, 200);
  assert.equal((await a.request('admin')).event, 'Flash Sale');
  await a.request('admin', { action: 'announce', text: 'Temporary test announcement.' });
  assert.equal((await p.request('state')).announcement, 'Temporary test announcement.');
  await a.request('admin', { action: 'suspend', id });
  assert.equal((await p.request('purchase', { id: 'scanner' })).code, 401);
  assert.equal((await p.request('login', { username: 'PlayerTester', password: 'local-test-password' })).code, 401);
  await a.request('admin', { action: 'restore', id });
  assert.equal((await p.request('login', { username: 'PlayerTester', password: 'local-test-password' })).code, 200);
  assert.equal((await a.request('admin')).logs.length, 7);
  await close();
});
