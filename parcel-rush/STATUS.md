# Parcel Rush development checklist

Status is scoped to the standalone Parcel Rush project. This is not a declaration that the complete commercial specification has been met.

| Phase | Implemented | Remaining or unverified |
|---|---|---|
| 1. Foundation | Independent Node project, SQLite schema with foreign keys, migrations and seeded catalog, Docker/Compose files | PostgreSQL/Prisma stack not used; Docker runtime not installed on this machine |
| 2. Conveyor/input | Server-authoritative arrival/deadline simulation, click/tap, pointer drag and keyboard input | Physical touchscreen and long-running performance tests |
| 3. Orders/scanning | Scan delay, manual inspection, damage reports, searchable persistent order timelines, dispatch and exception transitions | More detailed re-delivery/complaint workflows and a configurable package type catalog |
| 4. Rewards/modes | 50 career levels, six modes, seven challenges, configurable level quotas, stars, score/combo, end-of-shift settlement | Human balance playtest across all stages and per-challenge/length ranking buckets |
| 5. Accounts/saves | Guest-to-account conversion, scrypt passwords, sessions, recovery codes, automatic server-side save, idle resume, session settings | Email reset, local-only guest gameplay, offline synchronization |
| 6. Warehouse/shop | Five warehouse tiers, maintenance, upgrades that change scanning, clearance, capacity and shift rules | Fully distinct custom warehouse scenes and richer operating cost controls |
| 7. Staffing/business | Seven jobs, staffing actions, shift automation, pay/energy/skill, costs and earnings | Deeper scheduling and route simulation |
| 8. Missions/events | Daily/weekly progress and deduplicated claims, achievement rewards, scheduled and random shift events | Expanded cosmetic unlocks and longer playtesting |
| 9. Ranking/admin | Online mode-separated rankings, role checks, player suspension, announcements, pricing and ranking moderation, level/goal/event editors, audit log, verified database copy/restore CLI | Package-type editor and browser-based backups |
| 10. Polish/deployment | Original browser art and Web Audio, manuals, automated gameplay and API checks | Production deployment/security hardening, broader accessibility and cross-browser QA, Docker execution |

## Verification

- `npm test` runs Node’s engine, client helper, and HTTP/SQLite integration tests. The 50-level feasibility simulation uses the base scanner and without purchased equipment. It is not a human difficulty study.
- A test reopens the same database behind a fresh HTTP server and reads back the saved guest shift and delivered order timeline.
- `npm run db -- init`, `backup` and `restore` were exercised on a disposable database. Both copies passed SQLite integrity checks.
- Live Chromium accepted the complete tutorial with keyboard, mouse drag, and clicks; pause/resume; the shift report; reload; order search and delivery; an upgrade purchase; and guest transfer followed by sign-out/sign-in. Emulated touch at 390 CSS pixels passed tap, scan, drag, inspection, lane tap and horizontal overflow checks. No physical touchscreen was tested.
- Using the admin panel in Chromium, changes to the career objective, mission target, and active event override persisted after page reload.
