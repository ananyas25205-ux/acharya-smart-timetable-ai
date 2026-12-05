CREATE TABLE fixed_sessions (
    fixed_id varchar(80) PRIMARY KEY,
    academic_term_id varchar(80) NOT NULL REFERENCES academic_terms,
    requirement_id varchar(80) NOT NULL REFERENCES teaching_requirements,
    mode varchar(8) NOT NULL CHECK(mode IN ('Dated','Weekly')),
    specific_date date,
    weekday integer CHECK(weekday BETWEEN 0 AND 6),
    start_time time NOT NULL,
    room_id varchar(80) NOT NULL REFERENCES rooms,
    faculty_ids jsonb NOT NULL,
    CHECK((mode='Dated' AND specific_date IS NOT NULL AND weekday IS NULL) OR (mode='Weekly' AND specific_date IS NULL AND weekday IS NOT NULL))
);
CREATE INDEX fixed_sessions_by_term ON fixed_sessions(academic_term_id,requirement_id);
ALTER TABLE teaching_requirements ADD COLUMN min_teaching_days integer CHECK(min_teaching_days>0);
ALTER TABLE calendar_events ADD COLUMN created_at timestamptz NOT NULL DEFAULT now();
ALTER TABLE calendar_events ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();
