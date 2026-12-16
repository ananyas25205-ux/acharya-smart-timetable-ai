--
-- PostgreSQL database dump
--

\restrict GBxXTeKXkafW3lViaASuTEdxH40J8QoV0hbQmc9XhCWt9tBX6nP4HaSkTfIOP4B

-- Dumped from database version 17.12
-- Dumped by pg_dump version 17.12

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: academic_terms; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.academic_terms (
    academic_term_id character varying(80) NOT NULL,
    academic_year character varying(500) NOT NULL,
    designation character varying(500) NOT NULL,
    commencement date NOT NULL,
    first_day date NOT NULL,
    last_day date,
    teaching_cutoff date,
    end_date date NOT NULL,
    status character varying(500) NOT NULL,
    CONSTRAINT academic_terms_designation_check CHECK (((designation)::text = ANY ((ARRAY['Odd'::character varying, 'Even'::character varying])::text[]))),
    CONSTRAINT academic_terms_status_check CHECK (((status)::text = ANY ((ARRAY['Draft'::character varying, 'Active'::character varying, 'Archived'::character varying])::text[])))
);


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: app_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.app_settings (
    id character varying(80) NOT NULL,
    payload jsonb NOT NULL
);


--
-- Name: audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_logs (
    id bigint NOT NULL,
    actor text NOT NULL,
    action text NOT NULL,
    detail text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: audit_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.audit_logs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: audit_logs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.audit_logs_id_seq OWNED BY public.audit_logs.id;


--
-- Name: calendar_connections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.calendar_connections (
    owner text NOT NULL,
    encrypted_token text,
    state_hash text,
    expires bigint,
    calendar_id text,
    last_sync timestamp with time zone
);


--
-- Name: calendar_events; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.calendar_events (
    event_id character varying(80) NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    event_name character varying(500) NOT NULL,
    category character varying(500) NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    all_day boolean NOT NULL,
    start_time time without time zone,
    end_time time without time zone,
    affected_section_ids jsonb,
    affected_faculty_ids jsonb,
    reserved_room_ids jsonb,
    blocks_regular_classes boolean NOT NULL,
    approval character varying(500) NOT NULL,
    source_reference character varying(500),
    remarks character varying(500),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    event_type character varying(160),
    external_id character varying(500),
    source_timezone character varying(100),
    CONSTRAINT calendar_events_approval_check CHECK (((approval)::text = ANY ((ARRAY['Draft'::character varying, 'Approved'::character varying])::text[]))),
    CONSTRAINT calendar_events_category_check CHECK (((category)::text = ANY ((ARRAY['Holiday'::character varying, 'Examination'::character varying, 'College-event'::character varying, 'Faculty-leave'::character varying, 'Room-closure'::character varying, 'External-reservation'::character varying])::text[])))
);


--
-- Name: day_overrides; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.day_overrides (
    override_id character varying(80) NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    date date NOT NULL,
    is_working_day boolean NOT NULL,
    timing_template_id character varying(500) NOT NULL,
    follows_weekday_pattern integer NOT NULL,
    affected_section_ids jsonb NOT NULL,
    reason character varying(500) NOT NULL,
    CONSTRAINT day_overrides_follows_weekday_pattern_check CHECK (((follows_weekday_pattern >= 0) AND (follows_weekday_pattern <= 6)))
);


--
-- Name: external_event_mappings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.external_event_mappings (
    owner text NOT NULL,
    calendar_id text NOT NULL,
    local_id text NOT NULL,
    remote_id text NOT NULL
);


--
-- Name: faculty; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.faculty (
    faculty_id character varying(80) NOT NULL,
    faculty_name character varying(500) NOT NULL,
    employee_id character varying(500),
    department_code character varying(500) NOT NULL,
    designation character varying(500),
    email character varying(500),
    max_daily_minutes integer,
    max_weekly_minutes integer,
    preferred_daily_minutes integer,
    qualified_subjects jsonb DEFAULT '[]'::jsonb NOT NULL,
    status character varying(500) NOT NULL,
    CONSTRAINT faculty_max_daily_minutes_check CHECK ((max_daily_minutes > 0)),
    CONSTRAINT faculty_max_weekly_minutes_check CHECK ((max_weekly_minutes > 0)),
    CONSTRAINT faculty_preferred_daily_minutes_check CHECK ((preferred_daily_minutes > 0)),
    CONSTRAINT faculty_status_check CHECK (((status)::text = ANY ((ARRAY['Active'::character varying, 'Archived'::character varying])::text[])))
);


--
-- Name: faculty_allocations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.faculty_allocations (
    allocation_id character varying(80) NOT NULL,
    requirement_id character varying(80) NOT NULL,
    faculty_id character varying(80) NOT NULL,
    assignment_role character varying(500) NOT NULL,
    effective_start_date date,
    effective_end_date date,
    status character varying(500) NOT NULL,
    CONSTRAINT faculty_allocations_assignment_role_check CHECK (((assignment_role)::text = ANY ((ARRAY['Primary'::character varying, 'Team'::character varying, 'Alternative'::character varying])::text[]))),
    CONSTRAINT faculty_allocations_status_check CHECK (((status)::text = ANY ((ARRAY['Active'::character varying, 'Archived'::character varying])::text[])))
);


--
-- Name: faculty_availability; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.faculty_availability (
    availability_id character varying(80) NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    faculty_id character varying(80) NOT NULL,
    weekday integer,
    specific_date date,
    effective_start_date date,
    effective_end_date date,
    start_time time without time zone NOT NULL,
    end_time time without time zone NOT NULL,
    availability_type character varying(500) NOT NULL,
    remarks character varying(500),
    CONSTRAINT faculty_availability_availability_type_check CHECK (((availability_type)::text = ANY ((ARRAY['UNAVAILABLE'::character varying, 'PREFERRED'::character varying, 'AVOID'::character varying, 'AVAILABLE'::character varying])::text[]))),
    CONSTRAINT faculty_availability_weekday_check CHECK (((weekday >= 0) AND (weekday <= 6)))
);


--
-- Name: fixed_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.fixed_sessions (
    fixed_id character varying(80) NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    requirement_id character varying(80) NOT NULL,
    mode character varying(8) NOT NULL,
    specific_date date,
    weekday integer,
    start_time time without time zone NOT NULL,
    room_id character varying(80) NOT NULL,
    faculty_ids jsonb NOT NULL,
    CONSTRAINT fixed_sessions_check CHECK (((((mode)::text = 'Dated'::text) AND (specific_date IS NOT NULL) AND (weekday IS NULL)) OR (((mode)::text = 'Weekly'::text) AND (specific_date IS NULL) AND (weekday IS NOT NULL)))),
    CONSTRAINT fixed_sessions_mode_check CHECK (((mode)::text = ANY ((ARRAY['Dated'::character varying, 'Weekly'::character varying])::text[]))),
    CONSTRAINT fixed_sessions_weekday_check CHECK (((weekday >= 0) AND (weekday <= 6)))
);


--
-- Name: generation_jobs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.generation_jobs (
    id text NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    owner text NOT NULL,
    status text NOT NULL,
    settings jsonb NOT NULL,
    snapshot jsonb NOT NULL,
    input_hash text NOT NULL,
    diagnostics jsonb DEFAULT '[]'::jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    started_at timestamp with time zone,
    finished_at timestamp with time zone
);


--
-- Name: group_conflicts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.group_conflicts (
    conflict_id character varying(80) NOT NULL,
    group_id character varying(80) NOT NULL,
    conflicted_group_id character varying(80) NOT NULL
);


--
-- Name: imports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.imports (
    id character varying(80) NOT NULL,
    owner text NOT NULL,
    payload jsonb NOT NULL,
    errors jsonb NOT NULL,
    mode text NOT NULL,
    confirmed boolean DEFAULT false NOT NULL
);


--
-- Name: login_attempts; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.login_attempts (
    bucket character varying(64) NOT NULL,
    count integer NOT NULL,
    reset_at bigint NOT NULL
);


--
-- Name: period_timings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.period_timings (
    period_id character varying(80) NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    timing_template_id character varying(500) NOT NULL,
    period_name character varying(500) NOT NULL,
    start_time time without time zone NOT NULL,
    end_time time without time zone NOT NULL,
    teaching_allowed boolean NOT NULL
);


--
-- Name: rooms; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.rooms (
    room_id character varying(80) NOT NULL,
    room_name character varying(500) NOT NULL,
    room_type character varying(500) NOT NULL,
    department_code character varying(500) NOT NULL,
    capacity integer NOT NULL,
    building character varying(500),
    floor character varying(500),
    shared_resource boolean NOT NULL,
    equipment jsonb,
    status character varying(500) NOT NULL,
    CONSTRAINT rooms_capacity_check CHECK ((capacity > 0)),
    CONSTRAINT rooms_room_type_check CHECK (((room_type)::text = ANY ((ARRAY['Classroom'::character varying, 'Laboratory'::character varying, 'Seminar'::character varying, 'Studio'::character varying, 'Other'::character varying])::text[]))),
    CONSTRAINT rooms_status_check CHECK (((status)::text = ANY ((ARRAY['Active'::character varying, 'Archived'::character varying])::text[])))
);


--
-- Name: sections; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sections (
    section_id character varying(80) NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    department_code character varying(500) NOT NULL,
    semester_number integer NOT NULL,
    section_name character varying(500) NOT NULL,
    student_strength integer NOT NULL,
    preferred_room_id character varying(80),
    class_incharge_id character varying(80),
    status character varying(500) NOT NULL,
    CONSTRAINT sections_semester_number_check CHECK ((semester_number > 0)),
    CONSTRAINT sections_status_check CHECK (((status)::text = ANY ((ARRAY['Active'::character varying, 'Archived'::character varying])::text[]))),
    CONSTRAINT sections_student_strength_check CHECK ((student_strength > 0))
);


--
-- Name: sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sessions (
    digest character varying(64) NOT NULL,
    user_id character varying(80) NOT NULL,
    csrf character varying(100) NOT NULL,
    expires bigint NOT NULL
);


--
-- Name: student_groups; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.student_groups (
    group_id character varying(80) NOT NULL,
    section_id character varying(80) NOT NULL,
    batch_name character varying(500) NOT NULL,
    batch_strength integer NOT NULL,
    group_type character varying(500) NOT NULL,
    partition_id character varying(500) NOT NULL,
    CONSTRAINT student_groups_batch_strength_check CHECK ((batch_strength > 0)),
    CONSTRAINT student_groups_group_type_check CHECK (((group_type)::text = ANY ((ARRAY['Partition'::character varying, 'Elective'::character varying])::text[])))
);


--
-- Name: subjects; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subjects (
    subject_code character varying(80) NOT NULL,
    subject_name character varying(500) NOT NULL,
    department_code character varying(500) NOT NULL,
    semester_number integer NOT NULL,
    subject_type character varying(500) NOT NULL,
    credits integer,
    status character varying(500) NOT NULL,
    CONSTRAINT subjects_credits_check CHECK ((credits >= 0)),
    CONSTRAINT subjects_semester_number_check CHECK ((semester_number > 0)),
    CONSTRAINT subjects_status_check CHECK (((status)::text = ANY ((ARRAY['Active'::character varying, 'Archived'::character varying])::text[]))),
    CONSTRAINT subjects_subject_type_check CHECK (((subject_type)::text = ANY ((ARRAY['Theory'::character varying, 'Laboratory'::character varying, 'Tutorial'::character varying, 'Elective'::character varying, 'Project'::character varying, 'Seminar'::character varying, 'Placement'::character varying, 'Mandatory'::character varying, 'Non-credit'::character varying])::text[])))
);


--
-- Name: teaching_requirements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.teaching_requirements (
    requirement_id character varying(80) NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    subject_code character varying(80) NOT NULL,
    section_id character varying(80) NOT NULL,
    student_group_id character varying(80),
    session_type character varying(500) NOT NULL,
    sessions_per_week integer NOT NULL,
    session_duration_minutes integer NOT NULL,
    semester_required_minutes integer NOT NULL,
    required_room_type character varying(500) NOT NULL,
    max_sessions_per_day integer,
    daily_limit_mandatory boolean NOT NULL,
    required_equipment jsonb,
    min_teaching_days integer,
    CONSTRAINT teaching_requirements_max_sessions_per_day_check CHECK ((max_sessions_per_day > 0)),
    CONSTRAINT teaching_requirements_min_teaching_days_check CHECK ((min_teaching_days > 0)),
    CONSTRAINT teaching_requirements_required_room_type_check CHECK (((required_room_type)::text = ANY ((ARRAY['Classroom'::character varying, 'Laboratory'::character varying, 'Seminar'::character varying, 'Studio'::character varying, 'Other'::character varying])::text[]))),
    CONSTRAINT teaching_requirements_semester_required_minutes_check CHECK ((semester_required_minutes > 0)),
    CONSTRAINT teaching_requirements_session_duration_minutes_check CHECK ((session_duration_minutes > 0)),
    CONSTRAINT teaching_requirements_session_type_check CHECK (((session_type)::text = ANY ((ARRAY['Theory'::character varying, 'Laboratory'::character varying, 'Tutorial'::character varying, 'Other'::character varying])::text[]))),
    CONSTRAINT teaching_requirements_sessions_per_week_check CHECK ((sessions_per_week > 0))
);


--
-- Name: teaching_sessions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.teaching_sessions (
    version_id text NOT NULL,
    session_id text NOT NULL,
    requirement_id character varying(80) NOT NULL,
    room_id character varying(80) NOT NULL,
    day date NOT NULL,
    start_min integer NOT NULL,
    end_min integer NOT NULL,
    faculty_ids jsonb NOT NULL,
    locked boolean DEFAULT false NOT NULL,
    completed boolean DEFAULT false NOT NULL,
    recovery boolean DEFAULT false NOT NULL,
    CONSTRAINT teaching_sessions_check CHECK (((start_min >= 0) AND (end_min <= 1440) AND (end_min > start_min)))
);


--
-- Name: timetable_versions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.timetable_versions (
    id text NOT NULL,
    job_id text NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    mode text NOT NULL,
    algorithm text NOT NULL,
    status text NOT NULL,
    parent_id text,
    revision bigint NOT NULL,
    metrics jsonb NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    published_at timestamp with time zone
);


--
-- Name: timetable_versions_revision_seq; Type: SEQUENCE; Schema: public; Owner: -
--

CREATE SEQUENCE public.timetable_versions_revision_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: timetable_versions_revision_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: -
--

ALTER SEQUENCE public.timetable_versions_revision_seq OWNED BY public.timetable_versions.revision;


--
-- Name: users; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.users (
    id character varying(80) NOT NULL,
    password_hash text NOT NULL,
    role character varying(30) DEFAULT 'admin'::character varying NOT NULL
);


--
-- Name: working_days; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.working_days (
    rule_id character varying(80) NOT NULL,
    academic_term_id character varying(80) NOT NULL,
    weekday integer NOT NULL,
    pattern character varying(500) NOT NULL,
    reference_date date,
    timing_template_id character varying(500) NOT NULL,
    CONSTRAINT working_days_pattern_check CHECK (((pattern)::text = ANY ((ARRAY['Weekly'::character varying, 'Alternate'::character varying])::text[]))),
    CONSTRAINT working_days_weekday_check CHECK (((weekday >= 0) AND (weekday <= 6)))
);


--
-- Name: audit_logs id; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs ALTER COLUMN id SET DEFAULT nextval('public.audit_logs_id_seq'::regclass);


--
-- Name: timetable_versions revision; Type: DEFAULT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.timetable_versions ALTER COLUMN revision SET DEFAULT nextval('public.timetable_versions_revision_seq'::regclass);


--
-- Name: academic_terms academic_terms_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_terms
    ADD CONSTRAINT academic_terms_pkey PRIMARY KEY (academic_term_id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: app_settings app_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.app_settings
    ADD CONSTRAINT app_settings_pkey PRIMARY KEY (id);


--
-- Name: audit_logs audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_pkey PRIMARY KEY (id);


--
-- Name: calendar_connections calendar_connections_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calendar_connections
    ADD CONSTRAINT calendar_connections_pkey PRIMARY KEY (owner);


--
-- Name: calendar_events calendar_events_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calendar_events
    ADD CONSTRAINT calendar_events_pkey PRIMARY KEY (event_id);


--
-- Name: day_overrides day_overrides_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.day_overrides
    ADD CONSTRAINT day_overrides_pkey PRIMARY KEY (override_id);


--
-- Name: external_event_mappings external_event_mappings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.external_event_mappings
    ADD CONSTRAINT external_event_mappings_pkey PRIMARY KEY (owner, calendar_id, local_id);


--
-- Name: faculty_allocations faculty_allocations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_allocations
    ADD CONSTRAINT faculty_allocations_pkey PRIMARY KEY (allocation_id);


--
-- Name: faculty_availability faculty_availability_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_availability
    ADD CONSTRAINT faculty_availability_pkey PRIMARY KEY (availability_id);


--
-- Name: faculty faculty_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty
    ADD CONSTRAINT faculty_pkey PRIMARY KEY (faculty_id);


--
-- Name: fixed_sessions fixed_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fixed_sessions
    ADD CONSTRAINT fixed_sessions_pkey PRIMARY KEY (fixed_id);


--
-- Name: generation_jobs generation_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_jobs
    ADD CONSTRAINT generation_jobs_pkey PRIMARY KEY (id);


--
-- Name: group_conflicts group_conflicts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_conflicts
    ADD CONSTRAINT group_conflicts_pkey PRIMARY KEY (conflict_id);


--
-- Name: imports imports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.imports
    ADD CONSTRAINT imports_pkey PRIMARY KEY (id);


--
-- Name: login_attempts login_attempts_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.login_attempts
    ADD CONSTRAINT login_attempts_pkey PRIMARY KEY (bucket);


--
-- Name: period_timings period_timings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_timings
    ADD CONSTRAINT period_timings_pkey PRIMARY KEY (period_id);


--
-- Name: rooms rooms_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.rooms
    ADD CONSTRAINT rooms_pkey PRIMARY KEY (room_id);


--
-- Name: sections sections_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sections
    ADD CONSTRAINT sections_pkey PRIMARY KEY (section_id);


--
-- Name: sessions sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_pkey PRIMARY KEY (digest);


--
-- Name: student_groups student_groups_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_groups
    ADD CONSTRAINT student_groups_pkey PRIMARY KEY (group_id);


--
-- Name: subjects subjects_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subjects
    ADD CONSTRAINT subjects_pkey PRIMARY KEY (subject_code);


--
-- Name: teaching_requirements teaching_requirements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_requirements
    ADD CONSTRAINT teaching_requirements_pkey PRIMARY KEY (requirement_id);


--
-- Name: teaching_sessions teaching_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_sessions
    ADD CONSTRAINT teaching_sessions_pkey PRIMARY KEY (version_id, session_id);


--
-- Name: timetable_versions timetable_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.timetable_versions
    ADD CONSTRAINT timetable_versions_pkey PRIMARY KEY (id);


--
-- Name: timetable_versions timetable_versions_revision_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.timetable_versions
    ADD CONSTRAINT timetable_versions_revision_key UNIQUE (revision);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: working_days working_days_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.working_days
    ADD CONSTRAINT working_days_pkey PRIMARY KEY (rule_id);


--
-- Name: calendar_external_reference; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX calendar_external_reference ON public.calendar_events USING btree (academic_term_id, external_id);


--
-- Name: events_term_dates; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX events_term_dates ON public.calendar_events USING btree (academic_term_id, start_date, end_date);


--
-- Name: fixed_sessions_by_term; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX fixed_sessions_by_term ON public.fixed_sessions USING btree (academic_term_id, requirement_id);


--
-- Name: one_active_term; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX one_active_term ON public.academic_terms USING btree (status) WHERE ((status)::text = 'Active'::text);


--
-- Name: published_version; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX published_version ON public.timetable_versions USING btree (academic_term_id, mode) WHERE (status = 'Published'::text);


--
-- Name: queued_jobs; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX queued_jobs ON public.generation_jobs USING btree (status, created_at);


--
-- Name: sessions_by_day; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX sessions_by_day ON public.teaching_sessions USING btree (version_id, day);


--
-- Name: term_requirements; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX term_requirements ON public.teaching_requirements USING btree (academic_term_id, section_id);


--
-- Name: unique_allocation; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX unique_allocation ON public.faculty_allocations USING btree (requirement_id, faculty_id);


--
-- Name: unique_weekday; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX unique_weekday ON public.working_days USING btree (academic_term_id, weekday);


--
-- Name: calendar_connections calendar_connections_owner_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calendar_connections
    ADD CONSTRAINT calendar_connections_owner_fkey FOREIGN KEY (owner) REFERENCES public.users(id);


--
-- Name: calendar_events calendar_events_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.calendar_events
    ADD CONSTRAINT calendar_events_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: day_overrides day_overrides_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.day_overrides
    ADD CONSTRAINT day_overrides_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: external_event_mappings external_event_mappings_owner_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.external_event_mappings
    ADD CONSTRAINT external_event_mappings_owner_fkey FOREIGN KEY (owner) REFERENCES public.users(id);


--
-- Name: faculty_allocations faculty_allocations_faculty_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_allocations
    ADD CONSTRAINT faculty_allocations_faculty_id_fkey FOREIGN KEY (faculty_id) REFERENCES public.faculty(faculty_id);


--
-- Name: faculty_allocations faculty_allocations_requirement_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_allocations
    ADD CONSTRAINT faculty_allocations_requirement_id_fkey FOREIGN KEY (requirement_id) REFERENCES public.teaching_requirements(requirement_id);


--
-- Name: faculty_availability faculty_availability_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_availability
    ADD CONSTRAINT faculty_availability_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: faculty_availability faculty_availability_faculty_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.faculty_availability
    ADD CONSTRAINT faculty_availability_faculty_id_fkey FOREIGN KEY (faculty_id) REFERENCES public.faculty(faculty_id);


--
-- Name: fixed_sessions fixed_sessions_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fixed_sessions
    ADD CONSTRAINT fixed_sessions_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: fixed_sessions fixed_sessions_requirement_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fixed_sessions
    ADD CONSTRAINT fixed_sessions_requirement_id_fkey FOREIGN KEY (requirement_id) REFERENCES public.teaching_requirements(requirement_id);


--
-- Name: fixed_sessions fixed_sessions_room_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.fixed_sessions
    ADD CONSTRAINT fixed_sessions_room_id_fkey FOREIGN KEY (room_id) REFERENCES public.rooms(room_id);


--
-- Name: generation_jobs generation_jobs_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_jobs
    ADD CONSTRAINT generation_jobs_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: generation_jobs generation_jobs_owner_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.generation_jobs
    ADD CONSTRAINT generation_jobs_owner_fkey FOREIGN KEY (owner) REFERENCES public.users(id);


--
-- Name: group_conflicts group_conflicts_conflicted_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_conflicts
    ADD CONSTRAINT group_conflicts_conflicted_group_id_fkey FOREIGN KEY (conflicted_group_id) REFERENCES public.student_groups(group_id);


--
-- Name: group_conflicts group_conflicts_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.group_conflicts
    ADD CONSTRAINT group_conflicts_group_id_fkey FOREIGN KEY (group_id) REFERENCES public.student_groups(group_id);


--
-- Name: imports imports_owner_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.imports
    ADD CONSTRAINT imports_owner_fkey FOREIGN KEY (owner) REFERENCES public.users(id);


--
-- Name: period_timings period_timings_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.period_timings
    ADD CONSTRAINT period_timings_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: sections sections_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sections
    ADD CONSTRAINT sections_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: sections sections_class_incharge_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sections
    ADD CONSTRAINT sections_class_incharge_id_fkey FOREIGN KEY (class_incharge_id) REFERENCES public.faculty(faculty_id);


--
-- Name: sections sections_preferred_room_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sections
    ADD CONSTRAINT sections_preferred_room_id_fkey FOREIGN KEY (preferred_room_id) REFERENCES public.rooms(room_id);


--
-- Name: sessions sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sessions
    ADD CONSTRAINT sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.users(id);


--
-- Name: student_groups student_groups_section_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_groups
    ADD CONSTRAINT student_groups_section_id_fkey FOREIGN KEY (section_id) REFERENCES public.sections(section_id);


--
-- Name: teaching_requirements teaching_requirements_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_requirements
    ADD CONSTRAINT teaching_requirements_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: teaching_requirements teaching_requirements_section_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_requirements
    ADD CONSTRAINT teaching_requirements_section_id_fkey FOREIGN KEY (section_id) REFERENCES public.sections(section_id);


--
-- Name: teaching_requirements teaching_requirements_student_group_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_requirements
    ADD CONSTRAINT teaching_requirements_student_group_id_fkey FOREIGN KEY (student_group_id) REFERENCES public.student_groups(group_id);


--
-- Name: teaching_requirements teaching_requirements_subject_code_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_requirements
    ADD CONSTRAINT teaching_requirements_subject_code_fkey FOREIGN KEY (subject_code) REFERENCES public.subjects(subject_code);


--
-- Name: teaching_sessions teaching_sessions_requirement_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_sessions
    ADD CONSTRAINT teaching_sessions_requirement_id_fkey FOREIGN KEY (requirement_id) REFERENCES public.teaching_requirements(requirement_id);


--
-- Name: teaching_sessions teaching_sessions_room_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_sessions
    ADD CONSTRAINT teaching_sessions_room_id_fkey FOREIGN KEY (room_id) REFERENCES public.rooms(room_id);


--
-- Name: teaching_sessions teaching_sessions_version_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teaching_sessions
    ADD CONSTRAINT teaching_sessions_version_id_fkey FOREIGN KEY (version_id) REFERENCES public.timetable_versions(id);


--
-- Name: timetable_versions timetable_versions_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.timetable_versions
    ADD CONSTRAINT timetable_versions_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- Name: timetable_versions timetable_versions_job_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.timetable_versions
    ADD CONSTRAINT timetable_versions_job_id_fkey FOREIGN KEY (job_id) REFERENCES public.generation_jobs(id);


--
-- Name: timetable_versions timetable_versions_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.timetable_versions
    ADD CONSTRAINT timetable_versions_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.timetable_versions(id);


--
-- Name: working_days working_days_academic_term_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.working_days
    ADD CONSTRAINT working_days_academic_term_id_fkey FOREIGN KEY (academic_term_id) REFERENCES public.academic_terms(academic_term_id);


--
-- PostgreSQL database dump complete
--

\unrestrict GBxXTeKXkafW3lViaASuTEdxH40J8QoV0hbQmc9XhCWt9tBX6nP4HaSkTfIOP4B

