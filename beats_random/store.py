"""Recordings live in one SQLite file on your own computer."""

import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS coins(
  mint TEXT PRIMARY KEY, symbol TEXT, created REAL,
  added REAL NOT NULL, buy_until REAL NOT NULL, keep_until REAL NOT NULL);
CREATE TABLE IF NOT EXISTS rounds(id INTEGER PRIMARY KEY, ts REAL NOT NULL, sol_usd REAL, ok INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ticks(
  round INTEGER NOT NULL, mint TEXT NOT NULL,
  buy_status INTEGER NOT NULL, buy_tokens TEXT NOT NULL,
  sell_status INTEGER NOT NULL, sell_tokens TEXT NOT NULL, sell_lamports INTEGER NOT NULL,
  liquidity REAL, mcap REAL, holders REAL, buys REAL, sells REAL, volume REAL,
  PRIMARY KEY(round, mint)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS tries(hash TEXT PRIMARY KEY, name TEXT, ts REAL NOT NULL);
"""

# How many extra rounds a coin is watched, so a forced sale always has a chance to fill.
SLACK_ROUNDS = 5


class SettingsMismatch(Exception):
    pass


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def settings(self):
        return {k: float(v) for k, v in self.db.execute("SELECT key, value FROM meta")}

    def ensure_settings(self, **wanted):
        """One file holds one kind of recording. Mixing trade sizes would mix prices."""
        have = self.settings()
        if not have:
            with self.db:
                self.db.executemany("INSERT INTO meta VALUES(?, ?)", [(k, str(v)) for k, v in wanted.items()])
            return
        different = [k for k, v in wanted.items() if have.get(k) != float(v)]
        if different:
            raise SettingsMismatch(", ".join(different))

    def watched(self, now):
        rows = self.db.execute(
            "SELECT mint, symbol, created, added, buy_until, keep_until FROM coins WHERE keep_until > ?", (now,))
        return {r[0]: {"symbol": r[1], "created": r[2], "added": r[3], "buy_until": r[4], "keep_until": r[5]}
                for r in rows}

    def seen(self):
        return {r[0] for r in self.db.execute("SELECT mint FROM coins")}

    def last_tokens(self, mint):
        row = self.db.execute(
            "SELECT sell_tokens FROM ticks WHERE mint = ? ORDER BY round DESC LIMIT 1", (mint,)).fetchone()
        return int(row[0]) if row else 0

    def add_coin(self, mint, symbol, created, added, buy_until, keep_until):
        with self.db:
            self.db.execute("INSERT INTO coins VALUES(?,?,?,?,?,?)", (mint, symbol, created, added, buy_until, keep_until))

    def add_round(self, ts, sol_usd, ok, ticks):
        """All or nothing, so a crash never leaves half a round."""
        with self.db:
            rid = self.db.execute("INSERT INTO rounds(ts, sol_usd, ok) VALUES(?,?,?)", (ts, sol_usd, int(ok))).lastrowid
            self.db.executemany("INSERT INTO ticks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", [(rid, *t) for t in ticks])

    def count_try(self, digest, name):
        """Remember each different strategy file tested here, and return how many there were."""
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO tries VALUES(?,?,?)", (digest, name, time.time()))
        return self.db.execute("SELECT COUNT(*) FROM tries").fetchone()[0]
