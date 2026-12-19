# Fulfillment Flow — Warehouse Simulator

Sort fictional e-commerce orders, earn virtual Philippine pesos, and build up a warehouse operation. This standalone game does not use or modify the Stockroom inventory application next to it.

## Start playing

Install **Node.js 24 or newer**, then run from this directory:

```sh
npm ci
npm start
```

Open **http://127.0.0.1:4300**. No account is required. The database and first-run catalog are created automatically. To initialize the database without starting the game, run `npm run db -- init`. Run `npm test` for the engine and HTTP integration checks.

For live browser QA, run `python test/browser_acceptance.py` with Playwright installed (`python -m pip install playwright`, `python -m playwright install chromium`). Use a disposable database: the test creates fictional accounts and orders. Override the target with `PARCEL_TEST_URL`. To also verify the admin UI, set `PARCEL_TEST_ADMIN_DB` to the same disposable SQLite file used by the test server.

## Player guide

1. Choose **Train first** to follow Coach Ria through three untimed practice parcels. Use the button shown for each step and follow the glowing bin. A wrong bin lets you try again without losing points. The game selects **Career** for your next shift once you finish training.
2. Select a parcel and scan it with the scanner button or **Space**. Wait for the destination and handling information. File a damage report, manually inspect a failed label, or secure a fragile parcel when instructed.
3. Route with a lane button, drag the parcel onto a lane, or press **1–8**. The order of precedence is **damage → return → unreadable barcode → express → geographic destination**. The first four lanes are Metro Manila, the rest of Luzon, Visayas, and Mindanao. Fragility changes handling, not destination.
4. Use **P** to pause, **Esc** to open the game menu and **M** to mute. On a touchscreen, tap a parcel and a lane or drag the parcel directly. The same order rules apply in every mode.
5. Finish shifts to settle earnings, experience and career progress. Visit Orders to search the order history and move correctly sorted parcels through Load → Dispatch → Deliver. Some orders end in Returned, Damaged, Inspection, Failed Delivery, or Customer Complaint.
6. Visit the upgrade shop and warehouse to spend virtual money. Staff assignments apply between shifts. Staff running low on energy can rest and be reassigned. Daily and weekly goals can be claimed once per reset window (UTC).

Career has 50 levels; the best score and stars are recorded per level. Other modes are Endless, Time Attack (60/120/300 seconds), seven challenges, Relaxed, and Tutorial. The tutorial has no economic or online ranking rewards. Rankings use server-settled shifts, and only registered accounts appear.

### Accounts and saves

Guests are persisted in the database and recognized through a browser cookie. Register from your guest session to keep its profile, orders, upgrades and career progress. Save the one-time-displayed recovery code somewhere private. Password recovery uses that code, replaces it with a new one, and invalidates prior sessions. It does **not** send email.

Actions save automatically. A shift is saved server-side, and if the connection goes idle for more than 15 seconds, the next gameplay action treats it as paused. Use Continue to return to it. Clearing browser cookies can orphan guest progress; registered accounts can sign back in. Offline gameplay and synchronization are not supported.

## Deployment

For a local container:

```sh
docker compose up --build
```

The Compose volume keeps SQLite data across container restarts. For production, deploy **one application instance** with a writable persistent local volume, terminate TLS at a reverse proxy, and set `NODE_ENV=production` and `PARCEL_ORIGIN=https://your-game-domain.example` (no trailing slash). Preserve the external `Host` header through the proxy. Use `.env.example` as the configuration reference. Do not put the SQLite file on ephemeral storage or use concurrent writers from multiple replicas over a shared network filesystem.

### Administrator guide

Register the intended operator account normally. On the application host, run `npm run db -- promote USERNAME` against the same `PARCEL_DB` as the service. The admin dashboard uses the normal login, plus a database-backed role check; there is no default admin password. Revoke access with `npm run db -- demote USERNAME`.

The admin panel exposes player statistics, suspension/restoration, announcements, upgrade pricing, ranking moderation, level difficulty, goals, event overrides, and audit history. Changes to difficulty and event overrides apply to new shifts. Suspension revokes existing sessions. Backups and restores are host operations, not web uploads:

```sh
npm run db -- backup /path/to/fresh-backup.sqlite
# Stop the service, move the current database and its sidecars to a safe location,
# and make sure PARCEL_DB points at a new path before restoring:
npm run db -- restore /path/to/fresh-backup.sqlite
npm run db -- init
```

Both copy commands validate SQLite integrity and refuse to overwrite the destination. Backups contain account data and must be access-controlled. Review [API.md](API.md) for the endpoint contract, and [STATUS.md](STATUS.md) for remaining work and verified scope.
