import pyodbc
import json

conn = pyodbc.connect(r'Driver={ODBC Driver 17 for SQL Server};Server=.\SQLEXPRESS;Database=CEFA;Trusted_Connection=yes;')
cur = conn.cursor()

def inspect_columns(table_name):
    cur.execute(f"SELECT COLUMN_NAME, DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = '{table_name}' ORDER BY ORDINAL_POSITION")
    return [f"{r[0]} ({r[1]})" for r in cur.fetchall()]

tables = [
    'tbl_Intakes', 'tbl_Intakes_SAWNQF5', 'tbl_Intakes_CYCW', 'tbl_Intakes_CYCWNQF5', 'tbl_Intakes_CommDev',
    'tbl_Reg_Theoretical_Assessments', 'tbl_Assessments_SAWNQF5', 'tbl_Assessments_CYCW', 'tbl_Assessments_CYCWNQF5', 'tbl_Assessments_CommDev',
    'tbl_Invoicing', 'tbl_Invoice_Payments', 'tbl_Invoice_Transactions', 'tbl_Learners', 'tbl_Clients'
]

results = {}
for t in tables:
    results[t] = inspect_columns(t)

print(json.dumps(results, indent=2))
