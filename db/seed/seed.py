"""One-shot database bootstrap: apply pending migrations, then load TACO."""

import csv
import os
import time
from pathlib import Path

import psycopg2

DB_DIR = Path(__file__).resolve().parent.parent
MIGRATIONS_DIR = DB_DIR / "migrations"
TACO_CSV = Path(__file__).resolve().parent / "taco.csv"


def wait_for_db(database_url: str, max_retries: int = 15) -> None:
    for i in range(max_retries):
        try:
            psycopg2.connect(database_url).close()
            print("Database is ready.")
            return
        except psycopg2.OperationalError:
            print(f"Waiting for database... ({i + 1}/{max_retries})")
            time.sleep(2)
    raise RuntimeError("Could not connect to the database after multiple retries.")


def run_migrations(
    conn: psycopg2.extensions.connection, migrations_dir: Path = MIGRATIONS_DIR
) -> list[str]:
    """Apply every `NNN_*.sql` file not yet recorded, in filename order.

    Each file commits together with its `schema_migrations` row, so a failing
    migration leaves neither partial schema nor a false "applied" record.
    """
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version    TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        cur.execute("SELECT version FROM schema_migrations")
        done = {row[0] for row in cur.fetchall()}

    applied = []
    for path in sorted(migrations_dir.glob("*.sql")):
        if path.stem in done:
            continue
        with conn, conn.cursor() as cur:
            cur.execute(path.read_text(encoding="utf-8"))
            cur.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (path.stem,))
        applied.append(path.stem)
        print(f"Migration applied: {path.stem}")
    if not applied:
        print("Schema is up to date.")
    return applied


def _parse(value: str) -> float | None:
    # TACO derives carbs by difference; a few values land just below zero.
    return max(float(value), 0.0) if value else None


def seed_taco(conn: psycopg2.extensions.connection) -> None:
    with conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM taco_foods")
        count = cur.fetchone()[0]
        if count > 0:
            print(f"TACO already has {count} rows, skipping seed.")
            return

        with TACO_CSV.open(newline="", encoding="utf-8") as f:
            rows = [
                (
                    row["name"].strip(),
                    *(_parse(row[k]) for k in ("calories", "protein", "carbs", "fat")),
                )
                for row in csv.DictReader(f)
            ]
        cur.executemany(
            "INSERT INTO taco_foods (name, calories, protein, carbs, fat)"
            " VALUES (%s, %s, %s, %s, %s)",
            rows,
        )
    print(f"Seeded {len(rows)} TACO foods.")


def main() -> None:
    database_url = os.environ["DATABASE_URL"]
    wait_for_db(database_url)
    conn = psycopg2.connect(database_url)
    try:
        run_migrations(conn)
        seed_taco(conn)
    finally:
        conn.close()
    print("Done.")


if __name__ == "__main__":
    main()
