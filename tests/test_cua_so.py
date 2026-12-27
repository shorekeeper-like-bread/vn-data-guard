"""Cửa sổ riêng: chỉ nói chuyện với 127.0.0.1, mở lần hai và đóng đúng cách, không mở được thì lùi về trình duyệt."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import generate
import httpx
import pypdfium2 as pdfium
import pytest

import vndataguard
from vndataguard import cua_so, keys
from vndataguard.store import Store
from vndataguard.worker import analyze

GOC = Path(vndataguard.__file__).parents[1]
EXE = GOC / 'dist' / 'VN Data Guard' / 'VN Data Guard.exe'
TRINH_DUYET = f'"{Path(sys.executable).as_posix()}" -c pass %s'  # thay cho trình duyệt thật của người đang dùng máy
user32 = ctypes.WinDLL('user32')
HWND = user32.FindWindowW.restype = ctypes.c_void_p


@pytest.fixture(params=['mã nguồn', 'bản .exe'])
def ban(request, tmp_path):
    """(lệnh mở phần mềm, thư mục dữ liệu của nó). Dữ liệu nằm trong thư mục tạm, không đụng dữ liệu thật của máy này."""
    if request.param == 'mã nguồn':
        pytest.importorskip('webview')
        shutil.copytree(GOC / 'vndataguard', tmp_path / 'vndataguard', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy(GOC / 'khoi_dong.py', tmp_path)
        return [sys.executable, 'khoi_dong.py'], tmp_path / 'data'
    dong_goi = EXE.with_name('_internal')
    if not EXE.exists() or dong_goi.stat().st_mtime < max(f.stat().st_mtime for f in (GOC / 'vndataguard').rglob('*.*') if f.suffix != '.pyc'):
        pytest.skip('chưa đóng gói, hoặc bản .exe cũ hơn mã nguồn')
    return [str(EXE)], tmp_path / 'VN Data Guard'


def cho(dieu_kien, giay=90):  # rộng tay để máy bận không làm trượt oan
    for _ in range(giay * 10):
        if dieu_kien():
            return
        time.sleep(0.1)
    raise AssertionError('chờ quá lâu')


def dang_chay(p, chay, cu=b''):
    """[link, cửa sổ] khi phần mềm đã mở xong. cu: nội dung run.dat của lần chạy trước."""
    def doc():
        try:
            return chay.read_bytes()
        except OSError:
            return b''
    cho(lambda: p.poll() is not None or doc() not in (b'', cu))
    return json.loads(keys.unprotect(doc()))


def giau(hwnd):
    """Đưa cửa sổ ra ngoài màn hình, khỏi vướng người đang dùng máy."""
    cho(lambda: user32.IsWindowVisible(HWND(hwnd)))  # Windows tạo cửa sổ trước rồi mới hiện
    user32.SetWindowPos(HWND(hwnd), HWND(1), -6000, 0, 0, 0, 0x11)


def bam_x(hwnd):
    user32.PostMessageW(HWND(hwnd), 0x10, None, None)


def test_cua_so_that_chi_noi_chuyen_voi_may_nay(ban, tmp_path):
    lenh, data = ban
    nhat_ky, chay = tmp_path / 'mang.json', data / 'run.dat'
    moi_truong = {**os.environ, 'LOCALAPPDATA': str(tmp_path), 'PYTHONDONTWRITEBYTECODE': '1', 'BROWSER': TRINH_DUYET}
    p = subprocess.Popen(lenh, cwd=tmp_path, env=moi_truong)
    q = None
    try:
        hwnd = dang_chay(p, chay)[1]
        giau(hwnd)
        cu = chay.read_bytes()
        bam_x(hwnd)  # đóng khi khung còn đang khởi động
        q = subprocess.Popen(lenh, cwd=tmp_path, env={**moi_truong, 'WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS': f'--log-net-log="{nhat_ky}"'})  # rồi mở lại ngay
        assert p.wait(20) == 0
        link, hwnd = dang_chay(q, chay, cu)
        giau(hwnd)
        assert subprocess.run(lenh, cwd=tmp_path, env=moi_truong, timeout=30).returncode == 0 and q.poll() is None  # mở lần hai chỉ gọi lại cửa sổ cũ
        time.sleep(12)  # khung không bị chặn thì gọi về Microsoft trong những giây đầu
        bam_x(hwnd)
        assert q.wait(20) == 0
    finally:
        p.kill()
        if q:
            q.kill()
    assert not (data / 'vndataguard.log').read_bytes()  # đóng sớm không bị coi là khung hỏng

    def khong_dau_vet():
        """Máy bận thì thư mục tạm của khung có thể còn sót đến lần mở sau, nhưng không được chứa địa chỉ hay mã vào trang."""
        try:
            sot = b''.join(f.read_bytes() for f in (data / 'webview').rglob('*') if f.is_file()).replace(b'\0', b'')  # bỏ byte 0 để thấy cả chữ UTF-16
        except OSError:  # tiến trình phụ của khung còn giữ file
            return False
        return not [x for x in link.split('//')[1].split('/open?k=') if x.encode() in sot]
    cho(khong_dau_vet, 20)

    log = json.loads(nhat_ky.read_text(encoding='utf-8'))
    for co in ('--proxy-server=http://127.0.0.1:9', '--host-resolver-rules', '--disable-background-networking', '--edge-webview-disable-crash-reporting'):
        assert co in log['constants']['clientInfo']['command_line'], co
    loai, su_kien = log['constants']['logEventTypes'], log['events']
    assert set(re.findall(r'(?:https?|wss?)://([\w.-]+|\[[\da-f:]+\])', json.dumps(su_kien))) == {'127.0.0.1'}
    noi_toi = {e['params']['address'] for e in su_kien if e['type'] == loai['TCP_CONNECT_ATTEMPT'] and 'address' in e.get('params', {})}
    assert noi_toi == {link.split('/')[2]}
    assert not [e for e in su_kien if e['type'] == loai['UDP_BYTES_SENT']]  # khung có mở socket UDP để dò xem máy có IPv6 không, nhưng không gửi gì


def test_may_thieu_webview2_van_quet_duoc(ban, tmp_path):
    """Phép thử này cũng cho thấy bản .exe mang đủ tiến trình con, thư viện đọc file, giao diện và font."""
    lenh, data = ban
    nguon = tmp_path / 'tài liệu' / 'files'
    generate.main(2026, nguon.parent)
    co_san = user32.FindWindowW('#32770', cua_so.TEN)  # của người đang dùng máy, đừng bấm vào
    p = subprocess.Popen(lenh, cwd=tmp_path, env={**os.environ, 'LOCALAPPDATA': str(tmp_path), 'PYTHONDONTWRITEBYTECODE': '1', 'WEBVIEW2_BROWSER_EXECUTABLE_FOLDER': str(tmp_path),
                                                  'BROWSER': TRINH_DUYET})

    def hop_thoai():
        h = user32.FindWindowW('#32770', cua_so.TEN)
        return h if h != co_san else None
    try:
        link, hwnd = dang_chay(p, data / 'run.dat')
        cho(hop_thoai)
        giau(hop_thoai())
        assert not hwnd
        with httpx.Client(base_url=link.split('/open')[0], headers={'origin': link.split('/open')[0]}, follow_redirects=True, timeout=60, trust_env=False) as web:
            csrf = re.search(r'name="csrf" value="([^"]+)"', web.get(link).text)[1]
            assert web.post('/scan', data={'path': str(nguon), 'csrf': csrf}).status_code == 200
            cho(lambda: not web.get('/scan/1/status').json()['running'])
            bao_cao = web.get('/scan/1/report.pdf').content
        bam_x(hop_thoai())  # hộp thoại chỉ có nút OK nên bấm X cũng là OK
        assert p.wait(60) == 0
    finally:
        p.kill()
    mong_doi = Counter()
    for f in nguon.rglob('*.*'):
        mong_doi.update(analyze(str(f), str(f.relative_to(nguon)), b'khoa')['counts'])
    kq = Store(data / 'vndataguard.db').overview(1)
    assert {k: n for k, (n, _) in kq['kinds'].items()} == mong_doi and kq['files'] >= 80
    assert 'File cần xử lý trước' in ' '.join(t.get_textpage().get_text_range() for t in pdfium.PdfDocument(bao_cao))


def test_khong_mo_duoc_cua_so_thi_dung_trinh_duyet(monkeypatch):
    goi, state = [], SimpleNamespace(cua_so=None, scan=None)
    monkeypatch.setitem(sys.modules, 'vndataguard.khung', None)  # như máy thiếu WebView2: nạp module này là lỗi
    monkeypatch.setattr(cua_so.webbrowser, 'open', goi.append)
    monkeypatch.setattr(cua_so, 'bao', lambda chu, *_: goi.append(chu))
    cua_so.chay('link', state, goi.append)
    assert goi[:2] == [0, 'link'] and 'thiếu Microsoft Edge WebView2' in goi[2] and state.cua_so is None


@pytest.mark.parametrize('nut, dong', [(6, True), (7, False)])
def test_dong_khi_dang_quet_thi_hoi_lai(monkeypatch, nut, dong):
    huy = threading.Event()
    quet = SimpleNamespace(running=True, cancel=huy.set, luong=threading.Thread(target=huy.wait, daemon=True))
    quet.luong.start()
    monkeypatch.setattr(cua_so, 'bao', lambda *_: nut)
    assert cua_so.cho_dong(quet) is dong and huy.is_set() is dong
    assert cua_so.cho_dong(None) and cua_so.cho_dong(SimpleNamespace(running=False))
    huy.set()
