"""AirTrack Lite: Asiana -> Korean Air succession through the real Lite routes (Flask test client, throwaway SQLite).
Run: python3 tests/test_lite_succession.py [app_dir]  (needs Flask, Flask-SQLAlchemy, SQLAlchemy, pytz)."""
import hashlib
import sys
import tempfile
import unittest
from datetime import datetime as D
from pathlib import Path

APP = (Path(sys.argv.pop(1)) if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir()
       else Path(__file__).resolve().parents[1] / "app").resolve()
import os  # noqa: E402
# Lite's routes/ and utils/ are namespace packages (no __init__.py); a regular package of the same name elsewhere on
# sys.path (e.g. PYTHONPATH=/app in another AirTrack container) would win. Keep only this app plus the stdlib/venv.
_foreign = {str(Path(x).resolve()) for x in os.environ.get("PYTHONPATH", "").split(os.pathsep) if x}
sys.path[:] = [str(APP)] + [x for x in sys.path if x and str(Path(x).resolve()) not in _foreign
                            and str(Path(x).resolve()) != str(Path.cwd().resolve())]
TMP = Path(tempfile.mkdtemp())

from flask import Blueprint, Flask  # noqa: E402
from sqlalchemy import text  # noqa: E402

from extensions import db  # noqa: E402
import utils.airline_succession as S  # noqa: E402
import routes.add_aircraft_routes as ADD  # noqa: E402
import routes.edit_aircraft_routes as EDIT  # noqa: E402
import routes.flight_history_routes as FH  # noqa: E402

for m in (ADD, EDIT, FH, S):
    assert Path(m.__file__).resolve().is_relative_to(APP), f"wrong module imported: {m.__file__}"
print("handlers", {m.__name__: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()[:8] for m in (ADD, EDIT, FH, S)},
      file=sys.stderr)

BEFORE = D(2026, 12, 16, 12, 59, 59)   # 23:59:59 Sydney on the 16th
AT = D(2026, 12, 16, 13, 0, 0)         # 00:00 Sydney on the 17th = cutoff


def pin(fixed):
    class Clock(D):
        @classmethod
        def utcnow(cls):
            return fixed

        @classmethod
        def now(cls, tz=None):
            return fixed      # Lite's container runs on UTC; stored "now" equals the pinned instant
    return Clock


SCHEMA = [
    "CREATE TABLE airlines (AirlineID INTEGER PRIMARY KEY, AirlineName TEXT)",
    "CREATE TABLE aircraft (AircraftID INTEGER PRIMARY KEY AUTOINCREMENT, AirlineID INTEGER, FlightNumber TEXT, Registration TEXT, "
    "Aircraft_Type TEXT, Departure TEXT, Arrival TEXT, Country_of_Reg TEXT, Spotted_At TEXT, First_Sighted TEXT, Aircraft_Updated TEXT, "
    "Times_Seen INTEGER)",
    "CREATE TABLE flights (FlightID INTEGER PRIMARY KEY AUTOINCREMENT, AircraftID INTEGER, AirlineID INTEGER, FlightNumber TEXT, "
    "Registration TEXT, Aircraft_Type TEXT, Departure TEXT, Arrival TEXT, Country_of_Reg TEXT, Timestamp TEXT, Spotted_At TEXT)",
]


class LiteRoutes(unittest.TestCase):
    def setUp(self):
        (TMP / "lite.db").unlink(missing_ok=True)
        S._owners_ready["ok"] = False
        app = Flask(__name__, template_folder=str(APP / "templates"))
        app.config.update(SECRET_KEY="t", SQLALCHEMY_DATABASE_URI=f"sqlite:///{TMP / 'lite.db'}")
        db.init_app(app)
        for bp in (ADD.add_aircraft_bp, EDIT.edit_aircraft_bp, FH.flight_history_bp):
            app.register_blueprint(bp)
        stub = Blueprint("aircraft", __name__)
        stub.add_url_rule("/aircraft_table", "aircraft_table", lambda: "ok")
        app.register_blueprint(stub)
        self.app, self.c = app, app.test_client()
        with app.app_context():
            for st in SCHEMA:
                db.session.execute(text(st))
            db.session.execute(text("INSERT INTO airlines VALUES (10,'Asiana Airlines'),(20,'Korean Air'),(30,'Qantas')"))
            db.session.execute(text("INSERT INTO aircraft (AircraftID, AirlineID, Registration, First_Sighted, Times_Seen) VALUES "
                                    "(1,10,'HL7789','2024-03-05 01:00:00',4),(3,30,'VH-OQA','2025-01-01 00:00:00',1)"))
            db.session.commit()
        self.real = (ADD.datetime, EDIT.datetime, FH.datetime)

    def tearDown(self):
        ADD.datetime, EDIT.datetime, FH.datetime = self.real

    def clock(self, fixed):
        ADD.datetime = EDIT.datetime = FH.datetime = pin(fixed)

    def q(self, sql):
        with self.app.app_context():
            try:
                return [tuple(r) for r in db.session.execute(text(sql))]
            except Exception:  # noqa: BLE001
                db.session.rollback()
                return None

    def owners(self, ac=1):
        return self.q(f"SELECT AirlineID, airline_name_snapshot, From_Date, To_Date FROM aircraft_owners WHERE AircraftID={ac} ORDER BY OwnerID")

    # Record again ------------------------------------------------------------
    def test_record_before_cutoff_unchanged_no_table(self):
        self.clock(BEFORE)
        self.c.get("/add_flight_history/1")
        self.assertEqual(self.q("SELECT AirlineID, Timestamp FROM flights"), [(10, "2026-12-16 12:59:59")])
        self.assertEqual(self.q("SELECT AirlineID FROM aircraft WHERE AircraftID=1"), [(10,)])
        self.assertIsNone(self.owners(), "no transition -> no ownership table created")

    def test_record_at_cutoff_preserves_asiana_period_and_is_idempotent(self):
        self.clock(AT)
        self.c.get("/add_flight_history/1")
        self.assertEqual(self.q("SELECT AirlineID, Timestamp FROM flights"), [(20, "2026-12-16 13:00:00")], "stored time unchanged")
        self.assertEqual(self.q("SELECT AirlineID, Registration, First_Sighted, Times_Seen FROM aircraft WHERE AircraftID=1"),
                         [(20, "HL7789", "2024-03-05 01:00:00", 4)], "identity/first sighted/counter kept")
        self.assertEqual(self.owners(), [(10, "Asiana Airlines", None, "2026-12-17"), (20, "Korean Air", "2026-12-17", None)],
                         "Asiana start unknown (NULL), closed on the event date")
        self.clock(D(2026, 12, 18, 2, 0))
        self.c.get("/add_flight_history/1")
        self.assertEqual(len(self.owners()), 2, "repeat receipt: no duplicate periods")
        self.assertEqual(self.q("SELECT AirlineID FROM flights ORDER BY FlightID"), [(20,), (20,)])

    def test_unrelated_airline_untouched(self):
        self.clock(AT)
        self.c.get("/add_flight_history/3")
        self.assertEqual(self.q("SELECT AirlineID FROM flights"), [(30,)])
        self.assertIsNone(self.owners(3))

    def test_near_match_names_inactive(self):
        with self.app.app_context():
            db.session.execute(text("UPDATE airlines SET AirlineName='Asiana Airlines Cargo' WHERE AirlineID=10"))
            db.session.commit()
        self.clock(AT)
        self.c.get("/add_flight_history/1")
        self.assertEqual(self.q("SELECT AirlineID FROM flights"), [(10,)])

    def test_failure_rolls_back(self):
        with self.app.app_context():
            db.session.execute(text("DROP TABLE flights"))
            db.session.commit()
        self.clock(AT)
        self.c.get("/add_flight_history/1")
        self.assertEqual(self.q("SELECT AirlineID FROM aircraft WHERE AircraftID=1"), [(10,)])
        self.assertIn(self.owners(), (None, []), "no ownership rows survive the rollback")

    # Edit: save as new flight --------------------------------------------------
    def edit(self, ac, airline, new=True):
        return self.c.post(f"/edit_aircraft/{ac}", data={"Registration": "HL7789", "AirlineID": str(airline),
                                                         "save_as_new_flight": "true" if new else "false"})

    def test_edit_new_flight_kept_operator_transitions(self):
        self.clock(AT)
        self.edit(1, 10)
        self.assertEqual(self.q("SELECT AirlineID, Timestamp FROM flights"), [(20, "2026-12-16 13:00:00")], "flight now carries AirlineID")
        self.assertEqual(self.q("SELECT AirlineID FROM aircraft WHERE AircraftID=1"), [(20,)])
        self.assertEqual([r[0] for r in self.owners()], [10, 20])

    def test_edit_new_flight_before_cutoff_and_explicit_choice(self):
        self.clock(BEFORE)
        self.edit(1, 10)
        self.assertEqual(self.q("SELECT AirlineID FROM flights"), [(10,)])
        self.clock(AT)
        self.edit(1, 30)                     # user explicitly picked another operator: respected
        self.assertEqual(self.q("SELECT AirlineID FROM flights ORDER BY FlightID"), [(10,), (30,)])
        self.assertIsNone(self.owners())

    # Add --------------------------------------------------------------------
    def add(self, reg, airline):
        r = self.c.post("/aircraft/new", data={"Registration": reg, "AirlineID": str(airline)})
        self.assertEqual(r.status_code, 302)
        return self.q(f"SELECT AirlineID, First_Sighted FROM aircraft WHERE Registration='{reg}'")[0]

    def test_add_before_and_at_cutoff(self):
        self.clock(BEFORE)
        self.assertEqual(self.add("HL8001", 10), (10, "2026-12-16 12:59:59"))
        self.clock(AT)
        self.assertEqual(self.add("HL8002", 10), (20, "2026-12-16 13:00:00"))
        self.assertEqual(self.add("HL8003", 20)[0], 20)
        self.assertEqual(self.add("VH-XYZ", 30)[0], 30)


if __name__ == "__main__":
    unittest.main(verbosity=1)
