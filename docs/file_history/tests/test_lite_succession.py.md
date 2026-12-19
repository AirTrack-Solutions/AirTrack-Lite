# File History: tests/test_lite_succession.py
Journal Revision: 1
Last Updated: 2026-12-19

## Current State
Drives the real Lite Add, Record again and Edit (save as new flight) routes with Flask's test client on a throwaway SQLite file, with the handlers' clock pinned at 12:59:59Z and 13:00:00Z (the cutoff). Cases: before the cutoff (no change, no table created); at the cutoff (Asiana period preserved and closed, Korean Air period opened, aircraft identity/First_Sighted/counter kept, stored time unchanged); repeat receipt (no duplicate periods); unrelated airline; near-match name inactive; rollback on failure; explicit other operator respected; edit flight rows carry AirlineID. Imports are isolated from foreign PYTHONPATH packages, and module paths are asserted.

## Entry Log
- 2026-12-19: Created (AirChat 7873). 8 OK.
- 2026-12-19: start date expectation is NULL (unknown). Companion tests/test_succession_concurrency_mariadb.py (skipped unless SUCCESSION_TEST_MARIADB_URL is set) runs two simultaneous transitions on a throwaway MariaDB.
