"""Quét database. SQLite đọc như một file; SQL Server, MySQL/MariaDB và PostgreSQL đọc từng bảng qua mạng.

Chỉ gửi lệnh SELECT, và bật chế độ chỉ đọc ở máy chủ nào có. Chỉ kết nối tới đúng máy người dùng nhập.
Thông báo lỗi của driver có thể chứa mật khẩu hoặc dữ liệu nên không bao giờ ra khỏi file này, chỉ có mã lỗi.
"""
import re
import sqlite3
from functools import lru_cache

from ..config import MAX_DB_ROWS
from ..masking import mask_name
from . import Cell, Row, Skip
from .plain import cat_dai

MAY_CHU = {'mssql': 'SQL Server', 'mysql': 'MySQL hoặc MariaDB', 'postgres': 'PostgreSQL'}
LOI = {  # lỗi khi kết nối, hiện ngay trên form
    'dang_nhap': 'Máy chủ từ chối tài khoản này. Kiểm tra tên đăng nhập và mật khẩu.',
    'khong_co': 'Không mở được database này. Kiểm tra lại tên, hoặc nhờ quản trị cấp quyền đọc cho tài khoản.',
    'khong_toi': 'Không kết nối được tới máy chủ. Kiểm tra tên máy, cổng, tường lửa và máy chủ có đang chạy không.',
    'driver': 'Máy này thiếu ODBC Driver của SQL Server. Cài "ODBC Driver 17 for SQL Server" của Microsoft rồi thử lại.',
    'khac': 'Kết nối được nhưng máy chủ báo lỗi. Nhờ quản trị database kiểm tra quyền của tài khoản.',
}
CHO = 10     # giây chờ kết nối
CHO_LENH = 60  # giây chờ một lệnh
LO = 500     # số hàng lấy mỗi lần
TEN_COT = 'Tên cột'  # vị trí của hàng tiêu đề, không phải dữ liệu


# ---------------------------------------------------------------- tên cột

_TU_COT = '''so|ma|ten|ho|va|dem|dien|thoai|di|dong|tai|khoan|ngan|hang|thue|dia|chi|can|cuoc|cong|dan|dinh|danh|ca|nhan|khach|vien|nguoi|lien|he|nhan|gui|dai|nha|cung|cap|noi|o|thuong|tru|tam|que|quan
    |hoa|don|van|chung|minh|tien|tong|thanh|giao|dich|gia|tri|luong|ngay|sinh|giay|to|full|first|last|name|phone|mobile|number|account|bank|tax|code|address|customer|employee|order|invoice|no|id|email|mail|home|contact'''
_TACH = re.compile('|'.join(sorted(re.split(r'\s*\|\s*', _TU_COT.strip()), key=len, reverse=True)))
_TAT = {'kh': 'khach hang', 'nv': 'nhan vien', 'ncc': 'nha cung cap', 'dc': 'dia chi', 'hd': 'hoa don', 'dh': 'don hang', 'nh': 'ngan hang', 'gd': 'giao dich', 'sp': 'san pham',
        'sodt': 'so dien thoai', 'sotk': 'so tai khoan', 'socmnd': 'so cmnd', 'socccd': 'so cccd', 'sohd': 'so hoa don'}


@lru_cache(4096)
def tach_ten(cot):
    """Tên cột thành cụm từ mà bảng từ khóa hiểu: "SoDienThoai", "HOTEN", "ten_kh" -> "So Dien Thoai", "HO TEN", "ten khach hang"."""
    if re.fullmatch(r'gia_?tri|value|val|setting_?value|config_?value', cot, re.I):
        return 'noi dung'  # bảng cấu hình "hotline | 0901...": loại dữ liệu nằm ở ô bên trái, không phải "giá trị" bằng tiền
    ra = []
    cot = f' {cot.replace("_", " ")} '
    tach = ''.join(' ' * (b.isupper() and (a.islower() or a.isupper() and c.islower())) + b for a, b, c in zip(cot, cot[1:], cot[2:]))
    for tu in tach.split():
        thuong = tu.lower()
        if thuong in _TAT:
            ra.append(_TAT[thuong])
        elif m := re.fullmatch(r'(ten|ma|sdt|email|dc|stk|mst)(kh|nv|ncc|dh|hd|sp|gd|nh)', thuong):  # TENKH, MANV
            ra += [_TAT.get(m[1], m[1]), _TAT[m[2]]]
        elif len(tach := _tach_lien(thuong)) > 1:
            ra += tach
        else:
            ra.append(tu)
    return ' '.join(ra)


def _tach_lien(tu, dau=0):
    """"sodienthoai" -> ['so', 'dien', 'thoai']; [] nếu không ghép trọn được từ các từ quen."""
    if len(tu) < 5:
        return []
    cho = [(0, [])]
    while cho:
        i, ra = cho.pop()
        if i == len(tu):
            return ra
        cho += [(i + n, ra + [tu[i:i + n]]) for n in range(1, 9) if _TACH.fullmatch(tu[i:i + n])]  # thử từ dài trước
    return []


# ---------------------------------------------------------------- một bảng thành các Row

def _chu(v):
    """Chữ như trong database. Số không thêm dấu ngăn cách, ngày viết ngày trước."""
    if isinstance(v, str):
        return v
    if v is None or isinstance(v, (bool, bytes, bytearray)):
        return ''
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return str(int(v))
    return v.strftime('%d/%m/%Y') if hasattr(v, 'strftime') and hasattr(v, 'year') else str(v)


def _bang(nhom, cot, cac_hang, info, dau=''):
    """cac_hang: dãy hàng, có thể nhiều hơn MAX_DB_ROWS một hàng để biết bảng còn nữa."""
    noi = [f'{dau}ột {mask_name(c)}' for c in cot]
    yield Row('grid', nhom, 0, [Cell(tach_ten(c), j, j + 1) for j, c in enumerate(cot)], lambda k: TEN_COT)
    for i, hang in enumerate(cac_hang, 1):
        if i > MAX_DB_ROWS:
            info['partial'] = 'db_limit'
            return
        o = []
        for j, v in enumerate(hang):
            if isinstance(v, (bytes, bytearray)):
                info.setdefault('partial', 'db_part')
            for s in cat_dai(_chu(v)):
                if s.strip():
                    o.append((j, s))
        if o:
            yield Row('grid', nhom, i, [Cell(s, j, j + 1) for j, s in o], lambda k, i=i, o=o: f'{noi[o[k][0]]}, dòng {i}')


# ---------------------------------------------------------------- SQLite

def sqlite_rows(data, info):
    """Mở bản sao trong bộ nhớ nên file gốc không thể bị sửa, và SQLite không tạo file -wal, -shm bên cạnh."""
    if not data.startswith(b'SQLite format 3\0'):
        raise Skip('unsupported' if data else 'corrupt')  # .db cũng là đuôi của nhiều phần mềm khác, như Thumbs.db
    if info.get('wal'):
        info['partial'] = 'db_part'
    db = sqlite3.connect(':memory:')
    try:
        db.deserialize(data[:18] + b'\1\1' + data[20:])  # database chế độ WAL không mở được trong bộ nhớ
        db.text_factory = lambda b: b.decode('utf-8', 'replace')
        db.execute('PRAGMA trusted_schema = OFF')
        for (ten,) in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' AND sql NOT LIKE 'CREATE VIRTUAL%'").fetchall():
            q = db.execute(f'SELECT * FROM {_nhay(ten)} LIMIT {MAX_DB_ROWS + 1}')
            yield from _bang(ten, [c[0] for c in q.description], q, info, f'Bảng {mask_name(ten)}, c')
    finally:
        db.close()


def _nhay(ten, mo='"', dong='"'):
    return mo + ten.replace(dong, dong * 2) + dong


# ---------------------------------------------------------------- máy chủ

_NHI_PHAN = {'binary', 'varbinary', 'image', 'bytea', 'tinyblob', 'blob', 'mediumblob', 'longblob'}
_BO = {'timestamp', 'rowversion', 'geography', 'geometry', 'hierarchyid', 'bit', 'tsvector',  # không chứa chữ, hoặc chỉ là bản sao của cột khác
       'point', 'linestring', 'polygon', 'multipoint', 'multilinestring', 'multipolygon', 'geomcollection', 'geometrycollection'}


class _MSSQL:
    """pyodbc. Windows có sẵn driver "SQL Server" đời cũ, có bản mới hơn thì dùng bản mới."""
    LIET_KE = '''SELECT t.TABLE_SCHEMA, t.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, 0
        FROM INFORMATION_SCHEMA.TABLES t JOIN INFORMATION_SCHEMA.COLUMNS c ON c.TABLE_SCHEMA = t.TABLE_SCHEMA AND c.TABLE_NAME = t.TABLE_NAME
        WHERE t.TABLE_TYPE = 'BASE TABLE' AND t.TABLE_NAME <> 'sysdiagrams' ORDER BY 1, 2, c.ORDINAL_POSITION'''
    NHAY = '[', ']'
    THAY = {'sql_variant': 'CONVERT(nvarchar(4000), {})', 'datetimeoffset': 'CONVERT(nvarchar(40), {})', 'xml': 'CONVERT(nvarchar(max), {})'}

    def __init__(self, c):
        import pyodbc
        co = [d for d in pyodbc.drivers() if re.fullmatch(r'ODBC Driver \d+ for SQL Server|SQL Server', d)]
        if not co:
            raise Skip('driver')
        driver = max(co, key=lambda d: int(''.join(filter(str.isdigit, d)) or 0))
        phan = {'DRIVER': driver, 'SERVER': f'{c["may"]},{c["cong"]}' if c['cong'] else c['may'], 'DATABASE': c['ten'], 'ApplicationIntent': 'ReadOnly'}
        phan |= {'UID': c['tk'], 'PWD': c['mk']} if c['tk'] else {'Trusted_Connection': 'yes'}
        if driver != 'SQL Server' and not c['may'].startswith('('):  # LocalDB nằm ngay trên máy này và không hỗ trợ mã hóa
            phan |= {'Encrypt': 'yes', 'TrustServerCertificate': 'yes'}  # máy chủ nội bộ thường dùng chứng chỉ tự ký
        try:
            self.db = pyodbc.connect(';'.join(f'{k}={_nhay(v, "{", "}")}' for k, v in phan.items()), timeout=CHO, autocommit=True)
        except pyodbc.Error as e:
            chu = str(e)
            raise Skip('khong_co' if '(4060)' in chu else 'dang_nhap' if '(18456)' in chu else 'khong_toi') from None
        self.db.timeout = CHO_LENH
        self.db.execute('SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED')  # không giữ khóa làm chậm phần mềm đang dùng database

    def lenh(self, sql):
        return self.db.execute(sql).fetchall()

    def doc(self, cot, bang):
        q = self.db.execute(f'SELECT TOP ({MAX_DB_ROWS + 1}) {cot} FROM {bang}')
        while hang := q.fetchmany(LO):
            yield from hang

    @staticmethod
    def thieu_quyen(e):
        return '(229)' in str(e) or '(230)' in str(e)


class _MySQL:
    LIET_KE = '''SELECT '', c.TABLE_NAME, c.COLUMN_NAME, c.DATA_TYPE, c.CHARACTER_MAXIMUM_LENGTH, t.ENGINE IN ('FEDERATED', 'CONNECT', 'SPIDER')
        FROM information_schema.TABLES t JOIN information_schema.COLUMNS c ON c.TABLE_SCHEMA = t.TABLE_SCHEMA AND c.TABLE_NAME = t.TABLE_NAME
        WHERE t.TABLE_SCHEMA = DATABASE() AND t.TABLE_TYPE IN ('BASE TABLE', 'SYSTEM VERSIONED') ORDER BY 2, c.ORDINAL_POSITION'''
    NHAY = '`', '`'
    THAY = {}

    def __init__(self, c):
        import pymysql
        self.loi = pymysql.err
        try:
            self.db = pymysql.connect(host=c['may'], port=c['cong'] or 3306, user=c['tk'], password=c['mk'].encode(), database=c['ten'], charset='utf8mb4', autocommit=True,
                                      connect_timeout=CHO, read_timeout=CHO_LENH, cursorclass=pymysql.cursors.SSCursor)
        except (pymysql.err.Error, RuntimeError) as e:
            ma = e.args[0] if e.args else 0
            raise Skip('dang_nhap' if ma in (1045, 1698) else 'khong_co' if ma in (1044, 1049) else 'khong_toi' if ma in (2003, 2005, 2013) else 'khac') from None
        self.lenh('SET SESSION TRANSACTION READ ONLY')

    def lenh(self, sql):
        with self.db.cursor() as q:
            q.execute(sql)
            return q.fetchall()

    def doc(self, cot, bang):
        with self.db.cursor() as q:
            q.execute(f'SELECT {cot} FROM {bang} LIMIT {MAX_DB_ROWS + 1}')
            while hang := q.fetchmany(LO):
                yield from hang

    @staticmethod
    def thieu_quyen(e):
        return bool(e.args) and e.args[0] in (1142, 1143)


class _Postgres:
    """Lấy mọi cột dưới dạng chữ. Bảng cha của bảng chia mảnh bị bỏ vì các mảnh đã được đọc riêng."""
    LIET_KE = '''SELECT n.nspname, c.relname, a.attname, t.typname, CASE WHEN t.typname = 'bytea' THEN 0 END, CASE WHEN c.relkind = 'f' THEN 1 ELSE 0 END
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped JOIN pg_type t ON t.oid = a.atttypid
        WHERE c.relkind IN ('r', 'f') AND n.nspname <> 'information_schema' AND left(n.nspname, 3) <> 'pg_' ORDER BY 1, 2, a.attnum'''
    NHAY = '"', '"'
    THAY = {}

    def __init__(self, c):
        import pg8000.native as pg
        try:
            self.db = pg.Connection(c['tk'], host=c['may'], port=c['cong'] or 5432, database=c['ten'], password=c['mk'], timeout=CHO_LENH)
        except pg.DatabaseError as e:
            ma = e.args[0].get('C', '') if e.args and isinstance(e.args[0], dict) else ''
            raise Skip('dang_nhap' if ma.startswith('28') else 'khong_co' if ma in ('3D000', '42501') else 'khac') from None
        except (pg.InterfaceError, OSError):
            raise Skip('khong_toi') from None
        self.lenh('SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY')
        self.lenh('SET row_security = off')  # có luật giấu bớt dòng thì báo lỗi, thay vì âm thầm trả về thiếu
        self.lenh(f"SET statement_timeout = '{CHO_LENH}s'")

    def lenh(self, sql):
        return self.db.run(sql)

    def doc(self, cot, bang):
        self.lenh('BEGIN')
        try:
            self.lenh(f'DECLARE c NO SCROLL CURSOR FOR SELECT {cot} FROM ONLY {bang} LIMIT {MAX_DB_ROWS + 1}')
            while hang := self.lenh(f'FETCH {LO} FROM c'):
                yield from hang
        finally:
            self.lenh('ROLLBACK')

    @staticmethod
    def thieu_quyen(e):
        return bool(e.args) and isinstance(e.args[0], dict) and e.args[0].get('C') == '42501'


_LOP = {'mssql': _MSSQL, 'mysql': _MySQL, 'postgres': _Postgres}
_dang_mo = [None, None]  # [cấu hình, kết nối] dùng lại giữa các bảng trong tiến trình con


def _mo(c):
    if _dang_mo[0] != c:
        _dang_mo[:] = c, _LOP[c['loai']](c)
    return _dang_mo[1]


def liet_ke(c):
    """{'bang': [...]} hoặc {'loi': mã trong LOI}. Mỗi bảng: ten (để hiện), schema, bang, cot [(tên, kiểu, độ dài)], bo (lý do không đọc)."""
    try:
        ra = {}
        for schema, bang, cot, kieu, dai, noi_khac in _mo(c).lenh(_LOP[c['loai']].LIET_KE):
            b = ra.setdefault((schema, bang), {'ten': f'{schema}.{bang}' if schema else bang, 'schema': schema, 'bang': bang, 'cot': [], 'bo': 'db_link' if noi_khac else ''})
            b['cot'].append((cot, kieu.lower(), dai))
        return {'bang': list(ra.values())}
    except Skip as e:
        return {'loi': e.code}
    except Exception:
        return {'loi': 'khac'}


def _chon(may, ten, kieu, dai):
    """Biểu thức SELECT cho một cột, None nếu cột không có chữ để đọc."""
    o = _nhay(ten, *may.NHAY)
    if kieu in _BO:
        return None
    if kieu in _NHI_PHAN:  # không tải nội dung về, chỉ hỏi có hay không; ngắn thì là mã hoặc hash
        return None if dai and 0 < dai <= 64 else f'CASE WHEN {o} IS NULL THEN NULL ELSE {_CO[type(may)]} END'
    return f'{o}::text' if isinstance(may, _Postgres) else may.THAY.get(kieu, '{}').format(o)


_CO = {_MSSQL: '0x01', _MySQL: "x'01'", _Postgres: "'\\x01'::bytea"}


def rows(c, b, info):
    """Các Row của một bảng. c: cấu hình kết nối, b: một phần tử của liet_ke."""
    may = None
    try:
        may = _mo(c)
        cot = [(ten, bt) for ten, kieu, dai in b['cot'] if (bt := _chon(may, ten, kieu, dai))]
        if cot:
            bang = '.'.join(_nhay(x, *may.NHAY) for x in (b['schema'], b['bang']) if x)
            yield from _bang(0, [t for t, _ in cot], may.doc(', '.join(bt for _, bt in cot), bang), info, 'C')
    except GeneratorExit:
        raise
    except Exception as e:
        _dang_mo[:] = None, None  # kết nối có thể đã hỏng, bảng sau mở lại
        raise Skip('db_denied' if may and not isinstance(e, Skip) and may.thieu_quyen(e) else 'db_error') from None
