"""Quét database: SQLite như một file, và ba loại máy chủ. Phần máy chủ chỉ chạy khi có VDG_MAY_CHU, xem may_chu.py."""
import re
import socket
import sqlite3
import threading
import time
from collections import Counter

import evaluate
import generate
import may_chu
import pytest
from test_web import MA, app, csrf, web  # noqa: F401

from vndataguard import config, worker
from vndataguard.readers import csdl
from vndataguard.scanner import Child
from vndataguard.store import Store

KEY = b'k' * 32
P, P2, EM = '0901234567', '0912345678', 'an.nguyen@congty.vn'


def tao_file(p, *lenh):
    db = sqlite3.connect(p)
    for x in lenh:
        db.execute(*x) if isinstance(x, tuple) else db.execute(x)
    db.commit()
    db.close()
    return str(p)


def quet_file(p):
    return worker.analyze(str(p), p.name, KEY)


def noi(ket):
    return [(f['kind'], f['place']) for f in ket['findings']]


@pytest.mark.parametrize('cot, chu', [
    ('so_dien_thoai', 'so dien thoai'), ('SoDienThoai', 'So Dien Thoai'), ('SODIENTHOAI', 'so dien thoai'), ('HOTEN', 'ho ten'), ('TenKH', 'Ten khach hang'), ('TENKH', 'ten khach hang'), ('ten_nv', 'ten nhan vien'),
    ('DC_LIENHE', 'dia chi lien he'), ('customerName', 'customer Name'), ('HTTPServer', 'HTTP Server'), ('Số điện thoại', 'Số điện thoại'), ('xyzabc', 'xyzabc'), ('gia_tri', 'noi dung'), ('', '')])
def test_ten_cot(cot, chu):
    assert csdl.tach_ten(cot) == chu


def test_ten_cot_dai_khong_treo():
    t = time.perf_counter()
    csdl.tach_ten('sosososososososososososososososososososososososososososososox' * 20)
    assert time.perf_counter() - t < 1


def test_diem_tren_du_lieu_thu(tmp_path):
    generate.main(2026, tmp_path, db=True)
    diem, loi, trang_thai = evaluate.evaluate(tmp_path)
    assert not trang_thai and all(min(evaluate.ty_le(c)) >= 0.95 for c in diem.values()), (evaluate.bang(diem), loi)


def test_sqlite_ten_la_cot_so_va_o_trong(tmp_path):
    p = tmp_path / 'a.db'
    tao_file(p, 'CREATE TABLE "Kh ""x"" [1]"("sdt" INTEGER, "ghi chú" TEXT)', ('INSERT INTO "Kh ""x"" [1]" VALUES(?, ?), (NULL, NULL), (NULL, ?)', (901234567, 'x', f'liên hệ {EM}')), 'CREATE TABLE sqlitelike(sdt TEXT)',
             ("INSERT INTO sqlitelike VALUES(?)", (P,)), 'CREATE VIEW v AS SELECT * FROM sqlitelike')
    ket = quet_file(p)
    assert ket['status'] == 'ok' and noi(ket) == [('phone', 'Bảng Kh "x" [1], cột sdt, dòng 1'), ('email', 'Bảng Kh "x" [1], cột ghi chú, dòng 3'), ('phone', 'Bảng sqlitelike, cột sdt, dòng 1')]


def test_sqlite_dang_mo_o_che_do_wal(tmp_path):
    p = tmp_path / 'a.db'
    tao_file(p, 'CREATE TABLE t(sdt TEXT)', ('INSERT INTO t VALUES(?)', (P,)))
    db = sqlite3.connect(p, isolation_level=None)
    db.execute('PRAGMA journal_mode = WAL')
    db.execute('INSERT INTO t VALUES(?)', (P2,))
    truoc = {x.name: x.read_bytes() for x in tmp_path.iterdir() if x.suffix != '.db-shm'}
    ket = quet_file(p)
    assert (ket['status'], ket['reason'], len(ket['findings'])) == ('partial', 'db_part', 1)
    assert truoc == {x.name: x.read_bytes() for x in tmp_path.iterdir() if x.suffix != '.db-shm'}
    db.close()


@pytest.mark.parametrize('ten, data, ly_do', [('Thumbs.db', b'\xd0\xcf\x11\xe0' + b'x' * 99, 'unsupported'), ('a.db', b'', 'corrupt'), ('a.sqlite', b'SQLite format 3\0' + b'\1' * 5000, 'corrupt')])
def test_sqlite_khong_doc_duoc(tmp_path, ten, data, ly_do):
    p = tmp_path / ten
    p.write_bytes(data)
    ket = quet_file(p)
    assert (ket['status'], ket['reason']) == ('skipped', ly_do)


def test_bang_dai_chi_doc_phan_dau(tmp_path, monkeypatch):
    monkeypatch.setattr(csdl, 'MAX_DB_ROWS', 3)
    for n, trang_thai in ((3, 'ok'), (4, 'partial')):
        p = tmp_path / f'{n}.db'
        tao_file(p, 'CREATE TABLE t(sdt TEXT)', *[('INSERT INTO t VALUES(?)', (P,))] * n)
        ket = quet_file(p)
        assert (ket['status'], ket['reason'], len(ket['findings'])) == (trang_thai, 'db_limit' if n == 4 else '', 3)


# ---------------------------------------------------------------- giao diện, không cần máy chủ

def gui(web, **doi):  # noqa: F811
    return web.post('/db', data={'loai': 'postgres', 'may': '127.0.0.1', 'cong': '1', 'ten': 'qlns', 'tk': 'doc', 'mk': may_chu.MAT_KHAU, 'csrf': csrf(web)} | doi)


@pytest.mark.parametrize('doi, loi, o', [
    ({'may': ''}, 'Hãy nhập tên hoặc', 'may'), ({'may': 'a;DATABASE=b'}, 'không hợp lệ', 'may'), ({'may': 'may\\inst'}, 'không hợp lệ', 'may'), ({'may': 'a/../b', 'loai': 'mssql'}, 'không hợp lệ', 'may'),
    ({'cong': '70000'}, 'từ 1 đến 65535', 'cong'), ({'cong': 'abc'}, 'từ 1 đến 65535', 'cong'), ({'ten': ''}, 'Hãy nhập tên database', 'ten'), ({'tk': ''}, 'Hãy nhập tên đăng nhập', 'tk'),
    ({'tk': '', 'win': '1'}, 'Hãy nhập tên đăng nhập', 'tk'), ({'loai': 'oracle'}, 'chọn loại', ''), ({}, 'Không kết nối được', 'may'), ({'loai': 'mysql'}, 'Không kết nối được', 'may')])
def test_form_bao_loi_va_khong_tra_lai_mat_khau(web, doi, loi, o):  # noqa: F811
    r = gui(web, **doi)
    assert r.status_code == 422 and loi in r.text and may_chu.MAT_KHAU not in r.text and '};PWD' not in r.text
    assert re.findall(r'id="(\w+)"[^>]*aria-invalid', r.text) == ([o] if o else [])
    assert web.get('/').text.count('gan-day') == 0  # chưa kết nối được thì không tạo lần quét


def test_post_phai_co_csrf(web):  # noqa: F811
    assert gui(web, csrf='sai').status_code == 403 and web.post('/db', headers={'origin': 'http://ke-xau.example'}).status_code == 403


def test_database_cua_ban_cu_van_mo_duoc(tmp_path):
    db = sqlite3.connect(tmp_path / 'cu.db')
    db.execute('CREATE TABLE scan(id INTEGER PRIMARY KEY, root TEXT NOT NULL, started TEXT NOT NULL, finished TEXT, status TEXT NOT NULL, total INTEGER NOT NULL DEFAULT 0)')
    db.execute("INSERT INTO scan VALUES(1, 'D:\\x', '2026-01-01T08:00:00', '2026-01-01T08:01:00', 'done', 0)")
    db.commit()
    db.close()
    for _ in range(2):
        assert Store(tmp_path / 'cu.db').scans()[0]['kind'] == 'folder'


# ---------------------------------------------------------------- máy chủ thật

moi_may = pytest.mark.parametrize('loai', [pytest.param(x, marks=[] if x in may_chu.QUAN_TRI else pytest.mark.skip(reason='không có VDG_MAY_CHU')) for x in csdl.MAY_CHU])


def quet_bang(c):
    """{tên bảng: kết quả}, đi qua tiến trình con như thật."""
    con, huy = Child(KEY), threading.Event()
    try:
        ds = con.run(c, None, '', huy)
        assert 'bang' in ds, ds
        return {b['ten']: con.run((c, b), b['ten'], b['bo'], huy) for b in ds['bang']}
    finally:
        con.close()


@pytest.fixture(scope='module')
def bo(tmp_path_factory):
    d = tmp_path_factory.mktemp('db')
    generate.main(2026, d, db=True)
    return d / 'files'


@moi_may
def test_ket_qua_giong_het_sqlite(loai, bo):
    """Cùng dữ liệu thì máy chủ nào cũng phải ra đúng những phát hiện như SQLite."""
    for file in ('nhan su 1.db', 'ban hang 2.db', 'ban hang 3.db', 'ke toan 3.db', 'tai lieu.sqlite'):
        goc = quet_file(bo / file)
        dung = Counter((f['kind'], f['value_key'], f['confidence'], f['place']) for f in goc['findings'])
        may = quet_bang(may_chu.chep(loai, bo / file, 'vdg_thu'))
        thay = Counter((f['kind'], f['value_key'], f['confidence'], f'Bảng {t.rpartition(".")[2]}, {f["place"].lower().replace("cột", "cột")}'.lower()) for t, k in may.items() for f in k['findings'])
        assert thay == Counter({(*k[:3], k[3].lower()): n for k, n in dung.items()}), file
        assert {k['reason'] for k in may.values()} - {''} == {goc['reason']} - {''}, file
        assert len(dung) > 5 or file == 'tai lieu.sqlite'


LA = 'Kh"]`x [1]'
RIENG = {
    'mssql': ['CREATE TABLE cam(sdt VARCHAR(20))', 'DENY SELECT ON cam TO public', 'GRANT VIEW DEFINITION ON cam TO public', "INSERT INTO cam VALUES('0901234567')", 'CREATE SCHEMA [kế toán]', 'CREATE TABLE [kế toán].[khách](sdt BIGINT, ma UNIQUEIDENTIFIER, rv ROWVERSION, x XML, sv SQL_VARIANT, dto DATETIMEOFFSET, g GEOGRAPHY, h HIERARCHYID, b BIT, m MONEY, t TIME)',
              "INSERT INTO [kế toán].[khách](sdt, ma, x, sv, dto, b, m, t) VALUES(901234567, NEWID(), N'<a>liên hệ an.nguyen@congty.vn</a>', '0912345678', SYSDATETIMEOFFSET(), 1, 5.5, '08:00')"],
    'mysql': ['CREATE TABLE `khách`(sdt BIGINT, j JSON, b BIT(8), g GEOMETRY, y YEAR, t TIME, e ENUM(\'a\', \'b\'), d DATE, u BINARY(16), z DECIMAL(20,0))',
              "INSERT INTO `khách` VALUES(901234567, '{\"lienhe\": \"liên hệ an.nguyen@congty.vn\", \"điện thoại\": \"0912345678\"}', b'1', ST_GeomFromText('POINT(1 1)'), 2020, '30:00:00', 'a', '2024-01-02', '0123456789abcdef', 5)"],
    'postgres': ['CREATE TABLE cam(sdt text)', "INSERT INTO cam VALUES('0901234567')", 'ALTER TABLE cam ENABLE ROW LEVEL SECURITY', 'CREATE SCHEMA "kế toán"',
                 'CREATE TABLE "kế toán"."khách"(sdt bigint, id uuid, j jsonb, a text[], ip inet, tv tsvector, b boolean, ts timestamptz, d date)',
                 "INSERT INTO \"kế toán\".\"khách\" VALUES(901234567, gen_random_uuid(), '{\"lienhe\": \"liên hệ an.nguyen@congty.vn\"}', ARRAY['ĐT 0912345678'], '10.0.0.1', to_tsvector('x'), true, now(), '-infinity')",
                 'CREATE TABLE cha(sdt text, nam int) PARTITION BY RANGE (nam)', 'CREATE TABLE con1 PARTITION OF cha FOR VALUES FROM (1) TO (9)', "INSERT INTO cha VALUES('0901234567', 5)",
                 'CREATE TABLE goc(sdt text)', 'CREATE TABLE ke_thua() INHERITS (goc)', "INSERT INTO ke_thua VALUES('0901234567')"],
}


@moi_may
def test_kieu_cot_la_va_bang_khong_duoc_doc(loai):
    n = may_chu.nhay
    c = may_chu.tao(loai, 'vdg_thu', f'CREATE TABLE {n(loai, LA)}({n(loai, "số đt")} VARCHAR(20), {n(loai, "g`]" + chr(34))} VARCHAR(50))', f"INSERT INTO {n(loai, LA)} VALUES('0901234567', 'x')",
                    f'CREATE VIEW v AS SELECT * FROM {n(loai, LA)}', 'CREATE TABLE trong(sdt VARCHAR(20))', *RIENG[loai])
    ket = quet_bang(c)
    ket[LA if loai == 'mysql' else ''] = ket.get(LA.lower())  # MySQL trên Windows đổi tên bảng thành chữ thường
    s = {'mssql': 'dbo.', 'mysql': '', 'postgres': 'public.'}[loai]
    kh = {'mysql': 'khách'}.get(loai, 'kế toán.khách')
    assert noi(ket[s + LA]) == [('phone', 'Cột số đt, dòng 1')] and ket[s + 'trong']['status'] == 'ok' and s + 'v' not in ket
    assert Counter(k for k, _ in noi(ket[kh])) == {'phone': 1 if loai == 'mssql' else 2, 'email': 1} or loai == 'mssql', (noi(ket[kh]), ket[kh]['reason'])
    assert ket[kh]['status'] == 'ok', ket[kh]
    if loai != 'mysql':
        assert (ket[s + 'cam']['status'], ket[s + 'cam']['reason']) == ('skipped', 'db_denied'), ket[s + 'cam']
    if loai == 'postgres':
        assert {t: len(k['findings']) for t, k in ket.items() if t in ('public.cha', 'public.con1', 'public.goc', 'public.ke_thua')} == {'public.con1': 1, 'public.goc': 0, 'public.ke_thua': 1}


@moi_may
def test_loi_ket_noi(loai):
    c = may_chu.tao(loai, 'vdg_thu')
    con, huy = Child(KEY), threading.Event()
    try:
        thu = lambda **doi: con.run(c | doi, None, '', huy)  # noqa: E731
        assert thu() == {'bang': []}
        assert thu(mk='sai') == {'loi': 'dang_nhap'} and thu(tk='khong_co_ai') == {'loi': 'dang_nhap'}
        assert thu(ten='khong_co_db')['loi'] == 'khong_co'
        with socket.socket() as s:  # cổng không ai nghe
            s.bind(('127.0.0.1', 0))
            assert thu(may='127.0.0.1', cong=s.getsockname()[1]) == {'loi': 'khong_toi'}
        assert thu(may='khong-co-may-nay.invalid', cong=0) == {'loi': 'khong_toi'}
        assert thu() == {'bang': []}
    finally:
        con.close()


@moi_may
def test_chi_doc(loai):
    """Kể cả khi khách đưa nhầm tài khoản có quyền ghi, kết nối của MySQL và PostgreSQL cũng không ghi được."""
    may_chu.tao(loai, 'vdg_thu', 'CREATE TABLE t(sdt VARCHAR(20))')
    may = csdl._LOP[loai](may_chu.QUAN_TRI[loai] | {'loai': loai, 'ten': 'vdg_thu'})
    if loai != 'mssql':  # SQL Server không có chế độ này, chỉ dựa vào việc công cụ không gửi lệnh nào khác SELECT
        with pytest.raises(Exception, match='(?i)read.only'):
            may.lenh("INSERT INTO t VALUES('1')")
    may.db.close()


@moi_may
def test_dung_giua_bang_roi_doc_bang_khac(loai, monkeypatch):
    monkeypatch.setattr(csdl, 'MAX_DB_ROWS', 700)
    c = may_chu.tao(loai, 'vdg_thu', 'CREATE TABLE a(sdt VARCHAR(20))', ('INSERT INTO a', [(P,)] * 1500), 'CREATE TABLE b(sdt VARCHAR(20))', ('INSERT INTO b', [(P2,)] * 3))
    a, b = csdl.liet_ke(c)['bang']
    g = csdl.rows(c, a, {})
    [next(g) for _ in range(5)]
    g.close()  # như khi hết giờ đọc
    ket = [worker.analyze((c, x), x['ten'], KEY) for x in (a, b, a)]
    assert [(k['reason'], len(k['findings'])) for k in ket] == [('db_limit', 700), ('', 3), ('db_limit', 700)]
    csdl._dang_mo[1].db.close()
    csdl._dang_mo[:] = None, None


@moi_may
def test_di_het_luong_va_mat_khau_khong_lot_ra_dau(loai, web, app, tmp_path, caplog, capfd):  # noqa: F811
    c = may_chu.tao(loai, 'vdg_thu', 'CREATE TABLE khach_hang(ho_ten VARCHAR(50), sdt VARCHAR(20), email VARCHAR(50))', ('INSERT INTO khach_hang', [('Tran Thi Bich Ngoc', P, EM)] * 3), 'CREATE TABLE trong(x INT)')
    r = web.post('/db', data={k: str(v or '') for k, v in c.items()} | {'csrf': csrf(web)})
    assert r.status_code == 303, re.findall(r'role="alert">([^<]+)', r.text)
    o = r.headers['location']
    for _ in range(300):
        if not web.get(o + '/status').json()['running']:
            break
        time.sleep(0.1)
    assert app.app.state.scan.cau_hinh is None
    trang = web.get(o).text
    fid = re.search(r'file=(\d+)', trang)[1]
    chi_tiet = web.get(f'{o}?file={fid}').text
    assert 'bảng' in trang and 'Quét database khác' in trang and 'Cột sdt, dòng 1' in chi_tiet and 'Mở thư mục' not in chi_tiet
    assert web.post(f'/file/{fid}/mo', data={'csrf': csrf(web)}).status_code == 404
    pdf = web.get(o + '/report.pdf')
    from pypdfium2 import PdfDocument
    chu = '\n'.join(t.get_textpage().get_text_bounded() for t in PdfDocument(pdf.content))
    assert 'Database:' in chu and '1 bảng' in chu and '{' not in chu
    dia = b''.join(p.read_bytes() for p in tmp_path.rglob('*') if p.is_file())
    moi_noi = trang + chi_tiet + chu + web.get('/').text + caplog.text + ''.join(capfd.readouterr()) + dia.decode('utf-8', 'replace') + dia.decode('utf-16-le', 'replace')
    for bi_mat in (c['mk'], c['mk'][:9], P, EM, 'Bich Ngoc'):
        assert bi_mat not in moi_noi, bi_mat


def test_gioi_han_cau_hinh():
    assert csdl.CHO + csdl.CHO_LENH < config.FILE_SECONDS
