-- Files that came in after their due time, or are past due and never came.
SELECT
    file_name AS issue_id,
    vendor,
    CASE
        WHEN received_at = '' THEN file_name || ' was due ' || due_at || ' and has not arrived'
        ELSE file_name || ' was due ' || due_at || ' and arrived ' || received_at
    END AS summary
FROM schedule
WHERE (received_at <> '' AND received_at > due_at)
   OR (received_at = '' AND due_at < :now);
