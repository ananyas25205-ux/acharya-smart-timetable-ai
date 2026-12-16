# Implementation Status

Design architecture, ER diagram, data flow diagram, and solver designs are documented in [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md) and [docs/HANDBOOK.md](docs/HANDBOOK.md).

## Completed Features

- **Foundation & Authentication**:
  - React + TypeScript + Vite + Tailwind CSS frontend with Acharya institutional theme (`#003B71`, `#005A9C`, `#002B55`, `#F58220`, `#F3F6FA`).
  - FastAPI + SQLAlchemy + Alembic + PostgreSQL backend with Argon2id password hashing, expiring HTTP-only session cookies, CSRF protection, login rate limiting, audit logs, and CLI administrator creation (`app.scripts.create_admin`).
- **In-App Data Entry & Excel Import/Export**:
  - Full CRUD forms (`frontend/src/records.tsx`) with human-readable reference dropdowns, term-scoped filtering, auto-generated IDs, multi-select chip pickers for sections (`ALL` support), faculty, rooms, and equipment tags, plus quick event approval.
  - Dedicated in-app builders (`frontend/src/builders.tsx`) so routine inputs do not require Excel:
    - Interactive 15-step Semester Setup Wizard with live database completion checks and inline configuration.
    - Quick Multi-Section & Lab Batch Creator and Section Batch Splitter.
    - In-App Teaching Requirement Builder (auto-calculates semester minutes from weekly sessions × duration × weeks, applies across multiple sections at once).
    - Interactive Faculty Allocation Matrix with live weekly workload calculation and limit warnings.
    - Visual Working-Day Configurator (Mon–Sun rules, Weekly/Alternate Saturday, presets) and Daily Bell Schedule / Break Builder.
  - Complete OpenPyXL template generator (individual + `Acharya_Smart_Timetable_Master_Input.xlsx`) and transactional import validator/preview/confirm workflow.
- **Academic Calendar, Constraint Engine & Solvers**:
  - Date-wise `Calendar` engine supporting holidays, partial-day/full-day exams, college events, faculty leave, room closures, external reservations, alternate Saturdays, and special working-day overrides.
  - Independent constraint validator and shared soft-penalty engine across Genetic Algorithm, Memetic Algorithm (GA + local search), and Google OR-Tools CP-SAT.
  - Persistent database-backed solver worker (`app.worker`) supporting weekly, date-wise semester, and adjusted weekly-template modes, plus multi-seed solver comparison.
- **Timetable Views, Manual Editor, Tracking, Reports & Integrations**:
  - Visual Weekly, Semester (week-grouped), Faculty, and Room/Lab grid views with break rows and print support.
  - Drag-and-drop Manual Timetable Editor with slot moves, session swaps (`POST /timetables/{id}/swap`), recovery session addition, locking, undo/redo draft history, and authoritative backend validation.
  - Teaching Hour Tracker (`GET /teaching-coverage`, `POST /sessions/{id}/complete`, `POST /sessions/complete-batch`), Recovery Class Generator, and Controlled Rescheduling.
  - Dedicated Reports & Exports hub (`PDF`, `Excel`, `ICS`, `/exports/workload`, `/exports/teaching-coverage`, `/exports/solver-comparison`).
  - Optional Google Calendar OAuth 2.0 integration, ICS import/export, and PostgreSQL backup/restore scripts.

## Tests Executed

- `backend/tests` (`RUN_DATABASE_TESTS=1` against local PostgreSQL 17 with Alembic revision `0005`): **38 passed, 0 failed** (`test_acceptance.py`, `test_database_workflow.py`, `test_engine.py`, `test_workbooks.py`).
- `frontend` (`tsc --noEmit && vite build`): **passed** with 0 TypeScript or bundle errors.
- `tests/e2e/admin.spec.cjs` (Playwright Chrome E2E against live backend, worker, PostgreSQL, and Vite frontend): **1 passed** (login, joint 4-section timetable generation, validation, edit/lock, publish, PDF/Excel/ICS download, Excel import, calendar view, official student & teacher sheets, profile, user accounts, and mobile viewport check).

## Known Limitations & External Dependencies

- Official institutional branding asset (`frontend/public/branding/acharya-logo.svg` or `.png`) uses the labelled text placeholder fallback until supplied by the institution.
- Google Calendar OAuth integration requires institutional Google Cloud credentials (`GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `TOKEN_ENCRYPTION_KEY`) and remains safely disabled by default when unconfigured.
- Current seeded data (`app.scripts.seed_demo`) is synthetic for development and verification; replace with approved institutional records prior to production handover.
