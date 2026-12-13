import Database from 'better-sqlite3';
import { resolve, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const root = dirname(fileURLToPath(import.meta.url));
const require = createRequire(resolve(root, 'repo/package.json'));
const BetterSqlite = require('better-sqlite3');
const dbPath = resolve(root, 'repo/data/app.sqlite');
const db = new BetterSqlite(dbPath);
const row = db.prepare("SELECT key, value FROM settings WHERE key = 'state.scanLock'").get();
console.log('before', row);
const info = db.prepare("DELETE FROM settings WHERE key = 'state.scanLock'").run();
console.log('deleted', info.changes);
db.close();
