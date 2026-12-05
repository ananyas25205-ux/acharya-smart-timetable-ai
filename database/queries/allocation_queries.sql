SELECT a.faculty_id, r.section_id, r.subject_code, a.assignment_role FROM faculty_allocations a JOIN teaching_requirements r USING (requirement_id) ORDER BY a.faculty_id, r.section_id;
