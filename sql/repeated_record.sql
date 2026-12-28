-- The same vendor record sent more than once.
SELECT
    vendor || ':' || record_id AS issue_id,
    vendor,
    'Record ' || record_id || ' appears ' || COUNT(*) || ' times in '
        || GROUP_CONCAT(DISTINCT file_name) AS summary
FROM records
WHERE record_id <> ''
GROUP BY vendor, record_id
HAVING COUNT(*) > 1;
