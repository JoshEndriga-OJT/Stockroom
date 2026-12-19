import { mkdirSync, readFileSync, readdirSync } from 'node:fs';
import { dirname } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { UPGRADES } from './economy.mjs';
import { levelFor } from './game.mjs';

export const encode = JSON.stringify;
export const decode = JSON.parse;

export function openDatabase(filename) {
  if (filename !== ':memory:') mkdirSync(dirname(filename), { recursive: true });
  const db = new DatabaseSync(filename);
  db.exec('PRAGMA foreign_keys = ON; PRAGMA busy_timeout = 5000; PRAGMA journal_mode = WAL;');
  const transaction = fn => {
    db.exec('BEGIN IMMEDIATE');
    try { const result = fn(); db.exec('COMMIT'); return result; }
    catch (error) { db.exec('ROLLBACK'); throw error; }
  };
  const migrations = new URL('./migrations/', import.meta.url);
  transaction(() => {
    db.exec('CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY) STRICT');
    for (const filename of readdirSync(migrations).filter(name => /^\d+\.sql$/.test(name)).sort()) {
      if (db.prepare('SELECT 1 FROM schema_migrations WHERE version = ?').get(filename)) continue;
      db.exec(readFileSync(new URL(filename, migrations), 'utf8'));
      db.prepare('INSERT INTO schema_migrations VALUES (?)').run(filename);
    }
    const level = db.prepare('INSERT OR IGNORE INTO levels VALUES (?,?)');
    for (let i = 1; i <= 50; i++) level.run(i, encode(levelFor(i)));
    const upgrade = db.prepare('INSERT OR IGNORE INTO upgrades VALUES (?,?)');
    for (const u of UPGRADES) upgrade.run(u.id, u.base);
  });
  return {
    close: () => db.close(), transaction,
    one: (sql, ...args) => db.prepare(sql).get(...args),
    all: (sql, ...args) => db.prepare(sql).all(...args),
    run: (sql, ...args) => db.prepare(sql).run(...args),
  };
}
