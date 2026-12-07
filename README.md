# CFB Live Predictions

MIST 353 college football tracker with React/Vite, FastAPI, and Azure SQL. Fans can register, follow teams, read schedules/results, and predict a game winner and margin. Admins schedule games and publish or correct final scores. The leaderboard updates from settled predictions.

## Project layers

```text
API/                     HTTP endpoints, accounts, permissions, and app operations
Data/                    Database connections, table/seed SQL, and local demo data
  PopulateTables/        Original class data-import scripts and downloaded datasets
Programming Objects/     SQL stored procedures, views, and the app migration
UI/                      React frontend, styles, and browser tests
Scripts/                 Setup, admin creation, and process-management utilities
tests/                   Backend and database integration tests
Start.cmd / Stop.cmd     Convenient launchers at the project root
```

Create your real admin account with `.\Scripts\CreateAdmin.cmd`.
The API layer calls Data; Data executes the SQL in Programming Objects.

## Run on this Windows computer

From the project folder in the VS Code PowerShell terminal:

```powershell
.\Start.cmd
```

Open **http://localhost:5173**. API documentation: **http://localhost:8000/docs**.

The existing `.env` uses the class Azure SQL database. SQL credentials stay in that ignored local file. `Start.cmd` applies the repeatable database migration and starts both servers in the background. Logs and process records are in `.local/`.

```powershell
.\Stop.cmd                 # Stop only the processes recorded by Start.cmd
.\Start.cmd --demo          # Separate SQLite demo; never loads fixtures into Azure
.\Start.cmd --production    # Serve the built frontend and API together at :8000
```

The local demo includes these development-only accounts:

| Role | Email | Password |
| --- | --- | --- |
| Fan | fan@example.com | FootballDemo123! |
| Admin | admin@example.com | FootballAdmin123! |

These accounts are created only in SQLite, never in Azure.

## First setup on another Windows computer

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Microsoft ODBC Driver 18 for SQL Server](https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server). Then:

```powershell
.\Scripts\Setup.cmd
```

The .cmd launchers work with the current Windows script policy. Optional PowerShell wrappers are also included.

Setup installs an isolated Python 3.12 environment and checksum-verified Node 24 LTS inside the ignored project `.tools` folder. It installs dependencies, builds React, and applies the migration. It creates `.env` from `.env.example` if missing; that example starts in SQLite demo mode.

For Azure, set `DB_BACKEND=sqlserver`, `SQL_SERVER`, `SQL_DATABASE`, `SQL_USER`, and `SQL_PASSWORD` in `.env`. The server firewall must allow your client IP. Leave `TrustServerCertificate` disabled; the application verifies the encrypted connection.

## Create your real admin account

Fan accounts can register in the app. For an owner/admin account, either set a private `ADMIN_REGISTRATION_CODE` in `.env` and use the Admin registration form, or run:

```powershell
.\.venv\Scripts\python.exe Scripts\create_admin.py
```

The helper prompts locally for your name, email, and a password. Password input is hidden. It creates an Admin account without exposing a registration code or password in command arguments. The password is hashed with PBKDF2-SHA256 and a unique salt. Existing classroom plaintext passwords are upgraded when the user first successfully signs in. Sessions are random, expire after 12 hours, and only token hashes are stored in SQL. The browser keeps its session token in session storage.

## How the class files fit together

```text
UI/src/main.jsx
    → API/main_apis.py → API/app.py (HTTP validation and permissions)
    → API/accounts.py / API/operations.py (business operations)
    → Data/database.py (parameterized SQL, connections, transactions)
    → Programming Objects/ProgrammingObjects.sql (Azure SQL procedures)
```

```powershell
# From project root
.\.venv\Scripts\python.exe -m uvicorn API.main_apis:app --reload --no-access-log
# Or from API, using the activated environment as in the class notes
uvicorn main_apis:app --reload --no-access-log
```

`main_apis.py` includes the app with CORS middleware. A separate package named `CORS` is unnecessary: FastAPI provides `CORSMiddleware` through Starlette. Database access uses `pyodbc`, with the Microsoft ODBC driver already present on this computer.

All classroom endpoints preserve query-string parameters, including POST registration/login. The frontend attaches a Bearer session token for protected endpoints. Access logs are disabled to avoid logging password query strings. This classroom authentication contract should be changed to JSON request bodies before a public production launch; also ensure upstream proxies do not record sensitive query strings.

The local Vite frontend uses `http://localhost:8000` by default. A production build uses the same origin as the API, allowing Azure hosting; `VITE_API_BASE_URL` can override the default when the servers are hosted separately. Configure `CORS_ORIGINS` for the actual allowed frontend origins in that case.

## Database migration and time conventions

```powershell
.\.venv\Scripts\python.exe -m Data.database
```

`Programming Objects/ProgrammingObjects.sql` fixes the conference filter and creates/replaces the required procedures for registration, favorites, scheduling, scores, schedules, multi-game results, prediction submission, and leaderboard reads. It adds a password-hash column, a session table, and a read-only game-detail view. It preserves the existing class tables and game data; **do not rerun CreateTables.sql on the populated database**.

The original local draft and the original deployed conference procedure were backed up under `.local/backups/` on this computer before updating them.

The existing data loader stores **America/New_York** wall-clock game dates and times. The app preserves that convention. Admins enter Eastern times; the API returns a DST-aware `KickoffUTC` value for browser display in each viewer's timezone. Azure voting cutoffs use SQL Server's `Eastern Standard Time` zone, including daylight saving time. Predictions lock at kickoff or as soon as final scores are published. A fan may edit a pick beforehand; the unique user/game record prevents duplicate votes.

Scoring: one correct call for predicting the winner. On ties, no pick wins. The leaderboard sorts by correct calls descending, then total margin error on correct picks ascending, then total predictions descending, then user ID. Corrections recalculate outcomes. Azure's weekly result table is updated when scores change; the live leaderboard derives results directly from the game scores.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m pytest tests --azure -q
```

Default tests use fresh SQLite databases. `--azure` repeats the suite against the actual stored procedures inside outer transactions that roll back. They do not leave test accounts, games, predictions, or scores in Azure. Identity sequences may advance, which is normal in SQL Server even after rollback.

Frontend commands (use the installed `.tools/node-*-win-x64/npm.cmd` if npm is not on PATH):

```text
npm run build
npm run test:e2e
```

Browser tests start their own isolated demo backend on :8001 and Vite on :5174. They exercise fan registration, favorites, schedules/results, prediction submission, session restoration, admin scheduling/scoring, and leaderboard settlement at desktop and mobile sizes. The tests use installed Microsoft Edge; adjust `channel` in `UI/playwright.config.js` if running on another OS. GitHub Actions runs the backend suite and frontend build automatically once changes are pushed.

## Azure hosting

The `Dockerfile` builds React and runs the API plus static frontend together on port 8000 with the Microsoft ODBC driver installed. Set Azure environment variables for the SQL connection and `DB_BACKEND=sqlserver`; store credentials in the hosting service's secret configuration. Apply the database migration once before starting the service. No `.env`, local database, or bundled runtime is copied into the image. Set the service's target port to 8000 and its health probe to `/health`; use HTTPS at the hosting ingress.

Hosting configuration is included, but a container build and deployment require Docker/Azure hosting access and are separate from running the app locally against Azure SQL.

## UI reference

The interface uses the supplied Emil Kowalski design-engineering reference: short, specific button transitions, visible keyboard focus, native dialog focus management, touch-friendly controls, and reduced-motion support. The reference is stored locally in ignored `UI/UISkills/` and is not an application runtime dependency.

## Live user prediction totals

Each game shows its home team on the left and away team on the right, with a proportionate prediction bar and the number of users choosing each side. The user/game uniqueness constraint gives each user one vote per game; editing a prediction moves that vote. All visitors see the aggregate counts. The open page refreshes vote data every 10 seconds while visible and on returning to the tab. This reads the app database; it does not import external football-provider data.
