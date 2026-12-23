"""Oman economic and regulatory database (SQLite), seeded from a version-controlled JSON file.

* ``seed/oman_parameters.json`` is the reviewed, referenced source of truth shipped with the app.
* The SQLite file (``data_store/oman.sqlite``) holds the working copy, including edits made on the
  Data Sources page. Every edit is written to ``change_log``.
* The calculation engine never reads this module: values reach the engine only through
  :func:`ofa.data.apply.apply_location`, so updating data never changes calculation code.

Integrity rule: a parameter may only be marked ``verified`` / ``verified_secondary`` /
``outdated`` if it has a source organisation, a source URL and a retrieval date.
"""
from __future__ import annotations

import datetime as _dt
import json
import sqlite3
import threading
from pathlib import Path
from typing import Optional

SEED = Path(__file__).parent / "seed" / "oman_parameters.json"
DEFAULT_DB = Path(__file__).resolve().parents[2] / "data_store" / "oman.sqlite"

RETIRED = ("lpg_delivery",)          # records a former version shipped; removed unless the user filled them in
STATUSES = ("verified", "verified_secondary", "outdated", "unavailable", "user_supplied")
STATUS_LABEL = {
    "verified": "Official source",
    "verified_secondary": "Published secondary summary: confirm",
    "outdated": "Official but dated: confirm",
    "unavailable": "Not published: user input required",
    "user_supplied": "User-supplied estimate",
}
FIELDS = ("id", "name", "value", "unit", "currency", "location", "category", "source_org",
          "source_url", "date_retrieved", "effective", "conditions", "limitations", "status",
          "secondary_sources", "engine_key")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS parameters (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, value REAL, unit TEXT, currency TEXT,
  location TEXT NOT NULL, category TEXT, source_org TEXT, source_url TEXT,
  date_retrieved TEXT, effective TEXT, conditions TEXT, limitations TEXT,
  status TEXT NOT NULL, secondary_sources TEXT, engine_key TEXT);
CREATE TABLE IF NOT EXISTS locations (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS change_log (
  ts TEXT, param_id TEXT, field TEXT, old TEXT, new TEXT, note TEXT);
"""


class DataIntegrityError(ValueError):
    pass


def check_integrity(p: dict) -> None:
    if p.get("status") not in STATUSES:
        raise DataIntegrityError(f"{p.get('id')}: invalid status '{p.get('status')}'")
    if p["status"] in ("verified", "verified_secondary", "outdated"):
        missing = [k for k in ("source_org", "source_url", "date_retrieved") if not p.get(k)]
        if missing:
            raise DataIntegrityError(f"{p['id']}: status '{p['status']}' requires "
                                     f"{', '.join(missing)}")
        if p.get("value") is None:
            raise DataIntegrityError(f"{p['id']}: a verified parameter needs a value")
    if p["status"] == "unavailable" and p.get("value") is not None:
        raise DataIntegrityError(f"{p['id']}: unavailable parameters must not carry a value")


class _Rows(list):
    def fetchone(self):
        return self[0] if self else None


class _SharedConnection:
    """One SQLite connection used by every visitor's session thread. A lock keeps two visitors from using it at the
    same moment, which SQLite answers with "bad parameter or other API misuse"."""

    def __init__(self, path: str):
        self._con, self._lock = sqlite3.connect(path, check_same_thread=False), threading.RLock()
        self._con.row_factory = sqlite3.Row

    def execute(self, sql: str, args=()) -> _Rows:
        with self._lock:
            return _Rows(self._con.execute(sql, args).fetchall())

    def executescript(self, sql: str) -> None:
        with self._lock:
            self._con.executescript(sql)

    def __enter__(self):
        self._lock.acquire()
        self._con.__enter__()
        return self

    def __exit__(self, *exc):
        try:
            return self._con.__exit__(*exc)
        finally:
            self._lock.release()


class Registry:
    def __init__(self, path: Optional[Path | str] = None, seed: Path = SEED):
        self.path = Path(path) if path else DEFAULT_DB
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = _SharedConnection(str(self.path))
        self.con.executescript(_SCHEMA)
        if self.con.execute("SELECT COUNT(*) FROM parameters").fetchone()[0] == 0:
            self.load_seed(seed)
        else:
            self.sync_seed(seed)

    # -- loading / export ----------------------------------------------------------------
    def load_seed(self, seed: Path = SEED) -> None:
        data = json.loads(Path(seed).read_text(encoding="utf-8"))
        with self.con:
            self.con.execute("DELETE FROM parameters")
            self.con.execute("DELETE FROM locations")
            for p in data["parameters"]:
                check_integrity(p)
                self._insert(p)
            for loc in data["locations"]:
                self.con.execute("INSERT INTO locations VALUES (?, ?)",
                                 (loc["id"], json.dumps(loc, ensure_ascii=False)))

    def sync_seed(self, seed: Path = SEED) -> int:
        """Add parameters, locations and location fields that a newer shipped seed has and this working copy
        lacks (e.g. after an app update). Values already in the database, including the user's edits, are kept.
        Returns the number of records added or extended."""
        try:
            data = json.loads(Path(seed).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        n = 0
        with self.con:
            for pid in RETIRED:
                self.con.execute("DELETE FROM parameters WHERE id = ? AND value IS NULL", (pid,))
            have = {r[0] for r in self.con.execute("SELECT id FROM parameters")}
            for p in data["parameters"]:
                if p["id"] not in have:
                    check_integrity(p)
                    self._insert(p)
                    n += 1
            for loc in data["locations"]:
                cur = self.location(loc["id"])
                if cur is None:
                    self.con.execute("INSERT INTO locations VALUES (?, ?)",
                                     (loc["id"], json.dumps(loc, ensure_ascii=False)))
                    n += 1
                elif any(k not in cur for k in loc):
                    merged = {**loc, **cur}
                    self.con.execute("UPDATE locations SET data = ? WHERE id = ?",
                                     (json.dumps(merged, ensure_ascii=False), loc["id"]))
                    n += 1
        return n

    def update_location(self, lid: str, changes: dict, note: str = "") -> dict:
        """Change top-level fields of a location record (e.g. an incentive list); logged."""
        cur = self.location(lid)
        if cur is None:
            raise KeyError(lid)
        new = {**cur, **changes}
        ts = _dt.datetime.now().isoformat(timespec="seconds")
        with self.con:
            for k, v in changes.items():
                if cur.get(k) != v:
                    self.con.execute("INSERT INTO change_log VALUES (?,?,?,?,?,?)",
                                     (ts, f"location:{lid}", k, json.dumps(cur.get(k), ensure_ascii=False),
                                      json.dumps(v, ensure_ascii=False), note))
            self.con.execute("UPDATE locations SET data = ? WHERE id = ?", (json.dumps(new, ensure_ascii=False), lid))
        return new

    def _insert(self, p: dict) -> None:
        row = {k: p.get(k) for k in FIELDS}
        row["secondary_sources"] = json.dumps(p.get("secondary_sources") or [])
        self.con.execute(f"INSERT OR REPLACE INTO parameters ({','.join(FIELDS)}) VALUES "
                         f"({','.join('?' * len(FIELDS))})", [row[k] for k in FIELDS])

    def import_json(self, text: str) -> int:
        """Replace the database with an exported/edited JSON file. Every record is checked first;
        nothing is changed if any record fails the integrity rules."""
        data = json.loads(text)
        params, locs = data.get("parameters"), data.get("locations")
        if not isinstance(params, list) or not isinstance(locs, list):
            raise DataIntegrityError("file must contain 'parameters' and 'locations' lists")
        for p in params:
            check_integrity(p)
        ts = _dt.datetime.now().isoformat(timespec="seconds")
        with self.con:
            self.con.execute("DELETE FROM parameters")
            self.con.execute("DELETE FROM locations")
            for p in params:
                self._insert(p)
            for loc in locs:
                self.con.execute("INSERT INTO locations VALUES (?, ?)",
                                 (loc["id"], json.dumps(loc, ensure_ascii=False)))
            self.con.execute("INSERT INTO change_log VALUES (?,?,?,?,?,?)",
                             (ts, "*", "import", "", f"{len(params)} parameters", "JSON import"))
        return len(params)

    def export_json(self) -> str:
        return json.dumps({"schema_version": 1, "exported": _dt.date.today().isoformat(),
                           "base_currency": "OMR", "parameters": self.parameters(),
                           "locations": self.locations()}, indent=2, ensure_ascii=False)

    # -- queries ---------------------------------------------------------------------------
    @staticmethod
    def _row(r) -> dict:
        d = dict(r)
        d["secondary_sources"] = json.loads(d.get("secondary_sources") or "[]")
        return d

    def parameters(self, location: Optional[str] = None, category: Optional[str] = None) -> list[dict]:
        q, a = "SELECT * FROM parameters WHERE 1=1", []
        if location:
            q += " AND location = ?"
            a.append(location)
        if category:
            q += " AND category = ?"
            a.append(category)
        return [self._row(r) for r in self.con.execute(q + " ORDER BY category, id", a)]

    def get(self, pid: str) -> Optional[dict]:
        r = self.con.execute("SELECT * FROM parameters WHERE id = ?", (pid,)).fetchone()
        return self._row(r) if r else None

    def locations(self) -> list[dict]:
        return [json.loads(r["data"]) for r in self.con.execute("SELECT data FROM locations")]

    def location(self, lid: str) -> Optional[dict]:
        r = self.con.execute("SELECT data FROM locations WHERE id = ?", (lid,)).fetchone()
        return json.loads(r["data"]) if r else None

    def change_log(self, limit: int = 200) -> list[dict]:
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM change_log ORDER BY ts DESC LIMIT ?", (limit,))]

    # -- updates ---------------------------------------------------------------------------
    def update(self, pid: str, changes: dict, note: str = "") -> dict:
        cur = self.get(pid)
        if cur is None:
            raise KeyError(pid)
        new = {**cur, **changes}
        if "value" in changes and "date_retrieved" not in changes and new["status"] != "user_supplied":
            new["date_retrieved"] = _dt.date.today().isoformat()
        check_integrity(new)
        ts = _dt.datetime.now().isoformat(timespec="seconds")
        with self.con:
            for k, v in changes.items():
                if cur.get(k) != v:
                    self.con.execute("INSERT INTO change_log VALUES (?,?,?,?,?,?)",
                                     (ts, pid, k, json.dumps(cur.get(k)), json.dumps(v), note))
            self._insert(new)
        return new

    def add(self, p: dict, note: str = "added") -> None:
        if self.get(p["id"]):
            raise DataIntegrityError(f"Parameter '{p['id']}' already exists")
        check_integrity(p)
        with self.con:
            self._insert(p)
            self.con.execute("INSERT INTO change_log VALUES (?,?,?,?,?,?)",
                             (_dt.datetime.now().isoformat(timespec="seconds"), p["id"], "*",
                              "", json.dumps(p.get("value")), note))
