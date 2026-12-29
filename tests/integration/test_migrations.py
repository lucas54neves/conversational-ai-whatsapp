"""Upgrade path: a database created by the first release must survive."""

import shutil

import psycopg2
import pytest


@pytest.fixture
def blank_db(db_url):
    admin = psycopg2.connect(db_url)
    admin.autocommit = True
    with admin.cursor() as cur:
        cur.execute("DROP DATABASE IF EXISTS migration_test")
        cur.execute("CREATE DATABASE migration_test")
    conn = psycopg2.connect(db_url.rsplit("/", 1)[0] + "/migration_test")
    yield conn
    conn.close()
    with admin.cursor() as cur:
        cur.execute("DROP DATABASE migration_test")
    admin.close()


def test_legacy_data_is_upgraded(blank_db, seed_module):
    # The first release ran 001 directly and kept no record of it.
    first = seed_module.MIGRATIONS_DIR / "001_init.sql"
    with blank_db, blank_db.cursor() as cur:
        cur.execute(first.read_text())
        cur.execute("INSERT INTO taco_foods (name, calories, carbs) VALUES ('Lingüiça', 1, -0.02)")
        cur.execute(
            """
            INSERT INTO users (phone_number, weight_kg, created_at) VALUES
                ('+5511900000001', 70, '2026-01-01'),
                ('5511900000001', 75, '2026-02-01'),
                ('5511900000002', 80, '2026-01-01');
            INSERT INTO meal_logs (phone_number, food_name, quantity_g, calories) VALUES
                ('+5511900000001', 'a', 100, 1),
                ('5511900000001', 'b', 100, 1),
                ('5511900000002', 'historical bad row', -100, -1);
            """
        )

    assert seed_module.run_migrations(blank_db)[0] == "001_init"
    assert seed_module.run_migrations(blank_db) == []

    with blank_db, blank_db.cursor() as cur:
        cur.execute("SELECT phone_number, weight_kg::int FROM users ORDER BY 1")
        assert cur.fetchall() == [("+5511900000001", 75), ("+5511900000002", 80)]
        cur.execute("SELECT phone_number, count(*) FROM meal_logs GROUP BY 1 ORDER BY 1")
        assert cur.fetchall() == [("+5511900000001", 2), ("+5511900000002", 1)]
        cur.execute("SELECT search_name, carbs FROM taco_foods")
        assert cur.fetchall() == [("linguica", 0)]

    with pytest.raises(psycopg2.errors.CheckViolation), blank_db, blank_db.cursor() as cur:
        cur.execute(
            "INSERT INTO meal_logs (phone_number, food_name, quantity_g)"
            " VALUES ('+5511900000001', 'x', 'NaN')"
        )


def test_failed_migration_leaves_no_trace(blank_db, seed_module, tmp_path):
    shutil.copy(seed_module.MIGRATIONS_DIR / "001_init.sql", tmp_path)
    (tmp_path / "002_broken.sql").write_text("CREATE TABLE half_done (id INT); SELECT 1/0;")

    with pytest.raises(psycopg2.errors.DivisionByZero):
        seed_module.run_migrations(blank_db, tmp_path)

    with blank_db.cursor() as cur:
        cur.execute("SELECT version FROM schema_migrations")
        assert cur.fetchall() == [("001_init",)]
        cur.execute("SELECT to_regclass('half_done')")
        assert cur.fetchone() == (None,)
