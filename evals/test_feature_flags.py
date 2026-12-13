import json
from pathlib import Path
import sqlite3
import unittest

PLUGIN = Path(__file__).resolve().parents[1] / "plugins/feature-flags"
FIXTURE = json.loads((PLUGIN / "fixtures/conformance.json").read_text())
SQL = (PLUGIN / "reference/schema.sql").read_text()


def statements():
    """Split the reference file into the schema and the resolve query."""
    ddl, _, resolve = SQL.partition("-- resolve(")
    return ddl, "SELECT" + resolve.split("SELECT", 1)[1]


def load():
    db = sqlite3.connect(":memory:")
    ddl, _ = statements()
    db.executescript(ddl)
    for name, role in FIXTURE["accounts"].items():
        db.execute("INSERT INTO account VALUES (?, ?)", (name, role == "admin"))
    for flag in FIXTURE["flags"]:
        db.execute("INSERT INTO flag VALUES (?, ?, ?, ?, ?)",
                   (flag["name"], flag["meaning"], flag["audience"], flag["value"], flag["chooser"]))
        for pos, value in enumerate(flag["values"]):
            choosable = value in flag.get("choosable", flag["values"])
            db.execute("INSERT INTO flag_value VALUES (?, ?, ?, ?)", (flag["name"], pos, value, choosable))
    db.executemany("INSERT INTO flag_override VALUES (?, ?, ?)", FIXTURE["overrides"])
    db.executemany("INSERT INTO flag_choice VALUES (?, ?, ?)", FIXTURE["choices"])
    return db


class Conformance(unittest.TestCase):
    def test_fixture_shape(self):
        for flag in FIXTURE["flags"]:
            self.assertGreaterEqual(len(flag["values"]), 2)
            self.assertIn(flag["value"], flag["values"])
            self.assertIn(flag["audience"], ("none", "admin", "all"))
            self.assertIn(flag["chooser"], ("admin", "user"))
            self.assertTrue(set(flag.get("choosable", [])) <= set(flag["values"]))
        names = {flag["name"] for flag in FIXTURE["flags"]}
        for flag, account, value in FIXTURE["overrides"] + FIXTURE["choices"]:
            self.assertIn(flag, names)
            self.assertIn(account, FIXTURE["accounts"])
        cases = {(flag, account) for flag, account, _ in FIXTURE["cases"]}
        self.assertEqual(len(cases), len(FIXTURE["cases"]))
        self.assertEqual(len(cases), len(names) * len(FIXTURE["accounts"]))

    def test_reference_resolver_matches_every_row(self):
        db, (_, resolve) = load(), statements()
        for flag, account, expected in FIXTURE["cases"]:
            with self.subTest(flag=flag, account=account):
                row = db.execute(resolve, {"flag": flag, "account": account}).fetchone()
                self.assertEqual(row[0], expected)


if __name__ == "__main__":
    unittest.main()
