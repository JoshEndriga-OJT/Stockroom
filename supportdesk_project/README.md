# SupportDesk standalone project

SupportDesk is a separate Django 5.2 application. It is independent from the repository's Stockroom project.

## Run locally

From this directory:

```powershell
..\.venv\Scripts\python.exe -m pip install -r ..\requirements.txt
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_supportdesk
..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8081
```

Open <http://127.0.0.1:8081/supportdesk/>.

The separate port prevents the two applications from sharing a URL root or login redirect.

## Run without installing Python

Install Docker Desktop, then run from this directory:

```powershell
docker compose up --build
```

Open <http://127.0.0.1:8081/supportdesk/>. The container runs migrations, collects static files, seeds development accounts, and starts Gunicorn. SQLite data and uploaded files are stored in Docker volumes. Replace `SUPPORTDESK_SECRET_KEY`, configure a real database/media backend, and set SMTP variables before production deployment.

Demo accounts created by `seed_supportdesk`:

- `user` / `pass123`
- `agent` / `pass123`
- `admin@example.com` / `ChangeMe123!`

Customers and agents can use the local demo accounts immediately. Customers must sign in to submit and view their own requests. Public registration is disabled; administrators create accounts under **Accounts**. Configure `SUPPORTDESK_DB`, `SUPPORTDESK_SECRET_KEY`, `SUPPORTDESK_HOSTS`, SMTP variables, and persistent `MEDIA_ROOT` storage for deployment.

## Ticket states and account access

- **Customer:** submit tickets, see their own ticket history, and reply until a ticket is Done.
- **Agent:** see the full ticket queue, send public replies or private notes, and mark Ongoing tickets Done.
- **Admin:** inherits staff access and can create, edit, deactivate, and reactivate accounts. Deactivation revokes sessions and preserves ticket history. New accounts change their initial password at first sign-in.
- **Pending → Ongoing → Done:** the first public staff reply makes a Pending ticket Ongoing. Internal notes and customer replies do not. Marking it Done makes its conversation permanently read-only. No reopening or rating endpoints remain.
- Back up an existing database before migrating. The migration preserves all tickets and messages, maps old resolved/closed tickets to Done, maps open or previously answered tickets to Ongoing, and maps other legacy tickets to Pending. Legacy guest tickets remain in the staff queue; no new guest tickets are accepted. Ticket attachments use permission-checked downloads; do not expose the media directory directly.

## Verification

```powershell
..\.venv\Scripts\python.exe manage.py check
..\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
..\.venv\Scripts\python.exe manage.py test --noinput
```

For the optional live-browser acceptance test, install Playwright and Chrome, set `SUPPORTDESK_BROWSER_TEST=1`, and run `manage.py test supportdesk.tests supportdesk.browser_tests`. It uses disposable data and signs in separately as a customer, agent, and administrator.