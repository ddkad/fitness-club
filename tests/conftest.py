import os
import sys

import psycopg
import pytest
from psycopg.rows import dict_row

sys.path.insert(0, os.path.dirname(__file__))


def admin_dsn(dbname=None):
    return (f"host={os.environ['DB_HOST']} port={os.environ.get('DB_PORT', '5432')} "
            f"dbname={dbname or os.environ['DB_NAME']} "
            f"user={os.environ['ADMIN_USER']} password={os.environ['ADMIN_PASSWORD']}")


@pytest.fixture
def db():
    conn = psycopg.connect(admin_dsn(), autocommit=True, row_factory=dict_row)
    conn.execute("TRUNCATE audit_log, clients_import, bookings, payments, memberships, classes, "
                 "client_profiles, clients RESTART IDENTITY CASCADE")
    yield conn
    conn.close()
