# Stockroom

Stockroom is a single-business, multi-warehouse inventory and order application. Django 5.2 LTS provides the backend, auth, forms, migrations, and HTML rendering. SQLite provides a persistent transactional database without running a separate server. The browser UI uses local CSS and JavaScript and has no CDN dependency.

## Start locally

From the project folder in PowerShell (Python 3.12 or newer; verified with 3.14):

```powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
& $py manage.py migrate
& $py manage.py createsuperuser --username operator
& $py manage.py seed_demo --actor operator  # optional; only on an empty operations database
& $py manage.py runserver 127.0.0.1:8080
```

Open <http://127.0.0.1:8080/> and sign in using the password you selected. Without demo data, sign in as Admin and open **Purchase orders** or **Sales orders**. The setup panel links to the missing warehouse, product, or supplier/customer forms. After saving each record, Stockroom takes you back to the order setup/form. Company settings are available separately under **Settings**. No preset password or automatic demo login is shipped. On macOS/Linux use `.venv/bin/python` instead of the Windows interpreter path. `.env.example` lists environment variables; export them or configure them in your service, rather than assuming Django loads `.env` automatically.

The demo has two warehouses, three products, one supplier and customer, a partially received PO, and a backordered sales order. `DEMO-100` is deliberately empty and used in the walkthrough. The seed refuses to alter an existing nonempty operations database and can safely be rerun after a successful demo seed.

## Run tests

```powershell
& $py manage.py test
& $py manage.py check
& $py manage.py makemigrations --check --dry-run
```

The suite uses a separate temporary file database so the concurrency test exercises SQLite's real file locks across two connections. The optional browser test requires installed Chrome (or Edge with `STOCKROOM_BROWSER_CHANNEL=msedge`):

```powershell
& $py -m pip install -r requirements-browser.txt
$env:STOCKROOM_BROWSER_TEST = '1'
& $py manage.py test inventory.browser_tests
```

## Permissions

| Role | Capabilities in addition to operational reads |
| --- | --- |
| Admin | All actions and exports; manage users, settings, warehouses and tax rates |
| Purchasing | Products, suppliers and supplier item terms; purchase drafts, submit/order/close/cancel and supplier returns; view costs |
| Sales | Customers; sales drafts, confirmation, allocation, cancellation and customer return requests |
| Warehouse | PO receipts; pick, allocate, ship, accept/reject returns; count, dispatch and receive transfers |
| Manager | PO approvals; opening balances, direct adjustments and count approvals; reorder rules, valuation, costs and CSV exports |
| Viewer | Read-only operational screens, no costs, settings, valuation or exports |

Roles are additive and company-wide; there is no per-warehouse isolation. Accounts without a role have no operational access. Admins create/disable accounts, assign any combination of the six built-in roles, and reset passwords; users can change their own passwords. Roles are fixed permission sets, not a custom policy editor. Purchasing costs are omitted from purchase documents, catalog screens and report data when the account lacks cost access. No margin or accounting integration is included.

## Acceptance walkthrough

Use the optional sample data and an Admin account unless testing permissions. Confirm each posting on its action page. Use a fresh product or database when repeating the full walkthrough.

1. **Purchase and partial receipt.** In **Purchase orders → New order**, choose Maple Industrial, CENTRAL, and `DEMO-100` (barcode `012345670003`), quantity 100. Save, submit, approve, and mark ordered. Post 60 sellable units. Purchase detail should show received 60/open 40; **Inventory** should show on hand 60/incoming PO 40 for CENTRAL.
2. **Reserve, partially ship, cancel the remainder.** In **Sales orders → New order**, choose Camber Workshop, CENTRAL, `DEMO-100` × 20. Confirm and check Inventory: 60 on hand, 20 reserved, 40 available. Use **Start picking → Post shipment** for 12. From order detail choose **Cancel unshipped / outstanding units** and enter a reason. Expect 48 sellable, zero reserved, 48 available. The pick list and the posted shipment's packing slip can be opened or printed.
3. **Customer return.** In that order's shipment history select **Request customer return**; request three sellable and two damaged units. Use **Accept customer return** on the request entry, confirming the disposition. Expect 51 sellable and two damaged. Request more than the remaining units on the same shipment to see rejection. Purchase receipt history likewise offers **Post supplier return** against the original receipt.
4. **Transfer.** In **Inventory → Dispatch transfer**, send five units from CENTRAL to NORTH. CENTRAL drops by five; NORTH displays five in transit but still zero available. Use **Receive transfer** under the open-work queue. NORTH now shows five available and zero in transit.
5. **Retry behavior.** After a receipt or shipment, use browser Back to reopen the same action form and resubmit the same quantities and metadata without refreshing it. The same posting record should open; the ledger gains no second entry. Refreshing the action page issues a new key, so it represents a new business operation. Automated tests explicitly submit identical and changed payloads using the original key.
6. **Competing orders.** Use a fresh SKU and post an opening balance of one unit. Create two draft sales orders for one unit at that warehouse. Open their confirmation screens in separate browsers/operators and post both. Across both orders, only one unit is reserved; the other order displays an unallocated unit. The automated test runs both confirmations through independent connections concurrently.
7. **Permissions.** Create a Viewer in **Settings**, sign in via a separate session, and open the purchase order and Reports. No approval, adjustment, cost, or export controls should appear. Directly using the Admin's approval/adjustment URLs or appending `&export=1` to a report URL is also denied. Automated tests check the server responses.
8. **Reconciliation and history.** Filter **Reports → Inventory movements** and **Stock on hand** by `DEMO-100` and CENTRAL. Sum sellable and reservation deltas; compare to stock on hand, reserved, and available. Use **Inventory valuation** for a date cutoff. In **Products → Edit**, uncheck **Active** and save. The posted order still shows the original SKU and description; a new draft cannot select that product. Use **Inventory → Record cycle count** and the manager's **Review count** action to reconcile a physical count. A count cannot overwrite a different current balance.

## Stock and tax rules

- Quantities are whole units. **On hand means sellable physical stock**; available is sellable minus reserved. Damaged, quarantined and in-transit units are separate. Incoming PO quantities exclude drafts, cancellations and closed balances. Dispatched transfers are held in the destination's transit bucket until received; reserved stock cannot be dispatched.
- Every posting is one database transaction. SQLite `BEGIN IMMEDIATE` serializes competing writers before they read availability. A unique request key identifies a posting and checks its actor and payload; duplicate retries of that request do not create movements. Document states, quantities and movement deltas commit or roll back together. Archived records are not deleted. Correct mistakes with a documented compensating adjustment (use the **REVERSAL** reason code and cite the source record), rather than editing posted history. There is no automatic full document reversal; correcting a posted commercial document may require closing it and creating a new one.
- At confirmation, Sales receives up to available stock. Unallocated open units are backordered; allocate explicitly when supply arrives. Cancellation only affects the unshipped quantity. Customer returns are tied to a specific shipment; warehouse staff accept the entire request, splitting it by sellable/damaged, or reject it for a new request. Supplier returns reduce matching physical stock against the original receipt by condition. Rejected/damaged PO units exhaust the received quantity and are recorded as damaged; they are never sellable and can go back through supplier return.
- Adjustments are manager/admin postings. Warehouse counts capture balances before approval; if current stock changed, record a fresh count instead of approving the stale one. Purchase approval is configurable and snapshotted when the PO is created. If enabled, a Manager/Admin must approve before ordering; this version doesn't enforce a different approver from the submitter if one user holds both roles. Sales confirmation does not need manager approval.
- Replenishment uses projected position = available + outstanding ordered PO stock + incoming transfer stock. When projected position is at or below the reorder point, suggested quantity is target minus projected position (minimum zero). A draft prepopulates the warehouse, SKU and quantity; purchasing chooses a supplier. Draft quantities are not counted as incoming.
- **Valuation uses fixed standard cost** in the configured business currency. Each movement retains the posted cost; a SKU's standard cost locks after its first movement. Include sellable, damaged, quarantine and transit buckets in valuation at standard cost; reserved units are already part of sellable stock. Purchases' actual prices and taxes don't change inventory valuation. This is an operational report, not accounting or landed-cost valuation. Currency locks after orders or stock activity.
- Prices are tax exclusive. A line discount is a flat currency amount applied to the extended line before tax. Tax uses the product's configured tax category, rounded half-up to two decimals per line. Draft saves recalculate tax from current configuration and retain the resulting tax and price snapshot. Settings govern new document prefixes and report date-range boundaries; the audit history displays UTC. Built-in statuses are exported as internal state codes (e.g. `partial`).
- CSV imports for products, customers and suppliers create records only. The file is validated row by row and rolled back on any error. Filtered CSV exports are manager/admin-only. Use the master-data export for the exact import column names. A leading apostrophe is added to potentially executable text cells in exports for spreadsheet safety.

## Deploy on Vercel

1. Import the repository into your Vercel team as a **Django** project. Use the repository root. Vercel detects `manage.py` and `stockroom.wsgi.application` and collects static files at build time. Enable Vercel system environment variables for generated hostnames.
2. Connect a **new empty managed PostgreSQL database** (for example Neon) using Vercel Storage. Set `DATABASE_URL` if the integration does not provide it. Set `STOCKROOM_SECRET_KEY` to a new high-entropy secret in Production, and `STOCKROOM_HOSTS` to the exact custom hostname if using one. Use a separate database/branch and secret for Preview. Never upload your local SQLite database, backup, or `.env` files.
3. Before live traffic, use a secure local shell or a deployment job with the fresh database's **direct** connection string exported as `DATABASE_URL`. Run `python manage.py migrate --noinput`, then `python manage.py createsuperuser --username admin` and choose a new strong password. Do not run `seed_demo` in production. Vercel may use a transaction-pooling URL at runtime; don't run migrations during requests or concurrent preview builds.
4. Deploy, open the assigned HTTPS URL, sign in, then create company settings, warehouses and master records. Set production access and login rate limits before relying on the public endpoint. Verify `/login/` and `/static/app.css`, and log in to confirm the empty dashboard. The local administrator is not copied to PostgreSQL.

Vercel refuses to start without `DATABASE_URL` and a secret. PostgreSQL uses a transaction-scoped advisory lock to serialize stock and related configuration writes across workers. SQLite remains supported for single-host local development.

## Single-host deployment and limits

Use a single application host with a persistent **local disk** for SQLite. Back up via SQLite's backup API or during a stopped maintenance window; test restores. Do not put the database on a shared drive or run independently writable replicas. This build was verified on representative workflows, not load-tested for high write concurrency, very large ledgers, or multi-host operation. Reports currently assemble matching rows before pagination/export. For higher throughput, load-test PostgreSQL and revisit the database-wide posting lock before scaling.

Prepare a secret and set the following variables in the service environment: `STOCKROOM_DEBUG=0`, `STOCKROOM_SECRET_KEY` (unique, high entropy), `STOCKROOM_HOSTS=inventory.example.com`, and `STOCKROOM_DB` pointing to the persistent database file. For a trusted proxy that overwrites `X-Forwarded-Proto`, set `STOCKROOM_TRUST_PROXY=1` and pass the public Host header through. Terminate HTTPS at that proxy, set login rate limits and access logging there, and serve `/static/` from `collected-static/`. Bind the application only on loopback. Run migrations before starting:

```powershell
& $py manage.py migrate --noinput
& $py manage.py collectstatic --noinput
& $py manage.py check --deploy
& .\.venv\Scripts\waitress-serve.exe --listen=127.0.0.1:8080 --trusted-proxy=127.0.0.1 --trusted-proxy-headers=x-forwarded-proto --max-request-body-size=2097152 stockroom.wsgi:application
```

The reverse proxy, TLS certificate, production backups and traffic limits are site-specific and were not deployed here. There is no self-service email password recovery, MFA/SSO, fractional units, lot/serial tracking, printable PDF generation, asynchronous alert delivery, or inter-warehouse access partitioning. Printing uses the browser's print dialog (including Save as PDF when supported). Barcode verification was tested with keyboard input, not a physical scanner.
