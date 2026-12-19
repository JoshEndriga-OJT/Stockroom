CREATE TABLE users (
  id TEXT PRIMARY KEY, username TEXT COLLATE NOCASE UNIQUE, email TEXT COLLATE NOCASE UNIQUE,
  password_hash TEXT, recovery_hash TEXT, role TEXT NOT NULL DEFAULT 'player' CHECK(role IN ('player','admin')),
  active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)), created INTEGER NOT NULL
) STRICT;
CREATE TABLE profiles (
  user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  name TEXT NOT NULL DEFAULT 'Guest Operator', avatar TEXT NOT NULL DEFAULT '📦',
  money INTEGER NOT NULL DEFAULT 500 CHECK(money >= 0), xp INTEGER NOT NULL DEFAULT 0 CHECK(xp >= 0),
  level INTEGER NOT NULL DEFAULT 1 CHECK(level BETWEEN 1 AND 50), warehouse INTEGER NOT NULL DEFAULT 0 CHECK(warehouse BETWEEN 0 AND 4),
  durability INTEGER NOT NULL DEFAULT 100 CHECK(durability BETWEEN 0 AND 100),
  settings TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(settings))
) STRICT;
CREATE TABLE sessions (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires INTEGER NOT NULL
) STRICT;
CREATE INDEX sessions_user ON sessions(user_id);
CREATE INDEX sessions_expires ON sessions(expires);
CREATE TABLE levels (
  id INTEGER PRIMARY KEY CHECK(id BETWEEN 1 AND 50), config TEXT NOT NULL CHECK(json_valid(config))
) STRICT;
CREATE TABLE shifts (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  mode TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('playing','paused','completed','failed','abandoned')),
  body TEXT NOT NULL CHECK(json_valid(body)), created INTEGER NOT NULL, updated INTEGER NOT NULL,
  settled INTEGER NOT NULL DEFAULT 0 CHECK(settled IN (0,1)), hidden INTEGER NOT NULL DEFAULT 0 CHECK(hidden IN (0,1)),
  score INTEGER NOT NULL DEFAULT 0, accuracy REAL NOT NULL DEFAULT 0, sorted INTEGER NOT NULL DEFAULT 0,
  speed REAL NOT NULL DEFAULT 0, combo INTEGER NOT NULL DEFAULT 0, profit INTEGER NOT NULL DEFAULT 0,
  level INTEGER NOT NULL DEFAULT 0, express INTEGER NOT NULL DEFAULT 0, fragile INTEGER NOT NULL DEFAULT 0,
  scans INTEGER NOT NULL DEFAULT 0, inspections INTEGER NOT NULL DEFAULT 0
) STRICT;
CREATE INDEX shifts_user_recent ON shifts(user_id,updated DESC);
CREATE INDEX shifts_rank ON shifts(mode,settled,hidden,updated);
CREATE UNIQUE INDEX one_live_shift ON shifts(user_id) WHERE status IN ('playing','paused');
CREATE TABLE level_progress (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, level INTEGER NOT NULL REFERENCES levels(id),
  stars INTEGER NOT NULL CHECK(stars BETWEEN 1 AND 3), score INTEGER NOT NULL, updated INTEGER NOT NULL,
  PRIMARY KEY(user_id,level)
) STRICT;
CREATE TABLE orders (
  tracking TEXT PRIMARY KEY, order_id TEXT NOT NULL UNIQUE, shift_id TEXT NOT NULL REFERENCES shifts(id) ON DELETE CASCADE,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, parcel_id INTEGER NOT NULL,
  status TEXT NOT NULL, data TEXT NOT NULL CHECK(json_valid(data)), created INTEGER NOT NULL,
  UNIQUE(shift_id,parcel_id)
) STRICT;
CREATE INDEX orders_user_status ON orders(user_id,status,created DESC);
CREATE TABLE order_events (
  id INTEGER PRIMARY KEY, tracking TEXT NOT NULL REFERENCES orders(tracking) ON DELETE CASCADE,
  status TEXT NOT NULL, at INTEGER NOT NULL, UNIQUE(tracking,status)
) STRICT;
CREATE TABLE sorting_history (
  shift_id TEXT NOT NULL REFERENCES shifts(id) ON DELETE CASCADE, parcel_id INTEGER NOT NULL,
  lane INTEGER CHECK(lane BETWEEN 1 AND 8), outcome TEXT NOT NULL CHECK(outcome IN ('correct','wrong','missed')), elapsed INTEGER NOT NULL,
  PRIMARY KEY(shift_id,parcel_id)
) STRICT;
CREATE TABLE upgrades (
  id TEXT PRIMARY KEY, price INTEGER NOT NULL CHECK(price > 0)
) STRICT;
CREATE TABLE player_upgrades (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, upgrade_id TEXT NOT NULL REFERENCES upgrades(id),
  level INTEGER NOT NULL CHECK(level > 0), PRIMARY KEY(user_id,upgrade_id)
) STRICT;
CREATE TABLE employees (
  id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, name TEXT NOT NULL, role TEXT NOT NULL,
  salary INTEGER NOT NULL CHECK(salary > 0), skill INTEGER NOT NULL DEFAULT 1 CHECK(skill BETWEEN 1 AND 5),
  energy INTEGER NOT NULL DEFAULT 10 CHECK(energy BETWEEN 0 AND 10), xp INTEGER NOT NULL DEFAULT 0 CHECK(xp >= 0),
  training INTEGER NOT NULL DEFAULT 0 CHECK(training >= 0), active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1))
) STRICT;
CREATE INDEX employees_user ON employees(user_id);
CREATE TABLE transactions (
  id INTEGER PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  amount INTEGER NOT NULL, kind TEXT NOT NULL, reference TEXT NOT NULL, created INTEGER NOT NULL,
  UNIQUE(user_id,kind,reference)
) STRICT;
CREATE TABLE claims (
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, mission TEXT NOT NULL, period TEXT NOT NULL, claimed INTEGER NOT NULL,
  PRIMARY KEY(user_id,mission,period)
) STRICT;
CREATE TABLE administration (
  key TEXT PRIMARY KEY, value TEXT NOT NULL
) STRICT;
CREATE TABLE admin_logs (
  id INTEGER PRIMARY KEY, admin_id TEXT NOT NULL REFERENCES users(id), action TEXT NOT NULL, at INTEGER NOT NULL
) STRICT;
