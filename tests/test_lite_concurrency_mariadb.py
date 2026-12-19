"""Two simultaneous first transitions of the same Asiana aircraft on a real MariaDB (isolated, throwaway).
Run: LITE_TEST_MARIADB_URL=mysql+pymysql://root:pw@127.0.0.1:PORT/t python3 tests/test_lite_concurrency_mariadb.py [app_dir]
Skipped unless LITE_TEST_MARIADB_URL is set. Expect: one closed Asiana period, one open Korean Air period."""
import importlib.util
import os
import sys
import threading
import time
import unittest
from datetime import datetime
from pathlib import Path

APP = (Path(sys.argv.pop(1)) if len(sys.argv) > 1 and Path(sys.argv[1]).is_dir()
       else Path(__file__).resolve().parents[1] / "app").resolve()
MODULE = Path(os.environ.get("LITE_SUCCESSION_MODULE", APP / "utils" / "airline_succession.py"))
URL = os.environ.get("LITE_TEST_MARIADB_URL")

from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

AT = datetime(2026, 12, 16, 13, 0, 0)


def load(path):
    spec = importlib.util.spec_from_file_location("lite_succ_" + str(abs(hash(path))), path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@unittest.skipUnless(URL, "LITE_TEST_MARIADB_URL not set")
class Concurrent(unittest.TestCase):
    def setUp(self):
        self.S = load(MODULE)
        self.rules = self.S.load_rules(APP / "utils" / "airline_successions.json")
        self.eng = create_engine(URL, pool_size=4)
        with self.eng.begin() as c:
            for t in ("aircraft_owners", "flights", "aircraft", "airlines"):
                c.execute(text(f"DROP TABLE IF EXISTS {t}"))
            c.execute(text("CREATE TABLE airlines (AirlineID INT PRIMARY KEY, AirlineName VARCHAR(255)) ENGINE=InnoDB"))
            c.execute(text("CREATE TABLE aircraft (AircraftID INT PRIMARY KEY, AirlineID INT, Registration VARCHAR(20), "
                           "First_Sighted DATETIME) ENGINE=InnoDB"))
            c.execute(text("CREATE TABLE flights (FlightID INT AUTO_INCREMENT PRIMARY KEY, AircraftID INT, AirlineID INT, "
                           "Timestamp DATETIME) ENGINE=InnoDB"))
            c.execute(text("INSERT INTO airlines VALUES (10,'Asiana Airlines'),(20,'Korean Air')"))
            c.execute(text("INSERT INTO aircraft VALUES (1,10,'HL7789','2024-03-05 01:00:00')"))
        self.S._owners_ready["ok"] = False

    def worker(self, barrier, out, i):
        with Session(self.eng) as s:
            barrier.wait()
            got = self.S.apply_operator_succession(s, 1, 10, AT, self.rules)   # both callers read Asiana before the move
            time.sleep(0.5)                                                      # hold the transaction open
            s.execute(text("INSERT INTO flights (AircraftID, AirlineID, Timestamp) VALUES (1, :a, :t)"), {"a": got, "t": AT})
            s.commit()
            out[i] = got

    def test_two_simultaneous_transitions(self):
        with Session(self.eng) as s:          # create the table up front so both workers race on the rows, not the DDL
            self.S.ensure_owners_table(s)
            s.commit()
        barrier, out = threading.Barrier(2), {}
        ts = [threading.Thread(target=self.worker, args=(barrier, out, i)) for i in range(2)]
        [t.start() for t in ts]
        [t.join(30) for t in ts]
        with self.eng.connect() as c:
            owners = [tuple(r) for r in c.execute(text("SELECT AirlineID, From_Date, To_Date FROM aircraft_owners ORDER BY OwnerID"))]
            flights = [r[0] for r in c.execute(text("SELECT AirlineID FROM flights"))]
            ac = c.execute(text("SELECT AirlineID FROM aircraft WHERE AircraftID=1")).scalar()
        print("owners", owners, "flights", flights, "results", out, file=sys.stderr)
        self.assertEqual(sorted(out.values()), [20, 20])
        self.assertEqual(ac, 20)
        self.assertEqual(flights, [20, 20])
        self.assertEqual(sum(1 for r in owners if r[0] == 20 and r[2] is None), 1, "exactly one open Korean Air period")
        self.assertEqual(sum(1 for r in owners if r[0] == 10), 1, "exactly one Asiana period")
        self.assertEqual(len(owners), 2)


if __name__ == "__main__":
    unittest.main(verbosity=1)
