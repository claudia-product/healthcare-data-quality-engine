-- Files that could not be loaded at all.
SELECT file_name AS issue_id, vendor, file_name || ': ' || problem AS summary
FROM file_errors;
