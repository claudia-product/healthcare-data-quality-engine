# Handoff guide

## Each morning

1. Open the page and select **Check files again**.
2. Type your name. The buttons stay off until you do.
3. Read each waiting issue. Open the file and confirm the problem is real.
4. Select **Approve next step** if you agree with it, or **Reject** if you do not. Add a note.
5. Carry out the approved step yourself. The tool records decisions but does not act on them.

## If something looks wrong

| What you see | What to do |
|---|---|
| Unreadable file | The vendor may have changed its columns. Compare the file with `vendors.json`. |
| A late file has now arrived | Add its arrival time to `schedule.csv`, put the file in the folder, and check again. |
| A decision went back to waiting | The facts changed, such as more missing IDs. Review it again. |
| Claude could not answer | Use the standard explanation. Everything else still works. |

## Add a vendor

1. Add the vendor and its column names to `vendors.json`.
2. Name its files `vendor_YYYY-MM-DD.csv`.
3. Add each expected file to `schedule.csv`.

## Before real use

This is a demo. Real use would need sign-in, access controls, a shared database, backups, and a
privacy and security review, including whether any data may be sent to an AI provider.
