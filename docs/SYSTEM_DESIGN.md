# System design

## Architecture and data flow

A Vite/React client uses same-origin versioned FastAPI endpoints. PostgreSQL holds administrative sessions, academic records, calendar rules, import previews, generation requests and timetable revisions. A separate Python worker claims jobs, records input snapshots and runs the requested solver. Nginx serves the production web entry point. Every write, including publication, has a server-side authorization check.

```mermaid
flowchart LR
  Admin --> Web[React forms and workbooks]
  Web --> API[FastAPI]
  API --> DB[(PostgreSQL)]
  DB --> Worker
  Worker --> Calendar[Eligible teaching blocks]
  Calendar --> Solve[GA / memetic / CP-SAT]
  Solve --> Check[Independent validation]
  Check --> DB
  DB --> Review[Draft and coverage review]
  Review --> Publish[Validate and publish]
  Publish --> Export[PDF / XLSX / ICS]
```

## Relational design

```mermaid
erDiagram
  TERM ||--o{ SECTION : contains
  SECTION ||--o{ STUDENT_GROUP : partitions
  SECTION ||--o{ REQUIREMENT : studies
  SUBJECT ||--o{ REQUIREMENT : specifies
  REQUIREMENT ||--o{ ALLOCATION : needs
  FACULTY ||--o{ ALLOCATION : teaches
  TERM ||--o{ EVENT : governs
  TERM ||--o{ JOB : requests
  JOB ||--o{ VERSION : produces
  VERSION ||--o{ SESSION : contains
  ROOM ||--o{ SESSION : hosts
  REQUIREMENT ||--o{ SESSION : fulfills
```

Resource IDs are stable. Revisions preserve the input snapshot used for a run. Database constraints protect keys, relationships, capacity and duration. Academic master data uses archival where historical references exist. Serialize writes that change the inputs used for publishing.

## Migration strategy

Use numbered Alembic revisions with an immutable initial schema. Run migrations once, before the API and worker start. Back up the source database, restore into a separate database, run migrations there, compare row counts and validate a timetable before cutover. Retain the original database for rollback.

## API design

Use /api/v1 for auth, academic resources, calendar, generation jobs, timetable revisions, imports, reports and administration. The browser exchanges credentials for an expiring HTTP-only session cookie. Protect cookie-authenticated mutations against CSRF. Import validation precedes a separate atomic confirmation. A generation request returns a job ID. Poll status and review a draft before publishing a new revision.

## Calendar design

Represent a local teaching interval as a date and half-open minute range. Resolve term bounds, weekday rules, alternate-week anchors, explicit date overrides, and contiguous teaching slots before applying approved event scopes. Resource-specific events block only the relevant section, faculty or room. Losses from overlapping closures count once. Track weekly demand and semester minutes separately.

## Constraints and optimization

Each required session has one eligible room, teaching team and uninterrupted block of periods. A full-section meeting reserves every group in that section. Concurrent group meetings require verified disjoint groups. Enforce resource occupancy, capacity, equipment, allocation eligibility, availability, locks, daily and weekly faculty limits. Evaluate actual dated coverage on semester output.

For CP-SAT use Boolean assignment variables, exact session counts, resource-time packing constraints and workload bounds. Minimize the configured weighted preference penalty. Extract solutions only from FEASIBLE or OPTIMAL outcomes.

For GA use an assignment vector indexed by requirement and occurrence. Initialize with randomized feasible choices, apply tournament selection, crossover, mutation and bounded repair. Compare missing sessions and hard violations before soft penalties. The memetic variant adds improving local replacements. Record the seed, time budget, fitness trajectory and measured runtime.

## Interface specification

Use Inter or a system sans-serif fallback. Centralize institutional blue #003B71, sidebar #002B55, orange #F58220, page #F3F6FA, text #172B4D and border #DEE5EF. Group navigation into academic management, calendar, timetables, optimization and administration. Display computed values and explicit empty states. Use a labelled text fallback until the college supplies its approved emblem.

## Implementation and verification checklist

1. Foundation, authentication, migrations and deployment.
2. Academic resources and transactional Excel input.
3. Calendar rules, scopes and teaching blocks.
4. Eligibility, independent verification and workload.
5. CP-SAT and required coverage.
6. Genetic and memetic search.
7. Jobs, timetable editing and versioned publication.
8. Recovery, coverage and controlled rescheduling.
9. Solver experiments, reports and integrations.
10. Clean installation, restore drill, performance measurements, tests and handover.

Track executed checks and outstanding acceptance criteria in IMPLEMENTATION_STATUS.md.
