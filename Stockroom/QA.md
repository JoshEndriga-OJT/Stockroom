# Verification report

**Latest result: 24 passed on each database engine** (21 Django tests and 3 live Chromium workflows, run on SQLite and PostgreSQL). Test databases were disposable. This includes Stockroom’s in-app ticket workflow, with separate sign-ins for a Customer, Agent and Admin, account provisioning/deactivation, ticket status transitions, and access restrictions. The first-run ordering regression still opens both order lists from the sidebar without a warehouse query parameter, adds master data via guided setup, receives a partial PO, and ships a sales order without demo fixtures.

| Check | Result |
| --- | --- |
| Purchase receipt for 60 of 100, duplicate receipt and changed-payload retry | Passed; on hand 60 and outstanding 40; no duplicate posting |
| Confirm 20, ship 12, retry, cancel 8 | Passed; ends at 48 sellable, 0 reserved, 48 available |
| Return 5 units into 3 sellable and 2 damaged; attempt excess return | Passed |
| Dispatch and receive warehouse transfer | Passed; destination stock was not available while in transit |
| Two threaded order confirmations for the last unit | Passed; exactly one unit reserved |
| Unauthorized approval, adjustment, export and cost access | Passed; tested with both domain checks and Viewer HTTP access |
| Movement reconciliation, links, archived product on order, historical valuation | Passed |
| Login, logout, CSRF, draft edit audit, CSV rollback, stale count rejection, supplier return and closure | Passed |
| Browser exercise of PO, sale, barcode entry/verification, return, transfer and filtered CSV download | Passed; live database assertions and no uncaught JavaScript errors; 390px layout did not overflow the page |
| Django checks, migration drift, Python dependencies, JavaScript syntax | Passed |
| Waitress reverse proxy smoke | HTTPS-forwarded login returned 200; plain HTTP redirected to HTTPS with 301 |

The authenticated dashboard was visually inspected. No blocking issues remained in the tested paths. During verification, a missing draft edit audit link, missing movement source links, and browser test environment issues were corrected and retested. This is not a production pen test or scale test. Physical scanner hardware, browser print output quality, a deployed reverse proxy/TLS certificate, and production performance were not verified. The production Django check reported the expected two optional HSTS subdomain/preload warnings; enabling those settings is a domain-wide deployment decision.
