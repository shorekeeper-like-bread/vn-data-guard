"""Máy chủ database để thử readers/csdl.py. Chỉ dùng khi có biến VDG_MAY_CHU, trỏ tới file JSON dạng {"postgres": {cấu hình tài khoản quản trị}, ...}.

CHỈ trỏ tới máy chủ dựng riêng để thử: file này xóa và tạo lại các database tên vdg_thu*, và tạo tài khoản vdg_doc chỉ có quyền đọc.
"""
import json
import os
import re
import sqlite3
from pathlib import Path

from vndataguard.readers import csdl

QUAN_TRI = json.loads(Path(os.environ['VDG_MAY_CHU']).read_text(encoding='utf-8')) if 'VDG_MAY_CHU' in os.environ else {}
MAT_KHAU = "Thu };PWD='x\"\\ @#1ếX"  # chỉ của tài khoản thử; đủ ký tự dễ làm hỏng chuỗi kết nối
GOC = {'mssql': 'master', 'mysql': 'mysql', 'postgres': 'postgres'}
KIEU = {'postgres': {'NVARCHAR': 'VARCHAR', 'DATETIME': 'TIMESTAMP', 'NTEXT': 'TEXT', r'VARBINARY\(\d+\)': 'BYTEA'}, 'mysql': {'NTEXT': 'TEXT'}, 'mssql': {}}


def _chay(loai, ten, *lenh):
    """Chạy lệnh bằng tài khoản quản trị, không qua chế độ chỉ đọc của công cụ."""
    c = QUAN_TRI[loai] | {'ten': ten}
    if loai == 'mssql':
        import pyodbc
        db = pyodbc.connect(f'DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={c["may"]};DATABASE={ten};Trusted_Connection=yes', autocommit=True)
    elif loai == 'mysql':
        import pymysql
        db = pymysql.connect(host=c['may'], port=c['cong'], user=c['tk'], password=c['mk'], database=ten, autocommit=True, charset='utf8mb4')
    else:
        import pg8000.dbapi
        db = pg8000.dbapi.connect(c['tk'], host=c['may'], port=c['cong'], database=ten, password=c['mk'])
        db.autocommit = True
    q = db.cursor()
    try:
        for x in lenh:
            if isinstance(x, tuple):  # (INSERT chưa có VALUES, các hàng)
                q.executemany(f'{x[0]} VALUES ({", ".join(["?" if loai == "mssql" else "%s"] * len(x[1][0]))})', x[1])
            else:
                q.execute(x)
    finally:
        db.close()


def nhay(loai, ten):
    return csdl._nhay(ten, *csdl._LOP[loai].NHAY)


def tao(loai, ten, *lenh):
    """Tạo lại database `ten` rồi chạy các lệnh. Trả về cấu hình của tài khoản chỉ đọc."""
    n, mk = nhay(loai, ten), MAT_KHAU.replace("'", "''")
    if loai == 'mssql':
        _chay(loai, 'master', f"IF DB_ID('{ten}') IS NOT NULL ALTER DATABASE {n} SET SINGLE_USER WITH ROLLBACK IMMEDIATE", f'DROP DATABASE IF EXISTS {n}', f'CREATE DATABASE {n} COLLATE Vietnamese_CI_AS',
              f"IF SUSER_ID('vdg_doc') IS NULL CREATE LOGIN vdg_doc WITH PASSWORD = N'{mk}', CHECK_POLICY = OFF")
        quyen = ['CREATE USER vdg_doc FOR LOGIN vdg_doc', 'ALTER ROLE db_datareader ADD MEMBER vdg_doc']
    elif loai == 'mysql':
        mk = mk.replace('\\', '\\\\')
        _chay(loai, 'mysql', f'DROP DATABASE IF EXISTS {n}', f'CREATE DATABASE {n} CHARACTER SET utf8mb4', f"CREATE USER IF NOT EXISTS vdg_doc IDENTIFIED BY '{mk}'")
        quyen = [f"GRANT SELECT ON {n}.* TO vdg_doc"]
    else:
        _chay(loai, 'postgres', f'DROP DATABASE IF EXISTS {n} WITH (FORCE)', f'CREATE DATABASE {n}', f"DO $$ BEGIN CREATE ROLE vdg_doc LOGIN PASSWORD '{mk}'; EXCEPTION WHEN duplicate_object THEN END $$")
        quyen = ['GRANT pg_read_all_data TO vdg_doc']
    _chay(loai, ten, *lenh, *quyen)
    return {'loai': loai, 'may': QUAN_TRI[loai]['may'], 'cong': QUAN_TRI[loai]['cong'], 'ten': ten, 'tk': 'vdg_doc', 'mk': MAT_KHAU}


def chep(loai, file, ten):
    """Chép y nguyên một file SQLite sang máy chủ."""
    lenh, db = [], sqlite3.connect(file)
    for bang, sql in db.execute("SELECT name, sql FROM sqlite_schema WHERE type = 'table'").fetchall():
        for cu, moi in KIEU[loai].items():
            sql = re.sub(cu, moi, sql)
        cot = [c[1] for c in db.execute(f'PRAGMA table_info("{bang}")')]
        for t in {bang, *cot}:
            sql = sql.replace(f'"{t}"', nhay(loai, t))
        hang = db.execute(f'SELECT * FROM "{bang}"').fetchall()
        lenh.append(sql)
        if hang:
            lenh.append((f'INSERT INTO {nhay(loai, bang)} ({", ".join(nhay(loai, c) for c in cot)})', hang))
    db.close()
    return tao(loai, ten, *lenh)
