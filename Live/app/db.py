import pyodbc
from contextlib import contextmanager
from app.config import SQL_CONN_STR
import datetime

def row_to_dict(cursor, row):
    if row is None:
        return None
    columns = [col[0] for col in cursor.description]
    res = {}
    for col_name, val in zip(columns, row):
        if isinstance(val, (datetime.datetime, datetime.date)):
            res[col_name] = val.isoformat()
        elif isinstance(val, (bytes, bytearray)):
            res[col_name] = "<binary data>"
        else:
            res[col_name] = val
    return res

@contextmanager
def get_db_cursor(commit=False):
    conn = pyodbc.connect(SQL_CONN_STR)
    cursor = conn.cursor()
    try:
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        if commit:
            conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()

def query_all(sql, params=None):
    with get_db_cursor() as cur:
        if params:
            cur.execute(sql, params)
        else:
            cur.execute(sql)
        rows = cur.fetchall()
        return [row_to_dict(cur, r) for r in rows]

def query_one(sql, params=None):
    with get_db_cursor() as cur:
        if params:
            cur.execute(sql, params)
        else:
            cur.execute(sql)
        row = cur.fetchone()
        return row_to_dict(cur, row)

def execute_non_query(sql, params=None):
    with get_db_cursor(commit=True) as cur:
        if params:
            cur.execute(sql, params)
        else:
            cur.execute(sql)
        return cur.rowcount
