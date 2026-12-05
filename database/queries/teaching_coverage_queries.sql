SELECT v.revision, r.requirement_id, CASE WHEN v.mode='weekly' THEN r.sessions_per_week*r.session_duration_minutes ELSE r.semester_required_minutes END AS required_minutes, COALESCE(SUM(e.end_min-e.start_min),0) AS scheduled_minutes
FROM timetable_versions v JOIN teaching_requirements r USING(academic_term_id)
LEFT JOIN teaching_sessions e ON e.requirement_id=r.requirement_id AND e.version_id=v.id
GROUP BY v.revision,v.mode,r.requirement_id ORDER BY v.revision,r.requirement_id;
