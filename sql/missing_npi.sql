-- Records with no prescriber NPI, one row per file.
SELECT
    file_name AS issue_id,
    vendor,
    COUNT(*) || ' record(s) in ' || file_name || ' have no prescriber NPI (lines '
        || GROUP_CONCAT(line_number, ', ') || ')' AS summary
FROM records
WHERE prescriber_npi IS NULL OR TRIM(prescriber_npi) = ''
GROUP BY file_name, vendor;
