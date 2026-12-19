# File History: app/utils/airline_succession.py
Journal Revision: 1
Last Updated: 2026-12-19

## Current State
Date-effective airline succession for NEW sightings, ported from AirTrack-Logbook (AirChat 7838/7840/7873). Rule file `app/utils/airline_successions.json`: Asiana Airlines -> Korean Air from 2026-12-17 00:00 Australia/Sydney (2026-12-16 13:00 UTC).
INACTIVE unless matched locally: the rule carries exact names only (no AirlineIDs). It applies only where exactly one airline is named 'Asiana Airlines' or 'Asiana Airlines (merged into Korean Air)' and exactly one is 'Korean Air' (case and spacing normalized; no prefix or fuzzy matching).
Lite has no sighting-date field, so the event is the moment of entry, compared as `datetime.utcnow()` (container-timezone independent). Stored values keep Lite's existing semantics.
Hooked: Add (resolve), Record again (`/add_flight_history/<id>`, transition), Edit with "save as new flight" (transition when the form kept the current operator, otherwise resolve). That flight insert now also stores AirlineID.
Minimal migration: the ownership-period table `aircraft_owners` is created by `mariadb-init/init.sql` on new installs, and by `ensure_owners_table()` on existing installs. It is created only when a transition is about to be written, before any write in that request (MariaDB DDL commits implicitly), and never alters existing tables or rows. Because Lite kept no ownership history, the first transition records the predecessor period as closed with an UNKNOWN start (From_Date NULL; First_Sighted is not an ownership date) and To = the event's Sydney date, then opens the successor period. Concurrency: the transition locks the aircraft row (SELECT ... FOR UPDATE) and re-reads its operator; a request that loses the race records its sighting under the new airline and writes nothing. Idempotent.

## Known Issues and Future Work
Not deployed to any install by this change; installs receive it on their next normal update. Raw SQL imports are not covered.

## Entry Log
- 2026-12-19: Created. tests/test_lite_succession.py 8 OK (node158 Python 3.11 runtime, throwaway SQLite, module paths asserted).
- 2026-12-19 r2 (Bob 7879): predecessor start recorded as unknown (From_Date NULL; table allows NULL); row lock + re-read prevents duplicate periods from simultaneous first sightings. tests/test_lite_concurrency_mariadb.py on an isolated MariaDB 11.4: the previous module reproduced duplicates (control), this one passes. Route tests 8 OK on Lite's pinned Flask 3.1.3 / Flask-SQLAlchemy 3.0.3.
- 2026-12-20 duplicate-period guard (AirChat 7881): the transition locks the aircraft row (SELECT ... FOR UPDATE) and re-reads its operator in the write transaction; if it already moved (or the caller's value is stale) the sighting is recorded under the current airline and nothing is written. tests/test_succession_concurrency_mariadb.py on an isolated MariaDB 11.4: two stale readers, first-writer rollback, unrelated operator preserved; the previous module reproduced duplicates (control).
