"""Duyệt thư mục, tiến trình con, hủy, và các file không được phép đọc."""
import _winapi
import ctypes
import os
import threading
import time

import pytest

from vndataguard import scanner
from vndataguard.store import Store

KEY = b'k' * 32
P = '0901234567'


def quet(tmp_path, root):
    s = scanner.Scan(Store(tmp_path / 'a.db'), KEY, str(root))
    s.luong.join(60)
    assert not s.running
    ds = s.store._doc('SELECT * FROM file WHERE scan_id = ?', s.id)
    return s, {f['path']: (f['status'], f['reason'], f['score']) for f in ds}


@pytest.fixture
def root(tmp_path):
    (tmp_path / 'root').mkdir()
    return tmp_path / 'root'


def test_quet_va_cac_ly_do_bo_qua(tmp_path, root):
    ngoai = tmp_path / 'ngoai'
    ngoai.mkdir()
    (ngoai / 'bi mat.txt').write_text(f'SĐT {P}', encoding='utf-8')
    _winapi.CreateJunction(str(ngoai), str(root / 'duong tat'))
    (root / 'a.txt').write_text(f'SĐT {P}', encoding='utf-8')
    (root / '~$a.docx').write_bytes(b'x')
    (root / 'may.txt').write_text('x')
    ctypes.windll.kernel32.SetFileAttributesW(str(root / 'may.txt'), 0x1000)  # như file OneDrive chưa tải về
    sau = root / ('d' * 100) / ('e' * 100) / ('f' * 100)
    os.makedirs(scanner.long_path(sau))
    with open(scanner.long_path(sau / 'dai.txt'), 'w', encoding='utf-8') as f:
        f.write(f'SĐT {P}')
    (root / 'hỏng\ud800 📁.txt').write_text(f'SĐT {P}', encoding='utf-8')  # NTFS cho phép tên có ký tự Unicode hỏng
    (root / f'KH {P}').mkdir()
    (root / f'KH {P}' / 'b.txt').write_text('không có gì', encoding='utf-8')
    khoa = _winapi.CreateFile(str(root / 'a2.txt'), 0x40000000, 0, 0, 2, 0, 0)  # đang bị chương trình khác giữ riêng
    try:
        s, kq = quet(tmp_path, root)
    finally:
        _winapi.CloseHandle(khoa)
    assert kq == {
        'a.txt': ('ok', '', 4), 'a2.txt': ('skipped', 'locked', 0), 'duong tat': ('skipped', 'link', 0), 'may.txt': ('skipped', 'cloud', 0), '~$a.docx': ('skipped', 'office_temp', 0),
        'KH 090*****67\\b.txt': ('ok', '', 4), '\\'.join(['d' * 100, 'e' * 100, 'f' * 100, 'dai.txt']): ('ok', '', 4),
        'hỏng? 📁.txt': ('ok', '', 4)}
    assert s.done == s.total == 8 and s.store.scan(s.id)['status'] == 'done'


def test_khong_quet_database_cua_chinh_minh(root, monkeypatch):
    (root / 'data').mkdir()
    (root / 'data' / 'vndataguard.db').write_bytes(b'x')
    monkeypatch.setattr(scanner, 'DATA', root / 'data')
    assert scanner.walk(str(root)) == []


def test_huy(tmp_path, root):
    for i in range(300):
        (root / f'{i}.txt').write_text('x')
    s = scanner.Scan(Store(tmp_path / 'a.db'), KEY, str(root))
    while s.done < 3:
        time.sleep(0.01)
    s.cancel()
    s.luong.join(10)
    assert not s.running and 3 <= s.done < 300 and s.store.scan(s.id)['status'] == 'cancelled'


def sap(conn, key):
    conn.recv()
    os._exit(3)


def treo(conn, key):
    conn.recv()
    time.sleep(60)


def cham(conn, key):
    conn.recv()
    for _ in range(12):  # file scan dài: lâu hơn hạn cứng nhưng vẫn báo nhịp sau mỗi ảnh
        time.sleep(1)
        conn.send_bytes(b'')
    conn.send_bytes(b'{"status": "ok"}')
    time.sleep(60)


def test_file_dai_nhung_van_bao_nhip(monkeypatch):
    monkeypatch.setattr(scanner, 'FILE_SECONDS', -2)  # hạn 8 giây: máy bận thì riêng mở tiến trình con đã mất hơn 2 giây
    con = scanner.Child(KEY, cham)
    assert con.run('x', 'x', '', threading.Event()) == {'status': 'ok'}
    con.close()


def test_tien_trinh_con_sap_hoac_treo(monkeypatch):
    huy = threading.Event()
    for ham, ly_do, han in ((sap, 'crash', 60), (treo, 'timeout', -8)):  # -8: hạn cứng còn 2 giây
        monkeypatch.setattr(scanner, 'FILE_SECONDS', han)
        con = scanner.Child(KEY, ham)
        assert con.run('x', 'x', '', huy) == {'status': 'skipped', 'reason': ly_do} and con.p is None
    huy.set()
    con = scanner.Child(KEY, treo)
    assert con.run('x', 'x', '', huy) is None and con.p is None
