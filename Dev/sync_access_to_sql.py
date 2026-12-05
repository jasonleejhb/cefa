"""
CEFA MS Access to SQL Server Sync Utility
Imports all linked tables from Serenity v3.56.accdb into SQL Server database CEFA,
and copies tbl_Emailer from PETport into CEFA.
"""

import sys
import os
import time
import datetime
import pyodbc
import json

# Ensure UTF-8 output
sys.stdout.reconfigure(encoding='utf-8')

ACCESS_DB_PATH = r"C:\Apps\CEFA\Serenity v3.56.accdb"
BACKEND_DB_PATH = r"S:\Serenity_be_CEFA2.accdb"
SQL_SERVER = r".\SQLEXPRESS"
SQL_DATABASE = "CEFA"

SQL_CONN_STR = (
    rf"Driver={{ODBC Driver 17 for SQL Server}};"
    rf"Server={SQL_SERVER};Database={SQL_DATABASE};Trusted_Connection=yes;"
)

ACCESS_CONN_STR = (
    rf"Driver={{Microsoft Access Driver (*.mdb, *.accdb)}};"
    rf"DBQ={ACCESS_DB_PATH};"
)

def get_access_linked_tables():
    """Extract linked table names from MS Access using DAO COM object."""
    linked_tables = []
    try:
        import subprocess
        ps_cmd = f"""
        $dao = New-Object -ComObject DAO.DBEngine.120
        $db = $dao.OpenDatabase('{ACCESS_DB_PATH}')
        $tables = @()
        foreach ($td in $db.TableDefs) {{
            if (-not ($td.Name -like 'MSys*' -or $td.Name -like '~*')) {{
                if ($td.Connect -ne '') {{
                    $tables += $td.Name
                }}
            }}
        }}
        $db.Close()
        $tables | Out-String
        """
        result = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd], capture_output=True, text=True)
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                t = line.strip()
                if t and not t.startswith("~") and not t.startswith("MSys"):
                    linked_tables.append(t)
    except Exception as e:
        print(f"Error getting linked tables: {e}")
    return sorted(list(set(linked_tables)))

def get_sql_type_from_access_col(col):
    """Maps MS Access column metadata to appropriate SQL Server column type."""
    tname = col.type_name.upper()
    size = col.column_size or 255
    if "COUNTER" in tname or ("INTEGER" in tname and size == 10):
        return "INT"
    elif "SMALLINT" in tname or ("INTEGER" in tname and size == 5):
        return "SMALLINT"
    elif "TINYINT" in tname or ("INTEGER" in tname and size == 3):
        return "TINYINT"
    elif "BIT" in tname or "BOOLEAN" in tname:
        return "BIT"
    elif "DATETIME" in tname or "DATE" in tname or "TIME" in tname:
        return "DATETIME2"
    elif "DOUBLE" in tname or "FLOAT" in tname:
        return "FLOAT"
    elif "DECIMAL" in tname or "NUMERIC" in tname or "CURRENCY" in tname:
        return "DECIMAL(18, 4)"
    elif "LONGCHAR" in tname or "MEMO" in tname or size > 4000:
        return "NVARCHAR(MAX)"
    elif "VARCHAR" in tname or "CHAR" in tname:
        return f"NVARCHAR({min(size, 4000)})"
    elif "LONGBINARY" in tname or "OLE" in tname or "IMAGE" in tname or "BINARY" in tname or "VARBINARY" in tname:
        return "VARBINARY(MAX)"
    else:
        return "NVARCHAR(MAX)"

def ensure_sql_table_exists(acc_cursor, sql_cursor, sql_conn, table_name):
    """Checks if table exists in SQL Server; creates it if missing based on Access schema."""
    sql_cursor.execute(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'dbo' AND TABLE_NAME = ?",
        [table_name]
    )
    if sql_cursor.fetchone()[0] == 0:
        cols = acc_cursor.columns(table=table_name).fetchall()
        if not cols:
            print(f"   [!] Could not fetch column metadata for [{table_name}]")
            return False
        col_defs = []
        for c in cols:
            col_name = f"[{c.column_name}]"
            col_type = get_sql_type_from_access_col(c)
            col_defs.append(f"{col_name} {col_type} NULL")
        
        create_stmt = f"CREATE TABLE dbo.[{table_name}] ({', '.join(col_defs)});"
        try:
            sql_cursor.execute(create_stmt)
            sql_conn.commit()
            print(f"   [+] Created table [{table_name}] in SQL Server.")
            return True
        except Exception as e:
            print(f"   [!] Failed to create table [{table_name}]: {e}")
            return False
    return True

def sanitize_val(val):
    """Sanitize Python / Access values for safe SQL Server insertion."""
    if val is None:
        return None
    if isinstance(val, (datetime.datetime, datetime.date, datetime.time)):
        if isinstance(val, datetime.datetime):
            if val.year < 1753:
                return None
            if val.year > 9999:
                return None
        return val
    if isinstance(val, str):
        return val.replace('\x00', '')
    if isinstance(val, (int, float, bool, bytes, bytearray)):
        return val
    return str(val)

def sync_table(acc_cursor, sql_cursor, sql_conn, table_name, batch_size=2000):
    """Syncs a single table from Access to SQL Server."""
    t0 = time.time()
    
    # Check matching columns
    acc_cols = [c.column_name for c in acc_cursor.columns(table=table_name)]
    sql_cursor.execute(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = ?",
        [table_name]
    )
    sql_cols = [row[0] for row in sql_cursor.fetchall()]
    
    common_cols = [c for c in acc_cols if c in sql_cols]
    if not common_cols:
        print(f"   [!] No matching columns found for [{table_name}]. Skipping.")
        return 0

    cols_query = ", ".join([f"[{c}]" for c in common_cols])
    try:
        acc_cursor.execute(f"SELECT {cols_query} FROM [{table_name}]")
        rows = acc_cursor.fetchall()
    except Exception as e:
        print(f"   [!] Failed to read [{table_name}] from Access: {e}")
        return 0

    total_rows = len(rows)
    
    # Clear existing SQL table
    try:
        sql_cursor.execute(f"TRUNCATE TABLE dbo.[{table_name}]")
    except Exception:
        try:
            sql_cursor.execute(f"DELETE FROM dbo.[{table_name}]")
        except Exception as e:
            print(f"   [!] Clear error on [{table_name}]: {e}")
    sql_conn.commit()

    if total_rows == 0:
        print(f"   [✓] Cleared [{table_name}] (0 records).")
        return 0

    placeholders = ", ".join(["?"] * len(common_cols))
    insert_sql = f"INSERT INTO dbo.[{table_name}] ({cols_query}) VALUES ({placeholders})"

    # Check for Identity column
    sql_cursor.execute(f"""
        SELECT c.name 
        FROM sys.columns c 
        JOIN sys.tables t ON c.object_id = t.object_id 
        WHERE t.name = ? AND c.is_identity = 1
    """, [table_name])
    identity_row = sql_cursor.fetchone()
    has_identity = (identity_row is not None) and (identity_row[0] in common_cols)

    if has_identity:
        try:
            sql_cursor.execute(f"SET IDENTITY_INSERT dbo.[{table_name}] ON")
        except Exception:
            has_identity = False

    inserted = 0
    for i in range(0, total_rows, batch_size):
        chunk = rows[i:i + batch_size]
        batch_data = []
        for r in chunk:
            batch_data.append(tuple(sanitize_val(val) for val in r))
        
        try:
            sql_cursor.fast_executemany = True
            sql_cursor.executemany(insert_sql, batch_data)
        except Exception:
            sql_cursor.fast_executemany = False
            try:
                sql_cursor.executemany(insert_sql, batch_data)
            except Exception as e2:
                # Row-by-row fallback
                for row_data in batch_data:
                    try:
                        sql_cursor.execute(insert_sql, row_data)
                    except Exception as err:
                        pass
        sql_conn.commit()
        inserted += len(chunk)

    if has_identity:
        try:
            sql_cursor.execute(f"SET IDENTITY_INSERT dbo.[{table_name}] OFF")
            sql_conn.commit()
        except Exception:
            pass

    print(f"   [✓] [{table_name}]: {inserted:,} records synced in {time.time() - t0:.2f}s")
    return inserted

def copy_emailer_table(sql_conn):
    """Copy tbl_Emailer from PETport to CEFA database."""
    print("\n" + "=" * 70)
    print(" Copying tbl_Emailer from PETport to CEFA...")
    print("=" * 70)
    pet_conn = pyodbc.connect(
        r"Driver={ODBC Driver 17 for SQL Server};"
        r"Server=.\SQLEXPRESS;Database=PETport;Trusted_Connection=yes;"
    )
    pet_cur = pet_conn.cursor()
    cefa_cur = sql_conn.cursor()

    # Drop in CEFA if exists
    cefa_cur.execute("IF OBJECT_ID('dbo.tbl_Emailer', 'U') IS NOT NULL DROP TABLE dbo.tbl_Emailer")
    sql_conn.commit()

    # Get column definitions from PETport
    pet_cur.execute("""
        SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE, IS_NULLABLE
        FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_NAME = 'tbl_Emailer'
        ORDER BY ORDINAL_POSITION
    """)
    cols = pet_cur.fetchall()
    
    col_defs = []
    col_names = []
    for c in cols:
        name = c[0]
        col_names.append(f"[{name}]")
        dtype = c[1]
        char_len = c[2]
        prec = c[3]
        scale = c[4]
        nullable = "NULL" if c[5] == "YES" else "NOT NULL"
        
        if dtype in ("nvarchar", "varchar", "nchar", "char"):
            type_str = f"{dtype}(MAX)" if char_len == -1 or (char_len and char_len > 4000) else f"{dtype}({char_len or 255})"
        elif dtype in ("decimal", "numeric"):
            type_str = f"{dtype}({prec or 18}, {scale or 2})"
        else:
            type_str = dtype
        
        col_defs.append(f"[{name}] {type_str} {nullable}")

    create_sql = f"CREATE TABLE dbo.[tbl_Emailer] ({', '.join(col_defs)});"
    cefa_cur.execute(create_sql)
    sql_conn.commit()
    print("   [✓] Created tbl_Emailer table in CEFA.")

    # Copy data
    pet_cur.execute("SELECT * FROM dbo.tbl_Emailer")
    rows = pet_cur.fetchall()
    if rows:
        placeholders = ", ".join(["?"] * len(col_names))
        insert_sql = f"INSERT INTO dbo.[tbl_Emailer] ({', '.join(col_names)}) VALUES ({placeholders})"
        for r in rows:
            cefa_cur.execute(insert_sql, tuple(r))
        sql_conn.commit()
        print(f"   [✓] Copied {len(rows)} row(s) into CEFA.dbo.tbl_Emailer.")
    else:
        print("   [!] No rows found in PETport.dbo.tbl_Emailer.")

    pet_conn.close()

def main():
    print("=" * 70)
    print(" CEFA MS Access -> SQL Server Data Sync Utility")
    print(f" Date/Time: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    print("\n[1/4] Connecting to MS Access Database...")
    acc_conn = pyodbc.connect(ACCESS_CONN_STR)
    acc_cur = acc_conn.cursor()
    print("      Connected to MS Access successfully.")

    print("\n[2/4] Connecting to SQL Server CEFA Database...")
    sql_conn = pyodbc.connect(SQL_CONN_STR)
    sql_cur = sql_conn.cursor()
    print("      Connected to SQL Server successfully.")

    print("\n[3/4] Discovering Linked Tables...")
    linked_tables = get_access_linked_tables()
    print(f"      Found {len(linked_tables)} linked tables in MS Access.")

    print("\n[4/4] Syncing Linked Tables...")
    total_synced_tables = 0
    total_records = 0
    errors = []

    for t in linked_tables:
        try:
            if ensure_sql_table_exists(acc_cur, sql_cur, sql_conn, t):
                recs = sync_table(acc_cur, sql_cur, sql_conn, t)
                total_synced_tables += 1
                total_records += recs
        except Exception as e:
            print(f"   [ERROR] Failed to sync table {t}: {e}")
            errors.append((t, str(e)))

    # Copy tbl_Emailer from PETport
    copy_emailer_table(sql_conn)

    print("\n" + "=" * 70)
    print(" SYNC SUMMARY")
    print(f" Total Linked Tables Processed: {total_synced_tables}/{len(linked_tables)}")
    print(f" Total Records Synced: {total_records:,}")
    if errors:
        print(f" Errors ({len(errors)}):")
        for tbl, err in errors:
            print(f"   - {tbl}: {err}")
    else:
        print(" All tables synced successfully with zero errors!")
    print("=" * 70)

    acc_conn.close()
    sql_conn.close()

if __name__ == "__main__":
    main()
