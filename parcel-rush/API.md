# HTTP API

JSON endpoints are rooted at `/api`. First `GET /api/state` creates a guest session if needed. Keep the same `parcel_rush_session` HttpOnly cookie. Mutations require `Content-Type: application/json` and the exact same `Origin` as the site; send `{}` for empty POST bodies. Same-origin browser `fetch` automatically includes the cookie and Origin header. Failures return an HTTP error status and `{ "error": "…" }`. A rejected gameplay action may include current state so the client can reconcile its display.

| Method | Path | Request fields / query | Result |
|---|---|---|---|
| GET | `/state` | — | Profile, current/latest shift, levels, upgrade catalog, employees, missions/achievements, announcement |
| POST | `/start` | `mode`: career, endless, time, challenge, relaxed, tutorial; optional `level`, `duration` (60/120/300), `challenge` | Full state. Starting a new shift abandons the previous active shift. |
| POST | `/act` | `type`: tick, scan, handle, sort, pause, resume, finish; optional `shiftId`; `id` for parcel actions and `lane` for sorting | Full state. `finish` applies to Relaxed. Server tracks time, validates lanes, and does not accept submitted scores. |
| POST | `/profile` | Any of `name`, `avatar`, `settings` (`music`, `sfx`, `ambient`, `muted`, `reducedMotion`) | Updated state |
| POST | `/register` | `username`, `email`, `password` | Preserves guest progress and returns state with `recoveryCode` |
| POST | `/login` | `username`, `password` | State for registered profile |
| POST | `/logout` | — | Fresh guest state |
| POST | `/recover` | `username`, `code`, `password` | Updated state plus the replacement `recoveryCode` |
| GET | `/orders` | `q`, `status`, `sort` (`oldest`, `status`, default newest), `page` | `{ items, total, page, pages }`; 12 items per page with order histories |
| POST | `/order` | `tracking`, `action`: load, dispatch, deliver, fail, cancel | Updated order |
| POST | `/purchase` | Upgrade `id` | Updated state; balance check and purchase are atomic |
| POST | `/warehouse` | `tier` (next tier, 0-based), or `action: maintain` | Updated state |
| POST | `/employee` | `action`: hire, train, rest, promote, assign, dismiss; `id` unless hiring; `role` for hiring; optional `role` and `active` when assigning | Updated state |
| POST | `/claim` | Mission/achievement `id` | Updated state; cannot be claimed twice in the same period |
| GET | `/leaderboard` | `mode`: career, endless, time, challenge; `period`: day, week, month, all; `metric`: score, accuracy, sorted, speed, combo, profit, level | `{ entries, personal }`, where `personal` is a rank or null |
| GET | `/admin` | — | Admin-only players, logs, announcement, analytics, ranking entries, upgrades |
| POST | `/admin` | `action`: suspend/restore (`id`), announce (`text`), price (`id`, `price`), moderate (`id` = shift ID, `hidden`), level (`id` plus optional `duration`, `interval`, `quota`, `accuracy`, `money`, `xp`, `objective`), goal (`id` plus optional `name`, `description`, `target`, `reward`), event (`name`, empty to clear override) | Admin-only mutation and refreshed dashboard; difficulty timings are in milliseconds |

Only a scanner-verified parcel exposes its game label in the active shift view. Roles and user balances are read from the database at request time. The API is designed for a single-instance deployment; request rate counters are kept in process memory. The local SQLite migration and seed scripts live in `migrations/`, `db.mjs`, `game.mjs`, and `economy.mjs`.
