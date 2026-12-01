"""Build the SQLite database from the processed tables, then run the example queries.

    python -m src.integration.build_db

The database is rebuilt from scratch every time, from:
    data/processed/integration/security.csv, security_links.csv
    data/processed/earnings/earnings_events.csv
    data/processed/options/option_event_window.csv, option_quotes.csv, option_event_straddle.csv
    data/processed/stocks/<start>_<end>/stock_daily.csv   (loaded when the stocks area has built it)

Checks that stop the build: a table's row count in the database differs from its CSV, a key is
duplicated, or a fact row points to a permno that is not in security.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from ..common import config

AREA = "integration"
HERE = Path(__file__).resolve().parent
DB_PATH = config.processed_dir(AREA) / "group2_options_dataset.sqlite"


def table_columns(con: sqlite3.Connection, table: str) -> list[str]:
    return [row[1] for row in con.execute(f"PRAGMA table_info({table})")]


def load_table(con: sqlite3.Connection, table: str, df: pd.DataFrame) -> int:
    """Insert every row. Stops if a column is missing or any row is lost."""
    cols = table_columns(con, table)
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise SystemExit(f"{table}: input is missing columns {missing}")
    rows = df[cols].astype(object).where(df[cols].notna(), None).itertuples(index=False, name=None)
    try:
        con.executemany(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", rows)
    except sqlite3.IntegrityError as err:
        raise SystemExit(f"{table}: {err}. A key is duplicated or a row breaks a rule in schema.sql.")
    loaded = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    if loaded != len(df):
        raise SystemExit(f"{table}: {len(df)} rows in the CSV but {loaded} in the database")
    return loaded


def find_stock_daily() -> Path | None:
    found = sorted(config.processed_dir("stocks").glob("*/stock_daily.csv"))
    if len(found) > 1:
        raise SystemExit(f"Several stock_daily.csv files, keep one: {[str(p) for p in found]}")
    return found[0] if found else None


def build(db_path: Path, inputs: dict[str, pd.DataFrame]) -> dict[str, int]:
    """Create the schema and load each input table. Returns the row count per table."""
    db_path.unlink(missing_ok=True)
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.executescript((HERE / "schema.sql").read_text())
        counts = {table: load_table(con, table, df) for table, df in inputs.items()}
        con.commit()
    except BaseException:
        con.close()
        db_path.unlink(missing_ok=True)  # never leave a half built database behind
        raise
    con.close()
    return counts


def read_queries(path: Path = HERE / "queries.sql") -> dict[str, str]:
    """Queries in queries.sql, each starting with a '-- name: <name>' line."""
    queries, name, lines = {}, None, []
    for line in path.read_text().splitlines():
        if line.startswith("-- name:"):
            if name:
                queries[name] = "\n".join(lines)
            name, lines = line.split(":", 1)[1].strip(), []
        elif name:
            lines.append(line)
    if name:
        queries[name] = "\n".join(lines)
    return queries


def main() -> None:
    inputs = {
        "security": pd.read_csv(config.processed_dir(AREA) / "security.csv"),
        "security_links": pd.read_csv(config.processed_dir(AREA) / "security_links.csv", dtype={"id_value": str}),
        "earnings_events": pd.read_csv(config.processed_dir("earnings") / "earnings_events.csv"),
        "option_event_window": pd.read_csv(config.processed_dir("options") / "option_event_window.csv"),
        "option_quotes": pd.read_csv(config.processed_dir("options") / "option_quotes.csv"),
        "option_event_straddle": pd.read_csv(config.processed_dir("options") / "option_event_straddle.csv"),
    }
    stock_path = find_stock_daily()
    if stock_path:
        inputs["stock_daily"] = pd.read_csv(stock_path)
    else:
        print("stock_daily.csv not found in data/processed/stocks, so stock_daily stays empty.")

    counts = build(DB_PATH, inputs)
    print(f"Wrote {DB_PATH}")
    for table, n in counts.items():
        print(f"  {table}: {n} rows")

    con = sqlite3.connect(DB_PATH)
    for name, sql in read_queries().items():
        result = pd.read_sql_query(sql, con)
        print(f"\n-- {name}: {len(result)} rows")
        print(result.head(12).to_string(index=False))
    con.close()


if __name__ == "__main__":
    main()
