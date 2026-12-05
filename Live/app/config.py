import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PORT = 8051 if "live" in str(BASE_DIR).lower() else 8050
HOST = "0.0.0.0"

SQL_SERVER = r".\SQLEXPRESS"
SQL_DATABASE = "CEFA"

SQL_CONN_STR = (
    rf"Driver={{ODBC Driver 17 for SQL Server}};"
    rf"Server={SQL_SERVER};Database={SQL_DATABASE};Trusted_Connection=yes;"
)

BRAND_COLOR = "#C61317"
APP_NAME = "Continuing Education for Africa"
APP_SUBTITLE = "Serenity 2.0"
