# Acharya Smart Timetable AI

A self-hosted academic scheduling application for the Computer Science and Engineering department at Acharya Institute of Technology, Bengaluru. The administrator configures sections, teaching requirements, resource availability and the academic calendar, generates a joint timetable, reviews conflicts and publishes a revision.

## Run with Docker Compose

From a clean checkout on an Ubuntu host with Docker Engine, the Compose plugin, Git and OpenSSL installed, run:

```sh
sh scripts/setup.sh
docker compose exec backend python -m app.scripts.create_admin
```

Open http://localhost:8080. The setup script generates a random database password when it creates the private environment file. Migrations run before the backend and worker start. For an existing configuration, use `docker compose up -d --build --wait`. On Windows with Docker Desktop, run `powershell -File scripts/setup.ps1`.

To load the fictional department into an empty installation:

```sh
docker compose exec backend python -m app.scripts.seed_demo
sh scripts/verify_deployment.sh
```

For the shipped sample, the adjusted-semester mode has 80 teaching sessions across four sections. The dated semester and its timetable are synthetic.

## Native Windows development

Use Python 3.12, uv and Node.js 20.19 or later. In separate PowerShell terminals at the checkout root:

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r backend\requirements.txt
npm.cmd ci --prefix scripts/local-postgres
node scripts/local-postgres/start.mjs
```

Keep the local PostgreSQL launcher running. It creates a loopback-only cluster, a private environment file and durable storage in the ignored .runtime directory. In another terminal:

```powershell
cd backend
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe -m app.scripts.create_admin
..\.venv\Scripts\python.exe -m app.scripts.seed_demo
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8083
```

Start the worker and frontend in two additional terminals:

```powershell
cd backend
..\.venv\Scripts\python.exe -m app.worker
```

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Open http://127.0.0.1:5183. The local preview uses a development admin whose generated credentials are stored in .runtime/local-admin.txt when the optional `python -m app.scripts.local_admin` command is used. Create production accounts with the interactive CLI.

## Repository guide

- [Architecture, data flow, ER diagram and algorithm designs](docs/SYSTEM_DESIGN.md)
- [Operator and deployment handbook](docs/HANDBOOK.md)
- [Measured performance](docs/PERFORMANCE_REPORT.md)
- [Implementation status and acceptance evidence](IMPLEMENTATION_STATUS.md)
- [Database schema](database/schema.sql)
- [Blank and synthetic Excel workbooks](excel_templates)
- [Feasible and infeasible inputs](sample_data)
- Interactive OpenAPI at /api/docs on a running installation.

Use approved department records, artwork and IT deployment settings for a real pilot. Place an authorized acharya-logo.svg or acharya-logo.png in frontend/public/branding. The text fallback identifies the missing asset. Software ownership and licensing are subject to the institution’s handover agreement.
