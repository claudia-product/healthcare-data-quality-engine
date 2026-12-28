-- The same prescriber (same NPI) listed under more than one prescriber ID.
SELECT
    prescriber_npi AS issue_id,
    GROUP_CONCAT(DISTINCT vendor) AS vendor,
    'NPI ' || prescriber_npi || ' has ' || COUNT(DISTINCT prescriber_id)
        || ' prescriber IDs: ' || GROUP_CONCAT(DISTINCT prescriber_id) AS summary
FROM records
WHERE prescriber_npi <> ''
GROUP BY prescriber_npi
HAVING COUNT(DISTINCT prescriber_id) > 1;
