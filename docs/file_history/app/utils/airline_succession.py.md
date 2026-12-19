# File History: app/utils/airline_succession.py
Journal Revision: 1
Last Updated: 2026-12-19

## Current State
Date-effective airline succession for NEW sightings, ported from AirTrack-Logbook (AirChat 7838/7840/7873). Rule file `app/utils/airline_successions.json`: Asiana Airlines -> Korean Air from 2026-12-17 00:00 Australia/Sydney (2026-12-16 13:00 UTC).
INACTIVE unless matched locally: the rule carries exact names only (no AirlineIDs). It applies only where exactly one airline is named 'Asiana Airlines' or 'Asiana Airlines (merged into Korean Air)' and exactly one is 'Korean Air' (case and spacing normalized; no prefix or fuzzy matching).
Lite has no sighting-date field, so the event is the moment of entry, compared as `datetime.utcnow()` (container-timezone independent). Stored values keep Lite's existing semantics.
Hooked: Add (resolve), Record again (`/add_flight_history/<id>`, transition), Edit with "save as new flight" (transition when the form kept the current operator, otherwise resolve). That flight insert now also stores AirlineID.
Minimal migration: the ownership-period table `aircraft_owners` is created by `mariadb-init/init.sql` on new installs, and by `ensure_owners_table()` on existing installs. It is created only when a transition is about to be written, before any write in that request (MariaDB DDL commits implicitly), and never alters existing tables or rows. Because Lite kept no ownership history, the first transition records the predecessor period as closed (From = the aircraft's First_Sighted date, To = the event's Sydney date) and opens the successor period. Idempotent.

## Known Issues and Future Work
Not deployed to any install by this change; installs receive it on their next normal update. Raw SQL imports are not covered.

## Entry Log
- 2026-12-19: Created. tests/test_lite_succession.py 8 OK (node158 Python 3.11 runtime, throwaway SQLite, module paths asserted).
