import { createServer } from 'node:http';
import { createHash, randomBytes, randomUUID, scrypt, timingSafeEqual } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';
import { openDatabase } from './db.mjs';
import { check, HttpError, store } from './store.mjs';

const DAY = 86400000;
const COOKIE = 'parcel_rush_session';
const MATERIAL = /^[a-f0-9]{64}$/;
const USERNAME = /^[a-zA-Z0-9_-]{3,24}$/;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const scryptAsync = promisify(scrypt);
const hash = token => createHash('sha256').update(token).digest('hex');
const nonce = (bytes = 32) => randomBytes(bytes).toString('hex');
const dummyHash = `${'0'.repeat(32)}:${'0'.repeat(128)}`;
const root = new URL('./public/', import.meta.url);
const MIME = { html: 'text/html; charset=utf-8', css: 'text/css; charset=utf-8', js: 'text/javascript; charset=utf-8', mjs: 'text/javascript; charset=utf-8', svg: 'image/svg+xml', png: 'image/png', webp: 'image/webp', ico: 'image/x-icon', woff2: 'font/woff2', mp3: 'audio/mpeg', wav: 'audio/wav', ogg: 'audio/ogg' };
const CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'";
const validPassword = p => typeof p === 'string' && p.length >= 10 && Buffer.byteLength(p) <= 160;

async function passwordHash(password, salt = nonce(16)) {
  const key = await scryptAsync(password, salt, 64, { N: 32768, r: 8, p: 1, maxmem: 64 * 1024 * 1024 });
  return `${salt}:${key.toString('hex')}`;
}
async function verify(password, stored) {
  const expected = stored || dummyHash;
  const actual = await passwordHash(password, expected.split(':')[0]);
  return timingSafeEqual(Buffer.from(actual), Buffer.from(expected));
}

async function payload(req) {
  check(/^application\/json(?:\s*;|$)/i.test(req.headers['content-type'] || ''), 'Expected a JSON request.', 415);
  check(!req.headers['content-length'] || Number(req.headers['content-length']) <= 8192, 'Request is too large.', 413);
  let size = 0;
  const data = [];
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    size += chunk.length;
    if (size > 8192) { req.resume(); throw new HttpError(413, 'Request is too large.'); }
    data.push(chunk);
  }
  let value;
  try { value = JSON.parse(Buffer.concat(data)); } catch { throw new HttpError(400, 'Invalid JSON request.'); }
  check(value && typeof value === 'object' && !Array.isArray(value), 'Expected a JSON object.');
  return value;
}

export function createApp({ filename = ':memory:', clock = Date.now, origin, secure = origin?.startsWith('https://') ?? false } = {}) {
  const db = openDatabase(filename);
  const limits = new Map();
  let lastCleanup = 0;
  function rate(key, maximum, window, now) {
    if (now - lastCleanup > 60000 || limits.size > 20000) {
      for (const [k, v] of limits) if (v.until <= now) limits.delete(k);
      lastCleanup = now;
    }
    const r = limits.get(key);
    if (!r || r.until <= now) {
      check(limits.size < 30000, 'Server busy. Retry shortly.', 429);
      limits.set(key, { count: 1, until: now + window });
    } else check(++r.count <= maximum, 'Too many requests. Try again shortly.', 429);
  }
  const userByName = name => db.one('SELECT * FROM users WHERE username=?', name);
  const byId = id => db.one('SELECT * FROM users WHERE id=?', id);
  const newGuest = now => {
    const id = randomUUID();
    db.run('INSERT INTO users(id,created) VALUES (?,?)', id, now);
    db.run('INSERT INTO profiles(user_id) VALUES (?)', id);
    return byId(id);
  };
  function session(req, now) {
    const token = req.headers.cookie?.split(';').map(s => s.trim()).find(s => s.startsWith(`${COOKIE}=`))?.slice(COOKIE.length + 1);
    const key = token && MATERIAL.test(token) ? hash(token) : '';
    const user = key && db.one('SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires>? AND u.active=1', key, now);
    return { user, key };
  }
  function reissue(res, user, key, now) {
    if (key) db.run('DELETE FROM sessions WHERE token_hash=?', key);
    db.run('DELETE FROM sessions WHERE expires<=?', now);
    const newToken = nonce();
    db.run('INSERT INTO sessions VALUES (?,?,?)', hash(newToken), user.id, now + 30 * DAY);
    res.setHeader('Set-Cookie', `${COOKIE}=${newToken}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${30 * DAY / 1000}${secure ? '; Secure' : ''}`);
  }
  function respond(res, value, code = 200) {
    res.writeHead(code, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' });
    res.end(JSON.stringify(value));
  }
  async function authMutate(route, b, req, res, now, api, ip) {
    rate(`auth:${ip}`, 16, 600000, now);
    const username = typeof b.username === 'string' ? b.username.trim() : '';
    check(USERNAME.test(username), 'Use a username of 3–24 letters, digits, dashes or underscores.');
    check(validPassword(b.password), 'Password must be at least 10 characters and at most 160 bytes.');
    if (route === 'register') {
      const email = typeof b.email === 'string' ? b.email.trim() : '';
      check(email.length <= 150 && EMAIL.test(email), 'Enter a valid email address.');
      const recoveryCode = nonce(16);
      const stored = await passwordHash(b.password);
      return db.transaction(() => {
        const { user, key } = session(req, now);
        check(user && !user.username, 'Sign out before creating another account.', 409);
        check(!userByName(username) && !db.one('SELECT id FROM users WHERE email=?', email), 'Username or email already in use.', 409);
        db.run('UPDATE users SET username=?,email=?,password_hash=?,recovery_hash=? WHERE id=?', username, email, stored, hash(recoveryCode), user.id);
        db.run("UPDATE profiles SET name=? WHERE user_id=? AND name='Guest Operator'", username, user.id);
        reissue(res, user, key, now);
        return { ...api.state(byId(user.id)), recoveryCode };
      });
    }
    const user = userByName(username);
    if (route === 'login') {
      const ok = await verify(b.password, user?.password_hash);
      check(ok && user?.active, 'Incorrect username or password.', 401);
      return db.transaction(() => {
        const fresh = byId(user.id);
        check(fresh.active && fresh.password_hash === user.password_hash, 'Incorrect username or password.', 401);
        reissue(res, fresh, session(req, now).key, now);
        return api.state(fresh);
      });
    }
    const code = typeof b.code === 'string' && /^[a-f0-9]{32}$/i.test(b.code.trim()) ? b.code.trim().toLowerCase() : 'invalid';
    const match = timingSafeEqual(Buffer.from(hash(code)), Buffer.from(user?.recovery_hash || '0'.repeat(64)));
    check(match && user?.active, 'Incorrect username or recovery code.', 401);
    const stored = await passwordHash(b.password);
    const recoveryCode = nonce(16);
    return db.transaction(() => {
      const fresh = byId(user.id);
      check(fresh.active && fresh.recovery_hash === user.recovery_hash, 'Incorrect username or recovery code.', 401);
      db.run('UPDATE users SET password_hash=?,recovery_hash=? WHERE id=?', stored, hash(recoveryCode), fresh.id);
      db.run('DELETE FROM sessions WHERE user_id=?', fresh.id);
      reissue(res, fresh, session(req, now).key, now);
      return { ...api.state(fresh), recoveryCode };
    });
  }
  const server = createServer({ requestTimeout: 15000, headersTimeout: 10000 }, async (req, res) => {
    res.setHeader('x-content-type-options', 'nosniff');
    res.setHeader('referrer-policy', 'no-referrer');
    res.setHeader('content-security-policy', CSP);
    res.setHeader('permissions-policy', 'camera=(), microphone=(), geolocation=()');
    if (secure) res.setHeader('strict-transport-security', 'max-age=31536000');
    try {
      const host = req.headers.host;
      check(typeof host === 'string' && /^[a-z0-9.:\[\]-]+$/i.test(host), 'Invalid host.');
      const requestOrigin = origin || `http://${host}`;
      if (origin) check(host === new URL(origin).host, 'Invalid host.', 403);
      const url = new URL(req.url, requestOrigin);
      check(url.origin === requestOrigin, 'Invalid request URL.');
      if (!url.pathname.startsWith('/api/')) {
        check(['GET', 'HEAD'].includes(req.method), 'Method not allowed.', 405);
        const asset = url.pathname === '/' ? 'index.html' : url.pathname.slice(1);
        const extension = asset.split('.').at(-1);
        check(/^(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_.-]+$/.test(asset) && !asset.startsWith('.') && Object.hasOwn(MIME, extension), 'Not found.', 404);
        let content;
        try { content = await readFile(new URL(asset, root)); }
        catch (error) { if (error.code === 'ENOENT' || error.code === 'EISDIR') throw new HttpError(404, 'Not found.'); throw error; }
        res.writeHead(200, { 'content-type': MIME[extension], 'cache-control': 'no-cache' });
        res.end(req.method === 'HEAD' ? undefined : content);
        return;
      }
      const now = clock();
      const { user, key } = session(req, now);
      const route = url.pathname.slice(5);
      const ip = req.socket.remoteAddress;
      rate(`api:${user?.id || ip}`, 250, 60000, now);
      const api = store(db, now);
      if (req.method === 'GET') {
        if (route === 'state' && !user) {
          rate(`guest:${ip}`, 40, 600000, now);
          return respond(res, db.transaction(() => {
            const guest = newGuest(now);
            reissue(res, guest, key, now);
            return api.state(guest);
          }));
        }
        check(user, 'Open the game first.', 401);
        if (route === 'state') return respond(res, api.state(user));
        if (route === 'orders') return respond(res, api.orders(user, url.searchParams));
        if (route === 'leaderboard') return respond(res, api.leaderboard(url.searchParams, user));
        if (route === 'admin') return respond(res, api.admin(user));
        throw new HttpError(404, 'Unknown API endpoint.');
      }
      check(req.method === 'POST', 'Method not allowed.', 405);
      check(req.headers.origin === requestOrigin && !['cross-site','same-site'].includes(req.headers['sec-fetch-site']), 'Origin is not permitted.', 403);
      const b = await payload(req);
      if (['register','login','recover'].includes(route)) return respond(res, await authMutate(route, b, req, res, now, api, ip));
      check(user, 'Open the game first.', 401);
      const result = db.transaction(() => {
        check(session(req, now).user, 'Session expired. Reload the game.', 401);
        if (route === 'logout') {
          const guest = newGuest(now);
          reissue(res, guest, key, now);
          return api.state(guest);
        }
        const handlers = { start: api.newShift, act: api.shiftAct, profile: api.setProfile, purchase: api.purchase, warehouse: api.warehouse,
          employee: api.employee, claim: api.claim, order: api.updateOrder, admin: api.admin };
        check(Object.hasOwn(handlers, route), 'Unknown API endpoint.', 404);
        return handlers[route](user, b);
      });
      return respond(res, result, result.error ? 400 : 200);
    } catch (error) {
      if (!(error instanceof HttpError)) console.error(error);
      if (!res.headersSent && !res.destroyed) respond(res, { error: error instanceof HttpError ? error.message : 'The warehouse server could not finish the request.' }, error.status || 500);
    }
  });
  server.once('close', () => db.close());
  return server;
}

if (resolve(process.argv[1] || '.') === fileURLToPath(import.meta.url)) {
  const filename = process.env.PARCEL_DB || fileURLToPath(new URL('./data/parcel-rush.sqlite', import.meta.url));
  const origin = process.env.PARCEL_ORIGIN || undefined;
  const production = process.env.NODE_ENV === 'production';
  if (production && !origin?.startsWith('https://')) throw new Error('Set PARCEL_ORIGIN to the public HTTPS origin in production.');
  const host = process.env.HOST || '127.0.0.1';
  const port = Number(process.env.PORT || 4300);
  createApp({ filename, origin }).listen(port, host, () => console.log(`Fulfillment Flow listening at ${origin || `http://${host}:${port}`}`));
}
