import { randomUUID } from 'node:crypto';
import { decode, encode } from './db.mjs';
import { act, CHALLENGES, EVENTS, LANES, MODES, start, view } from './game.mjs';
import { GOALS, periodStart, ROLES, UPGRADES, WAREHOUSES } from './economy.mjs';

export class HttpError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}
export function check(condition, message, status = 400) {
  if (!condition) throw new HttpError(status, message);
}
export const DEFAULT_SETTINGS = { music: 25, sfx: 65, ambient: 20, muted: false, reducedMotion: false };
const SCORE_MODES = ['career', 'endless', 'time', 'challenge'];
const ORDER_START = ['Order Placed', 'Confirmed', 'Packed', 'Received at Warehouse'];
const ORDER_FLOW = {
  load: ['Sorted', 'Loaded'], dispatch: ['Loaded', 'Out for Delivery'], deliver: ['Out for Delivery', 'Delivered'],
  fail: ['Out for Delivery', 'Failed Delivery'], cancel: [null, 'Cancelled'],
};
const NAMES = ['Mika', 'Dani', 'Lio', 'Sora', 'Ren', 'Hana', 'Ari', 'Ezra', 'Basil', 'Sage'];

export function store(db, now) {
  const { one, all, run } = db;
  const config = key => one('SELECT value FROM administration WHERE key=?', key)?.value;
  const configure = (key, value) => run('INSERT INTO administration VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', key, value);
  const goals = () => {
    const custom = new Map(all("SELECT key,value FROM administration WHERE key LIKE 'goal:%'").map(r => [r.key.slice(5), decode(r.value)]));
    return GOALS.map(g => ({ ...g, ...custom.get(g.id) }));
  };
  const profile = id => one('SELECT * FROM profiles WHERE user_id=?', id);
  const upgrades = id => Object.fromEntries(all('SELECT upgrade_id,level FROM player_upgrades WHERE user_id=?', id).map(x => [x.upgrade_id, x.level]));
  const employees = id => all('SELECT id,name,role,salary,skill,energy,xp,training,active FROM employees WHERE user_id=? ORDER BY rowid', id)
    .map(row => ({ ...row, avatar: '👷', speed: 8 - row.skill, accuracy: 100, active: Boolean(row.active) }));
  const catalog = () => ({
    lanes: LANES, challenges: CHALLENGES, levels: all('SELECT config FROM levels ORDER BY id').map(x => decode(x.config)),
    upgrades: UPGRADES.map(u => ({ ...u, base: one('SELECT price FROM upgrades WHERE id=?', u.id).price })),
    warehouses: WAREHOUSES, roles: ROLES,
  });
  const active = id => one("SELECT * FROM shifts WHERE user_id=? AND status IN ('playing','paused')", id);
  const latest = id => active(id) || one("SELECT * FROM shifts WHERE user_id=? AND status IN ('completed','failed') ORDER BY rowid DESC LIMIT 1", id);
  const summary = (id, since = 0) => one(`SELECT COALESCE(SUM(sorted),0) sorted, COALESCE(MAX(accuracy),0) accuracy,
    COALESCE(SUM(express),0) express, COALESCE(SUM(fragile),0) fragile, COALESCE(SUM(scans),0) scans,
    COALESCE(SUM(inspections),0) inspections, COALESCE(SUM(profit),0) profit, COALESCE(MAX(combo),0) combo,
    COALESCE(MAX(CASE WHEN status='completed' AND mode='career' THEN level ELSE 0 END),0) level,
    COALESCE(MAX(score),0) score, COUNT(*) shifts, SUM(CASE WHEN status='completed' AND accuracy=100 AND sorted>0 THEN 1 ELSE 0 END) perfect
    FROM shifts WHERE user_id=? AND settled=1 AND mode!='tutorial' AND updated>=?`, id, since);
  function objectives(id, p, stats) {
    const spans = { all: stats, day: summary(id, periodStart('day', now)), week: summary(id, periodStart('week', now)) };
    const claims = new Set(all('SELECT mission,period FROM claims WHERE user_id=?', id).map(x => `${x.mission}:${x.period}`));
    return goals().map(g => {
      const progress = g.metric === 'warehouse' ? p.warehouse + 1 : spans[g.period][g.metric] || 0;
      const periodKey = String(periodStart(g.period, now));
      const claimed = claims.has(`${g.id}:${periodKey}`);
      return { ...g, progress, claimed, periodKey, ready: !claimed && progress >= g.target };
    });
  }
  function state(user) {
    const p = profile(user.id);
    const row = latest(user.id);
    const stats = summary(user.id);
    const goals = objectives(user.id, p, stats);
    const progress = all('SELECT level,stars,score FROM level_progress WHERE user_id=? ORDER BY level', user.id);
    return {
      profile: { name: p.name, avatar: p.avatar, money: p.money, xp: p.xp, level: p.level, warehouse: p.warehouse,
        durability: p.durability, settings: { ...DEFAULT_SETTINGS, ...decode(p.settings) }, upgrades: upgrades(user.id),
        registered: Boolean(user.username), admin: user.role === 'admin', stats, progress },
      shift: row ? view(decode(row.body)) : null, catalog: catalog(), employees: employees(user.id),
      missions: goals.filter(g => g.period !== 'all'), achievements: goals.filter(g => g.period === 'all'),
      announcement: one("SELECT value FROM administration WHERE key='announcement'")?.value || '',
    };
  }
  function transactMoney(id, amount, kind, ref) {
    const change = run('UPDATE profiles SET money=money+? WHERE user_id=? AND money+?>=0', amount, id, amount);
    check(change.changes === 1, 'Not enough money.');
    run('INSERT INTO transactions(user_id,amount,kind,reference,created) VALUES (?,?,?,?,?)', id, amount, kind, ref, now);
  }
  function orderEvent(tracking, status, at = now) {
    run('UPDATE orders SET status=? WHERE tracking=?', status, tracking);
    run('INSERT OR IGNORE INTO order_events(tracking,status,at) VALUES (?,?,?)', tracking, status, at);
  }
  function syncOrders(id, s) {
    for (const parcel of [...s.packages, ...s.history]) {
      const { tracking, order, id: parcelId, spawned, scanned, outcome, lane } = parcel;
      const newOrder = run('INSERT OR IGNORE INTO orders(tracking,order_id,shift_id,user_id,parcel_id,status,data,created) VALUES (?,?,?,?,?,?,?,?)',
        tracking, order, s.id, id, parcelId, 'Received at Warehouse', encode(parcel), now - (s.elapsed - spawned));
      if (newOrder.changes) for (const status of ORDER_START) orderEvent(tracking, status, now - (s.elapsed - spawned));
      let { status } = one('SELECT status FROM orders WHERE tracking=?', tracking);
      if (scanned && status === 'Received at Warehouse') { orderEvent(tracking, 'Scanned'); status = 'Scanned'; }
      if (!outcome) continue;
      const inserted = run('INSERT OR IGNORE INTO sorting_history VALUES (?,?,?,?,?)', s.id, parcelId, lane ?? null, outcome, parcel.at);
      if (!inserted.changes || !['Received at Warehouse', 'Scanned'].includes(status)) continue;
      if (outcome === 'missed') orderEvent(tracking, 'Failed Delivery');
      else if (outcome === 'wrong') orderEvent(tracking, parcel.playerDamage ? 'Damaged' : 'Customer Complaint');
      else orderEvent(tracking, ({ 6: 'Returned', 7: 'Damaged', 8: 'Inspection' })[lane] || 'Sorted');
    }
    s.history = [];
  }
  function finalize(id, row, s) {
    const goalPeriods = new Set(objectives(id, profile(id), summary(id)).filter(g => g.ready).map(g => g.id));
    const { report: r } = s;
    const eligible = s.mode !== 'tutorial' && s.correct > 0;
    if (eligible) {
      const p = profile(id);
      transactMoney(id, Math.max(-p.money, r.profit), 'shift', s.id);
      run('UPDATE profiles SET xp=xp+?, durability=MAX(0,durability-?) WHERE user_id=?', r.xp,
        Math.max(0, Math.ceil((s.correct + s.wrong) / 4) - s.staffActions.filter(x => x.role === 'Technician').length), id);
      if (s.mode === 'career' && s.state === 'completed') {
        run('UPDATE profiles SET level=MAX(level,?) WHERE user_id=?', Math.min(50, s.level + 1), id);
        run(`INSERT INTO level_progress VALUES (?,?,?,?,?) ON CONFLICT(user_id,level) DO UPDATE SET
          stars=MAX(stars,excluded.stars),score=MAX(score,excluded.score),updated=excluded.updated`, id, s.level, r.stars, s.score, now);
      }
    }
    if (s.mode !== 'tutorial') {
      for (const staff of s.employees) {
        const done = s.staffActions.filter(x => x.id === staff.id).length;
        run('UPDATE employees SET energy=MAX(0,energy-?), xp=xp+? WHERE id=? AND user_id=?', done, 2 * done, staff.id, id);
      }
      const drivers = s.staffActions.filter(x => x.role === 'Driver').length;
      const driverOrders = all("SELECT tracking FROM orders WHERE shift_id=? AND status='Sorted' ORDER BY created LIMIT ?", s.id, drivers);
      for (const { tracking } of driverOrders) for (const status of ['Loaded', 'Out for Delivery', 'Delivered']) orderEvent(tracking, status);
    }
    for (const p of s.packages) {
      const order = one('SELECT status FROM orders WHERE tracking=?', p.tracking);
      if (['Received at Warehouse', 'Scanned'].includes(order?.status)) orderEvent(p.tracking, 'Cancelled');
    }
    s.packages = [];
    run(`UPDATE shifts SET status=?,updated=?,settled=1,score=?,accuracy=?,sorted=?,speed=?,combo=?,profit=?,level=?,express=?,fragile=?,scans=?,inspections=?
      WHERE id=? AND settled=0`, s.state, now, s.score, r.accuracy, s.correct, r.average, s.best, r.profit, s.level, s.express, s.fragile, s.scans, s.inspections, row.id);
    r.newGoals = objectives(id, profile(id), summary(id)).filter(g => g.ready && !goalPeriods.has(g.id)).map(g => g.name);
  }
  function writeShift(id, row, s) {
    syncOrders(id, s);
    if (s.report && !row.settled) finalize(id, row, s);
    run('UPDATE shifts SET status=?,body=?,updated=? WHERE id=?', s.state, encode(s), now, s.id);
  }
  function newShift(user, b) {
    const { mode, duration, challenge } = b;
    check(MODES.includes(mode), 'Unknown game mode.');
    const p = profile(user.id);
    const level = mode === 'career' ? b.level ?? p.level : 1;
    check(Number.isInteger(level) && level > 0 && level <= p.level, 'Complete earlier career levels first.');
    const previous = active(user.id);
    if (previous) {
      run("UPDATE shifts SET status='abandoned' WHERE id=?", previous.id);
      for (const { tracking } of all("SELECT tracking FROM orders WHERE shift_id=? AND status IN ('Received at Warehouse','Scanned')", previous.id)) orderEvent(tracking, 'Cancelled');
    }
    const config = decode(one('SELECT config FROM levels WHERE id=?', level).config);
    let s;
    try { s = start({ mode, level, now, duration, challenge, upgrades: upgrades(user.id), warehouse: p.warehouse, durability: p.durability, employees: employees(user.id).filter(e => e.active), config, forcedEvent: one("SELECT value FROM administration WHERE key='event'")?.value }); }
    catch (error) { throw new HttpError(400, error.message); }
    run('INSERT INTO shifts(id,user_id,mode,status,body,created,updated) VALUES (?,?,?,?,?,?,?)', s.id, user.id, mode, s.state, encode(s), now, now);
    syncOrders(user.id, s);
    return state(user);
  }
  function shiftAct(user, b) {
    const row = latest(user.id);
    check(row, 'Start a shift first.');
    check(['tick','pause','resume','scan','handle','sort','finish'].includes(b.type), 'Invalid action.');
    if (b.shiftId != null) check(b.shiftId === row.id, 'This shift is no longer active.');
    if (row.settled) return state(user);
    const s = decode(row.body);
    // A disconnected tab is treated as paused, not as a player mistake.
    if (s.state === 'playing' && now - s.clock > 15000) s.state = 'paused';
    let error;
    try { act(s, b, now); }
    catch (e) { error = e.message; }
    writeShift(user.id, row, s);
    return error ? { ...state(user), error } : state(user);
  }
  function setProfile(user, b) {
    const p = profile(user.id);
    const name = b.name === undefined ? p.name : typeof b.name === 'string' ? b.name.trim() : '';
    check(name.length >= 2 && name.length <= 30 && !/[\p{Cc}\p{Cf}]/u.test(name), 'Enter a display name of 2–30 characters.');
    const avatar = b.avatar ?? p.avatar;
    check(typeof avatar === 'string' && [...avatar].length >= 1 && [...avatar].length <= 8 && !/[\p{Cc}]/u.test(avatar), 'Invalid avatar.');
    const settings = { ...DEFAULT_SETTINGS, ...decode(p.settings) };
    if (b.settings != null) {
      check(typeof b.settings === 'object' && !Array.isArray(b.settings), 'Invalid settings.');
      for (const [key, value] of Object.entries(b.settings)) {
        check(Object.hasOwn(DEFAULT_SETTINGS, key), 'Unknown setting.');
        check(typeof DEFAULT_SETTINGS[key] === 'boolean' ? typeof value === 'boolean' : Number.isInteger(value) && value >= 0 && value <= 100, 'Invalid setting value.');
        settings[key] = value;
      }
    }
    run('UPDATE profiles SET name=?,avatar=?,settings=? WHERE user_id=?', name, avatar, encode(settings), user.id);
    return state(user);
  }
  function purchase(user, b) {
    const u = catalog().upgrades.find(u => u.id === b.id);
    check(u, 'That upgrade does not exist.');
    const current = upgrades(user.id)[u.id] || 0;
    check(current < u.max, 'This upgrade is already at its maximum.');
    const level = current + 1;
    transactMoney(user.id, -u.base * level, 'upgrade', `${u.id}:${level}`);
    run('INSERT INTO player_upgrades VALUES (?,?,?) ON CONFLICT(user_id,upgrade_id) DO UPDATE SET level=excluded.level', user.id, u.id, level);
    const row = active(user.id);
    if (row && row.mode !== 'tutorial') {
      const s = decode(row.body);
      s.upgrades[u.id] = level;
      if (u.id === 'lives' && s.lives != null && s.challenge !== 'survival') s.lives++;
      if (u.id === 'belts' && s.mode !== 'tutorial') s.belts = Math.min(3, s.belts + 1);
      if (u.id === 'time' && s.mode === 'career') s.duration += 5000;
      if (u.id === 'speed') for (const p of s.packages) if (p.ttl != null) p.ttl += 2000;
      if (u.id === 'autoScan') for (const p of s.packages) if (!p.scanned) { p.scanned = true; s.scans++; }
      if (u.id === 'inspection') for (const p of s.packages) if (p.unreadable && p.scanned && !p.damaged && !p.fragile) p.handled = true;
      writeShift(user.id, row, s);
    }
    return state(user);
  }
  function warehouse(user, b) {
    const p = profile(user.id);
    if (b.action === 'maintain') {
      check(p.durability < 100, 'The equipment is already in good condition.');
      transactMoney(user.id, -Math.ceil((100 - p.durability) * 1.5), 'maintenance', randomUUID());
      run('UPDATE profiles SET durability=100 WHERE user_id=?', user.id);
      const row = active(user.id);
      if (row) {
        const s = decode(row.body);
        s.durability = 100;
        writeShift(user.id, row, s);
      }
    } else {
      const next = WAREHOUSES[b.tier];
      check(next && b.tier === p.warehouse + 1, 'Expand to the next warehouse tier.');
      transactMoney(user.id, -next.price, 'warehouse', String(b.tier));
      run('UPDATE profiles SET warehouse=?,durability=100 WHERE user_id=?', b.tier, user.id);
      const row = active(user.id);
      if (row) {
        const s = decode(row.body);
        s.warehouse = b.tier;
        s.durability = 100;
        for (const p of s.packages) if (p.ttl != null) p.ttl += 450;
        writeShift(user.id, row, s);
      }
    }
    return state(user);
  }
  function employee(user, b) {
    const list = employees(user.id);
    // Staff changes apply between shifts so salary and energy cannot be bypassed.
    check(!active(user.id), 'Manage staff after finishing your current shift.');
    if (b.action === 'hire') {
      const role = ROLES.find(r => r.name === b.role);
      check(role, 'Choose a position.');
      check(list.length < WAREHOUSES[profile(user.id).warehouse].capacity, 'Expand the warehouse to hire more employees.');
      const id = randomUUID();
      transactMoney(user.id, -role.salary * 4, 'hire', id);
      const name = NAMES.find(n => !list.some(e => e.name === n));
      run('INSERT INTO employees(id,user_id,name,role,salary) VALUES (?,?,?,?,?)', id, user.id, name, role.name, role.salary);
    } else {
      const e = list.find(e => e.id === b.id);
      check(e, 'Employee not found.');
      if (b.action === 'dismiss') run('DELETE FROM employees WHERE id=?', e.id);
      else if (b.action === 'rest') run('UPDATE employees SET energy=10, active=0 WHERE id=?', e.id);
      else if (b.action === 'assign') {
        const role = b.role == null ? ROLES.find(r => r.name === e.role) : ROLES.find(r => r.name === b.role);
        check(role, 'Unknown role.');
        check(b.active === undefined || typeof b.active === 'boolean', 'Invalid assignment.');
        run('UPDATE employees SET role=?,salary=?,active=? WHERE id=?', role.name, role.salary + 3 * (e.skill - 1), b.active === false ? 0 : 1, e.id);
      } else if (b.action === 'train') {
        check(e.skill < 5, 'This employee is fully trained.');
        transactMoney(user.id, -25 * e.skill, 'training', randomUUID());
        run('UPDATE employees SET training=training+? WHERE id=?', 1 + (upgrades(user.id).training || 0), e.id);
      } else if (b.action === 'promote') {
        check(e.skill < 5 && e.training >= e.skill * 2, 'More training is needed for promotion.');
        run('UPDATE employees SET skill=skill+1,training=training-?,salary=salary+3 WHERE id=?', e.skill * 2, e.id);
      } else check(false, 'Unknown employee action.');
    }
    return state(user);
  }
  function claim(user, b) {
    const result = objectives(user.id, profile(user.id), summary(user.id)).find(g => g.id === b.id);
    check(result?.ready, 'This reward is not available.');
    run('INSERT INTO claims VALUES (?,?,?,?)', user.id, result.id, result.periodKey, now);
    transactMoney(user.id, result.reward, 'reward', `${result.id}:${result.periodKey}`);
    return state(user);
  }
  function orderResult(row) {
    const p = decode(row.data);
    return { tracking: row.tracking, orderId: row.order_id, status: row.status, created: row.created,
      customer: p.customer, category: p.category, city: p.city, address: p.address, weight: p.weight, size: p.size,
      history: all('SELECT status,at FROM order_events WHERE tracking=? ORDER BY id', row.tracking) };
  }
  function orders(user, query) {
    const q = (query.get('q') || '').slice(0, 100).toLowerCase();
    const status = (query.get('status') || '').slice(0, 50);
    const predicate = `WHERE user_id=? AND (?='' OR status=?) AND (?='' OR INSTR(LOWER(tracking||' '||order_id||' '||data),?)>0)`;
    const args = [user.id, status, status, q, q];
    const total = one(`SELECT COUNT(*) n FROM orders ${predicate}`, ...args).n;
    const pages = Math.max(1, Math.ceil(total / 12));
    const page = Math.max(1, Math.min(pages, Number.parseInt(query.get('page'), 10) || 1));
    const sort = query.get('sort');
    const order = sort === 'oldest' ? 'created ASC' : sort === 'status' ? 'status ASC, created DESC' : 'created DESC';
    const items = all(`SELECT * FROM orders ${predicate} ORDER BY ${order} LIMIT 12 OFFSET ?`, ...args, (page - 1) * 12).map(orderResult);
    return { total, pages, page, items };
  }
  function updateOrder(user, b) {
    check(typeof b.tracking === 'string' && Object.hasOwn(ORDER_FLOW, b.action), 'Invalid order action.');
    const row = one('SELECT * FROM orders WHERE user_id=? AND tracking=?', user.id, b.tracking);
    check(row, 'Order not found.', 404);
    const [prior, next] = ORDER_FLOW[b.action];
    check(prior ? row.status === prior : ['Sorted','Inspection','Loaded'].includes(row.status), 'This order cannot transition to that status.');
    if (b.action === 'load' || b.action === 'dispatch') {
      const capacity = WAREHOUSES[profile(user.id).warehouse].capacity;
      const levels = upgrades(user.id);
      const count = one('SELECT COUNT(*) n FROM orders WHERE user_id=? AND status=?', user.id, next).n;
      const max = b.action === 'load' ? capacity + (levels.docks || 0) : 2 * (capacity + (levels.trucks || 0));
      check(count < max, `No ${b.action === 'load' ? 'loading dock' : 'truck'} capacity available.`);
    }
    orderEvent(row.tracking, next);
    return { order: orderResult({ ...row, status: next }) };
  }
  function leaderboard(query, user) {
    const mode = query.get('mode') || 'career';
    const metric = query.get('metric') || 'score';
    const period = query.get('period') || 'all';
    check(SCORE_MODES.includes(mode) && ['score','accuracy','sorted','speed','combo','profit','level'].includes(metric)
      && ['day','week','month','all'].includes(period), 'Invalid leaderboard filter.');
    const order = metric === 'speed' ? 'ASC' : 'DESC';
    const aggregate = metric === 'speed' ? 'MIN' : 'MAX';
    const extra = metric === 'speed' ? ' AND s.speed>0' : metric === 'level' ? " AND s.status='completed' AND s.mode='career'" : '';
    const ranks = all(`WITH scores AS (SELECT u.id,p.name,p.avatar,${aggregate}(s.${metric}) value FROM shifts s
      JOIN users u ON u.id=s.user_id JOIN profiles p ON p.user_id=u.id
      WHERE s.mode=? AND s.settled=1 AND s.hidden=0 AND s.updated>=? AND s.sorted>0 AND u.username IS NOT NULL AND u.active=1${extra}
      GROUP BY u.id), ranks AS (SELECT ROW_NUMBER() OVER (ORDER BY value ${order},name,id) AS rank,* FROM scores)
      SELECT * FROM ranks WHERE rank<=50 OR id=? ORDER BY rank`, mode, periodStart(period, now), user.id);
    const personal = ranks.find(r => r.id === user.id);
    return { entries: ranks.filter(r => r.rank <= 50).map(({ rank,name,avatar,value }) => ({ rank,name,avatar,value })), personal: personal?.rank ?? null };
  }
  function admin(user, b) {
    check(user.role === 'admin', 'Administrator access required.', 403);
    if (b) {
      const { action, id, text } = b;
      if (['suspend','restore'].includes(action)) {
        check(typeof id === 'string' && id !== user.id && one("SELECT id FROM users WHERE id=? AND username IS NOT NULL AND role='player'", id), 'Player not found.');
        run('UPDATE users SET active=? WHERE id=?', action === 'restore' ? 1 : 0, id);
        if (action === 'suspend') run('DELETE FROM sessions WHERE user_id=?', id);
      } else if (action === 'announce') {
        check(typeof text === 'string' && text.length <= 500, 'Enter an announcement up to 500 characters.');
        configure('announcement', text.trim());
      } else if (action === 'price') {
        check(typeof id === 'string' && UPGRADES.some(u => u.id === id) && Number.isInteger(b.price) && b.price >= 1 && b.price <= 100000, 'Invalid price.');
        run('UPDATE upgrades SET price=? WHERE id=?', b.price, id);
      } else if (action === 'moderate') {
        check(typeof id === 'string' && typeof b.hidden === 'boolean' && one('SELECT id FROM shifts WHERE id=? AND settled=1', id), 'Invalid ranking result.');
        run('UPDATE shifts SET hidden=? WHERE id=?', +b.hidden, id);
      } else if (action === 'level') {
        check(Number.isInteger(id) && id >= 1 && id <= 50, 'Invalid level.');
        const level = decode(one('SELECT config FROM levels WHERE id=?', id).config);
        for (const [key, min, max] of [['duration',30000,300000], ['interval',900,6000], ['quota',1,150], ['accuracy',50,100], ['money',0,10000], ['xp',0,5000]]) if (b[key] != null) {
          check(Number.isInteger(b[key]) && b[key] >= min && b[key] <= max, `Invalid ${key}.`);
          level[key] = b[key];
        }
        if (b.objective != null) {
          check(typeof b.objective === 'string' && b.objective.trim().length >= 2 && b.objective.trim().length <= 80, 'Invalid objective.');
          level.objective = b.objective.trim();
        }
        check(level.quota <= 1 + Math.floor((level.duration - 2000) / (level.interval * 1.4)), 'This quota would exceed the available arrival slots.');
        run('UPDATE levels SET config=? WHERE id=?', encode(level), id);
      } else if (action === 'goal') {
        const prior = goals().find(g => g.id === id);
        check(prior, 'Invalid mission or achievement.');
        const { name = prior.name, description = prior.description, target = prior.target, reward = prior.reward } = b;
        const max = ({ accuracy: 100, perfect: 100, warehouse: 5, level: 50 })[prior.metric] || 10000000;
        check(Number.isInteger(target) && target >= 1 && target <= max && Number.isInteger(reward) && reward >= 1 && reward <= 10000, 'Invalid target or reward.');
        check(typeof name === 'string' && name.trim().length >= 2 && name.length <= 80 && typeof description === 'string' && description.trim().length >= 2 && description.length <= 200, 'Invalid goal wording.');
        configure(`goal:${id}`, encode({ name: name.trim(), description: description.trim(), target, reward }));
      } else if (action === 'event') {
        check(b.name === '' || EVENTS.includes(b.name), 'Invalid event.');
        configure('event', b.name);
      } else check(false, 'Unknown admin action.');
      run('INSERT INTO admin_logs(admin_id,action,at) VALUES (?,?,?)', user.id, `${action}${id ? ` ${id}` : ''}`, now);
    }
    return {
      players: all('SELECT u.id,p.name,u.active,p.level,p.xp FROM users u JOIN profiles p ON u.id=p.user_id WHERE u.username IS NOT NULL ORDER BY u.created DESC LIMIT 100'),
      logs: all('SELECT action,at FROM admin_logs ORDER BY id DESC LIMIT 100'),
      announcement: one("SELECT value FROM administration WHERE key='announcement'")?.value || '',
      stats: { players: one('SELECT COUNT(*) n FROM users WHERE username IS NOT NULL').n,
        shifts: one('SELECT COUNT(*) n FROM shifts WHERE settled=1').n,
        orders: one('SELECT COUNT(*) n FROM orders').n },
      rankings: all('SELECT id,mode,score,hidden FROM shifts WHERE settled=1 ORDER BY updated DESC LIMIT 50'),
      upgrades: catalog().upgrades, levels: catalog().levels, goals: goals(), events: EVENTS, event: config('event') || '',
    };
  }
  return { state, newShift, shiftAct, setProfile, purchase, warehouse, employee, claim, orders, updateOrder, leaderboard, admin };
}
