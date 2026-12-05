SELECT academic_term_id, event_name, start_date, end_date, category FROM calendar_events WHERE approval='Approved' AND blocks_regular_classes ORDER BY start_date;
