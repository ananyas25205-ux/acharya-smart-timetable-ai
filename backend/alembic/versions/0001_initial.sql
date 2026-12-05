CREATE TABLE academic_terms (
  academic_term_id varchar(80) PRIMARY KEY,
  academic_year varchar(500) NOT NULL,
  designation varchar(500) NOT NULL CHECK (designation IN ('Odd', 'Even')),
  commencement date NOT NULL,
  first_day date NOT NULL,
  last_day date,
  teaching_cutoff date,
  end_date date NOT NULL,
  status varchar(500) NOT NULL CHECK (status IN ('Draft', 'Active', 'Archived'))
);
CREATE TABLE faculty (
  faculty_id varchar(80) PRIMARY KEY,
  faculty_name varchar(500) NOT NULL,
  employee_id varchar(500),
  department_code varchar(500) NOT NULL,
  designation varchar(500),
  email varchar(500),
  max_daily_minutes integer CHECK (max_daily_minutes > 0),
  max_weekly_minutes integer CHECK (max_weekly_minutes > 0),
  preferred_daily_minutes integer CHECK (preferred_daily_minutes > 0),
  status varchar(500) NOT NULL CHECK (status IN ('Active', 'Archived'))
);
CREATE TABLE rooms (
  room_id varchar(80) PRIMARY KEY,
  room_name varchar(500) NOT NULL,
  room_type varchar(500) NOT NULL CHECK (room_type IN ('Classroom', 'Laboratory', 'Seminar', 'Studio', 'Other')),
  department_code varchar(500) NOT NULL,
  capacity integer NOT NULL CHECK (capacity > 0),
  building varchar(500),
  floor varchar(500),
  shared_resource boolean NOT NULL,
  equipment jsonb,
  status varchar(500) NOT NULL CHECK (status IN ('Active', 'Archived'))
);
CREATE TABLE sections (
  section_id varchar(80) PRIMARY KEY,
  academic_term_id varchar(80) NOT NULL REFERENCES academic_terms(academic_term_id),
  department_code varchar(500) NOT NULL,
  semester_number integer NOT NULL CHECK (semester_number > 0),
  section_name varchar(500) NOT NULL,
  student_strength integer NOT NULL CHECK (student_strength > 0),
  preferred_room_id varchar(80) REFERENCES rooms(room_id),
  class_incharge_id varchar(80) REFERENCES faculty(faculty_id),
  status varchar(500) NOT NULL CHECK (status IN ('Active', 'Archived'))
);
CREATE TABLE subjects (
  subject_code varchar(80) PRIMARY KEY,
  subject_name varchar(500) NOT NULL,
  department_code varchar(500) NOT NULL,
  semester_number integer NOT NULL CHECK (semester_number > 0),
  subject_type varchar(500) NOT NULL CHECK (subject_type IN ('Theory', 'Laboratory', 'Tutorial', 'Elective', 'Project', 'Seminar', 'Placement', 'Mandatory', 'Non-credit')),
  credits integer CHECK (credits >= 0),
  status varchar(500) NOT NULL CHECK (status IN ('Active', 'Archived'))
);
CREATE TABLE student_groups (
  group_id varchar(80) PRIMARY KEY,
  section_id varchar(80) NOT NULL REFERENCES sections(section_id),
  batch_name varchar(500) NOT NULL,
  batch_strength integer NOT NULL CHECK (batch_strength > 0),
  group_type varchar(500) NOT NULL CHECK (group_type IN ('Partition', 'Elective')),
  partition_id varchar(500) NOT NULL
);
CREATE TABLE group_conflicts (
  conflict_id varchar(80) PRIMARY KEY,
  group_id varchar(80) NOT NULL REFERENCES student_groups(group_id),
  conflicted_group_id varchar(80) NOT NULL REFERENCES student_groups(group_id)
);
CREATE TABLE teaching_requirements (
  requirement_id varchar(80) PRIMARY KEY,
  academic_term_id varchar(80) NOT NULL REFERENCES academic_terms(academic_term_id),
  subject_code varchar(80) NOT NULL REFERENCES subjects(subject_code),
  section_id varchar(80) NOT NULL REFERENCES sections(section_id),
  student_group_id varchar(80) REFERENCES student_groups(group_id),
  session_type varchar(500) NOT NULL CHECK (session_type IN ('Theory', 'Laboratory', 'Tutorial', 'Other')),
  sessions_per_week integer NOT NULL CHECK (sessions_per_week > 0),
  session_duration_minutes integer NOT NULL CHECK (session_duration_minutes > 0),
  semester_required_minutes integer NOT NULL CHECK (semester_required_minutes > 0),
  required_room_type varchar(500) NOT NULL CHECK (required_room_type IN ('Classroom', 'Laboratory', 'Seminar', 'Studio', 'Other')),
  max_sessions_per_day integer CHECK (max_sessions_per_day > 0),
  daily_limit_mandatory boolean NOT NULL,
  required_equipment jsonb
);
CREATE TABLE faculty_allocations (
  allocation_id varchar(80) PRIMARY KEY,
  requirement_id varchar(80) NOT NULL REFERENCES teaching_requirements(requirement_id),
  faculty_id varchar(80) NOT NULL REFERENCES faculty(faculty_id),
  assignment_role varchar(500) NOT NULL CHECK (assignment_role IN ('Primary', 'Team', 'Alternative')),
  effective_start_date date,
  effective_end_date date,
  status varchar(500) NOT NULL CHECK (status IN ('Active', 'Archived'))
);
CREATE TABLE working_days (
  rule_id varchar(80) PRIMARY KEY,
  academic_term_id varchar(80) NOT NULL REFERENCES academic_terms(academic_term_id),
  weekday integer NOT NULL CHECK (weekday BETWEEN 0 AND 6),
  pattern varchar(500) NOT NULL CHECK (pattern IN ('Weekly', 'Alternate')),
  reference_date date,
  timing_template_id varchar(500) NOT NULL
);
CREATE TABLE period_timings (
  period_id varchar(80) PRIMARY KEY,
  academic_term_id varchar(80) NOT NULL REFERENCES academic_terms(academic_term_id),
  timing_template_id varchar(500) NOT NULL,
  period_name varchar(500) NOT NULL,
  start_time time NOT NULL,
  end_time time NOT NULL,
  teaching_allowed boolean NOT NULL
);
CREATE TABLE day_overrides (
  override_id varchar(80) PRIMARY KEY,
  academic_term_id varchar(80) NOT NULL REFERENCES academic_terms(academic_term_id),
  date date NOT NULL,
  is_working_day boolean NOT NULL,
  timing_template_id varchar(500) NOT NULL,
  follows_weekday_pattern integer NOT NULL CHECK (follows_weekday_pattern BETWEEN 0 AND 6),
  affected_section_ids jsonb NOT NULL,
  reason varchar(500) NOT NULL
);
CREATE TABLE calendar_events (
  event_id varchar(80) PRIMARY KEY,
  academic_term_id varchar(80) NOT NULL REFERENCES academic_terms(academic_term_id),
  event_name varchar(500) NOT NULL,
  category varchar(500) NOT NULL CHECK (category IN ('Holiday', 'Examination', 'College-event', 'Faculty-leave', 'Room-closure', 'External-reservation')),
  start_date date NOT NULL,
  end_date date NOT NULL,
  all_day boolean NOT NULL,
  start_time time,
  end_time time,
  affected_section_ids jsonb,
  affected_faculty_ids jsonb,
  reserved_room_ids jsonb,
  blocks_regular_classes boolean NOT NULL,
  approval varchar(500) NOT NULL CHECK (approval IN ('Draft', 'Approved')),
  source_reference varchar(500),
  remarks varchar(500)
);
CREATE TABLE faculty_availability (
  availability_id varchar(80) PRIMARY KEY,
  academic_term_id varchar(80) NOT NULL REFERENCES academic_terms(academic_term_id),
  faculty_id varchar(80) NOT NULL REFERENCES faculty(faculty_id),
  weekday integer CHECK (weekday BETWEEN 0 AND 6),
  specific_date date,
  effective_start_date date,
  effective_end_date date,
  start_time time NOT NULL,
  end_time time NOT NULL,
  availability_type varchar(500) NOT NULL CHECK (availability_type IN ('UNAVAILABLE', 'PREFERRED', 'AVOID', 'AVAILABLE')),
  remarks varchar(500)
);
CREATE TABLE users (id varchar(80) PRIMARY KEY, password_hash text NOT NULL, role varchar(30) NOT NULL DEFAULT 'admin');
CREATE TABLE sessions (digest varchar(64) PRIMARY KEY, user_id varchar(80) NOT NULL REFERENCES users(id), csrf varchar(100) NOT NULL, expires bigint NOT NULL);
CREATE TABLE login_attempts (bucket varchar(64) PRIMARY KEY, count integer NOT NULL, reset_at bigint NOT NULL);
CREATE TABLE audit_logs (id bigserial PRIMARY KEY, actor text NOT NULL, action text NOT NULL, detail text NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE app_settings (id varchar(80) PRIMARY KEY, payload jsonb NOT NULL);
CREATE TABLE imports (id varchar(80) PRIMARY KEY, owner text NOT NULL REFERENCES users(id), payload jsonb NOT NULL, errors jsonb NOT NULL, mode text NOT NULL, confirmed boolean NOT NULL DEFAULT false);
CREATE UNIQUE INDEX one_active_term ON academic_terms(status) WHERE status='Active';
CREATE UNIQUE INDEX unique_allocation ON faculty_allocations(requirement_id, faculty_id);
CREATE UNIQUE INDEX unique_weekday ON working_days(academic_term_id, weekday);
CREATE INDEX events_term_dates ON calendar_events(academic_term_id,start_date,end_date);
CREATE INDEX term_requirements ON teaching_requirements(academic_term_id,section_id);
CREATE TABLE generation_jobs (id text PRIMARY KEY, academic_term_id varchar(80) NOT NULL REFERENCES academic_terms, owner text NOT NULL REFERENCES users, status text NOT NULL, settings jsonb NOT NULL, snapshot jsonb NOT NULL, input_hash text NOT NULL, diagnostics jsonb NOT NULL DEFAULT '[]', created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, finished_at timestamptz);
CREATE INDEX queued_jobs ON generation_jobs(status,created_at);
CREATE TABLE timetable_versions (id text PRIMARY KEY, job_id text NOT NULL REFERENCES generation_jobs, academic_term_id varchar(80) NOT NULL REFERENCES academic_terms, mode text NOT NULL, algorithm text NOT NULL, status text NOT NULL, parent_id text REFERENCES timetable_versions, revision bigserial UNIQUE, metrics jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), published_at timestamptz);
CREATE UNIQUE INDEX published_version ON timetable_versions(academic_term_id,mode) WHERE status='Published';
CREATE TABLE teaching_sessions (version_id text NOT NULL REFERENCES timetable_versions, session_id text NOT NULL, requirement_id varchar(80) NOT NULL REFERENCES teaching_requirements, room_id varchar(80) NOT NULL REFERENCES rooms, day date NOT NULL, start_min integer NOT NULL, end_min integer NOT NULL, faculty_ids jsonb NOT NULL, locked boolean NOT NULL DEFAULT false, completed boolean NOT NULL DEFAULT false, recovery boolean NOT NULL DEFAULT false, PRIMARY KEY(version_id,session_id), CHECK(start_min >= 0 AND end_min <= 1440 AND end_min > start_min));
CREATE INDEX sessions_by_day ON teaching_sessions(version_id,day);
CREATE TABLE calendar_connections (owner text PRIMARY KEY REFERENCES users, encrypted_token text, state_hash text, expires bigint, calendar_id text, last_sync timestamptz);
CREATE TABLE external_event_mappings (owner text NOT NULL REFERENCES users, calendar_id text NOT NULL, local_id text NOT NULL, remote_id text NOT NULL, PRIMARY KEY(owner,calendar_id,local_id));
