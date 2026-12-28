-- Records that arrived with no patient ID, one row per file.
SELECT
    file_name AS issue_id,
    vendor,
    COUNT(*) || ' record(s) in ' || file_name || ' have no patient ID (lines '
        || GROUP_CONCAT(line_number, ', ') || ')' AS summary
FROM records
WHERE patient_id = ''
GROUP BY file_name, vendor;
