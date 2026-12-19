import { existsSync } from 'node:fs';
import { resolve } from 'node:path';
import { DatabaseSync, backup } from 'node:sqlite';
import { fileURLToPath } from 'node:url';
import { openDatabase } from '../db.mjs';

const target = resolve(process.env.PARCEL_DB || fileURLToPath(new URL('../data/parcel-rush.sqlite', import.meta.url)));
const [cmd, arg] = process.argv.slice(2);

function doNotOverwrite(path) {
  if ([path, `${path}-wal`, `${path}-shm`].some(existsSync)) throw new Error('Destination (or a SQLite sidecar) exists. Choose a fresh path.');
}
function verify(db) {
  const result = db.prepare('PRAGMA integrity_check').all();
  if (result.length !== 1 || result[0].integrity_check !== 'ok') throw new Error('SQLite integrity check failed.');
  if (!db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'").get()) throw new Error('Not a Parcel Rush database.');
}
async function copy(source, destination) {
  doNotOverwrite(destination);
  const db = new DatabaseSync(source, { readOnly: true });
  try { verify(db); await backup(db, destination); }
  finally { db.close(); }
  const result = new DatabaseSync(destination, { readOnly: true });
  try { verify(result); } finally { result.close(); }
  console.log(`Verified database copy: ${destination}`);
}

try {
  if (cmd === 'backup' && arg) await copy(target, resolve(arg));
  else if (cmd === 'restore' && arg) await copy(resolve(arg), target);
  else if (cmd === 'init') {
    openDatabase(target).close();
    console.log(`Migrated and seeded: ${target}`);
  } else if ((cmd === 'promote' || cmd === 'demote') && arg) {
    if (!existsSync(target)) throw new Error('Start the game and register the account first.');
    const db = openDatabase(target);
    try {
      db.transaction(() => {
        const user = db.one('SELECT id FROM users WHERE username=? AND active=1', arg);
        if (!user) throw new Error('Active registered account not found.');
        db.run('UPDATE users SET role=? WHERE id=?', cmd === 'promote' ? 'admin' : 'player', user.id);
        db.run('INSERT INTO admin_logs(admin_id,action,at) VALUES (?,?,?)', user.id, `console:${cmd}`, Date.now());
        console.log(`Updated role for ${arg}.`);
      });
    } finally { db.close(); }
  } else throw new Error('Usage: npm run db -- init | promote USERNAME | demote USERNAME | backup DESTINATION | restore BACKUP');
} catch (error) { console.error(error.message); process.exitCode = 1; }
