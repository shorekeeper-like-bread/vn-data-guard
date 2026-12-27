"""Quét nhiều máy: quét ngầm bằng dòng lệnh, file kết quả đã che, và gộp trên máy chính."""
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time

import pypdfium2 as pdfium
import pytest
from starlette.testclient import TestClient

from vndataguard import nhieu_may, report
from vndataguard.nhieu_may import LOI_DOC, Gop, XuatFile, doc
from vndataguard.scanner import Scan
from vndataguard.store import Store
from vndataguard.web import create_app

from test_web import GOC, MA, csrf

CCCD = '079201012345'
KHOA = '0123456789abcdef' * 2


@pytest.fixture
def chay(tmp_path, monkeypatch):
    """Chạy lệnh quét ngầm ngay trong tiến trình test, dữ liệu riêng của máy nằm ở tmp_path/<máy>."""
    chung = tmp_path / 'chung'
    chung.mkdir()

    def lam(may, nguon, xuat=chung):
        monkeypatch.setenv('COMPUTERNAME', may)
        monkeypatch.setattr(nhieu_may, 'DATA', tmp_path / f'rieng {may}')
        return nhieu_may.chay(['--quet', str(nguon), '--xuat', str(xuat)])
    lam.chung = chung
    return lam


def nguon(tmp_path, ten='tai lieu', chu=f'Số CCCD: {CCCD}'):
    d = tmp_path / ten
    d.mkdir()
    (d / 'a.txt').write_text(chu, encoding='utf-8')
    (d / 'b.xyz').write_text('x')
    return d


def gop(store, thu_muc):
    g = Gop(store, b'k' * 32, str(thu_muc))
    g.luong.join()
    return g


def viet(p, *dong):
    with gzip.open(p, 'wt', encoding='utf-8') as f:
        f.writelines(json.dumps(d) + '\n' for d in dong)


def mau(**doi):
    dau = {'vdg': 1, 'may': 'KT01', 'goc': 'D:\\Tai lieu', 'luc': '2026-12-01T08:00:00'}
    ph = ['cccd', '079*******45', KHOA, 'Dòng 1', 95, 'có nhãn']
    tep = {'ten': 'a.txt', 'khoa': KHOA, 'tt': 'ok', 'ly_do': '', 'anh': 0, 'dem': {'cccd': 1}, 'ph': [ph]}
    return [dau | doi.get('dau', {}), tep | doi.get('tep', {}), {'het': 1} | doi.get('cuoi', {})]


def test_hai_may_quet_roi_gop(chay, tmp_path):
    a, b = nguon(tmp_path, 'ke toan'), nguon(tmp_path, 'nhan su', 'không có gì')
    assert chay('KT01', a) == 0 and chay('NS02', b) == 0
    assert chay('KT01', a) == 0  # chạy lại theo lịch thì ghi đè, không sinh file mới
    tep = sorted(p.name for p in chay.chung.iterdir())
    assert len(tep) == 2 and tep[0].startswith('KT01-') and tep[1].startswith('NS02-') and all(t.endswith('.vdg') for t in tep)
    assert not list(tmp_path.glob('rieng */xuat-*'))

    st = Store(tmp_path / 'chinh.db')
    g = gop(st, chay.chung)
    s = st.scan(g.id)
    assert (s['kind'], s['status'], s['total'], g.done) == ('may', 'done', 4, 2)
    assert [(m['may'], m['files'], m['co'], m['chua']) for m in st.nguon(g.id)] == [('KT01', 2, 1, 1), ('NS02', 2, 0, 1)]
    f, = st.risky(g.id)[0]
    rieng = Store(tmp_path / 'rieng.db')
    x = Scan(rieng, b'k' * 32, str(a))
    x.luong.join()
    r, = rieng.risky(x.id)[0]
    assert f['path'] == f'KT01: {a}\\a.txt' and (f['score'], f['level']) == (r['score'], r['level'])  # điểm giống hệt khi quét tại chỗ


def test_file_xuat_va_log_khong_co_gia_tri_goc(chay, tmp_path):
    d = nguon(tmp_path, f'ho so {CCCD}')
    assert chay('KT01', d) == 0
    p, = chay.chung.iterdir()
    chu = gzip.decompress(p.read_bytes()).decode()
    assert 'cccd' in chu and '*' in chu
    for noi in (chu, p.name, *(f.read_bytes().decode('latin-1') for f in (tmp_path / 'rieng KT01').iterdir())):
        assert CCCD not in noi and CCCD.lstrip('0') not in noi


@pytest.mark.parametrize('sai', ['nguon', 'xuat', 'thieu'])
def test_sai_thi_bao_ma_loi_va_ghi_log(chay, tmp_path, sai):
    d = nguon(tmp_path)
    if sai == 'thieu':
        chay('KT01', d / 'khong co')  # để DATA trỏ vào thư mục tạm
        assert nhieu_may.chay(['--quet', str(d)]) == 2
    else:
        assert chay('KT01', tmp_path / f'khong co {CCCD}' if sai == 'nguon' else d, tmp_path / 'mat mang' if sai == 'xuat' else chay.chung) == 1
    log = (tmp_path / 'rieng KT01' / 'quet-ngam.log').read_text(encoding='utf-8')
    assert 'ERROR' in log and CCCD not in log
    assert not list(chay.chung.iterdir())


def test_mang_dut_giua_chung_giu_nguyen_ban_cu(chay, tmp_path, monkeypatch):
    d = nguon(tmp_path)
    assert chay('KT01', d) == 0
    p, = chay.chung.iterdir()
    cu = p.read_bytes()

    def dut(*_):
        raise OSError('mất mạng')
    monkeypatch.setattr(nhieu_may.os, 'replace', dut)
    monkeypatch.setattr(nhieu_may.time, 'sleep', lambda s: None)
    assert chay('KT01', d) == 1
    assert [x.name for x in chay.chung.iterdir()] == [p.name] and p.read_bytes() == cu


def test_quet_ngam_chay_duoc_khi_phan_mem_dang_mo(tmp_path):
    """Tiến trình thật, và khóa một-lần-mở của giao diện không chặn lịch quét."""
    app, d = tmp_path / 'app', nguon(tmp_path)
    (tmp_path / 'chung').mkdir()
    shutil.copytree(os.path.dirname(nhieu_may.__file__), app / 'vndataguard', ignore=shutil.ignore_patterns('__pycache__'))
    giao_dien = subprocess.Popen([sys.executable, '-u', '-m', 'vndataguard', '--no-browser'], cwd=app, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8')
    try:
        while '/open?k=' not in (dong := giao_dien.stdout.readline()):
            assert dong
        r = subprocess.run([sys.executable, '-m', 'vndataguard', '--quet', str(d), '--xuat', str(tmp_path / 'chung')], cwd=app, capture_output=True, encoding='utf-8', timeout=60)
    finally:
        giao_dien.kill()
        giao_dien.communicate()
    assert r.returncode == 0 and 'http' not in r.stdout, r.stdout + r.stderr
    assert len(list((tmp_path / 'chung').iterdir())) == 1


@pytest.mark.parametrize('dong', [
    mau(dau={'vdg': 2}), mau(dau={'may': 5}), mau(dau={'luc': 'hôm qua'}), mau(tep={'khoa': 'x'}), mau(tep={'tt': 'sach'}), mau(tep={'ly_do': 'la'}),
    mau(tep={'dem': {'la': 1}, 'ph': []}), mau(tep={'dem': {'cccd': -1}, 'ph': []}), mau(tep={'dem': {'cccd': True}, 'ph': []}), mau(tep={'dem': {}}), mau(tep={'ten': 'a' * 50_000}), mau(cuoi={'het': 2}), mau()[:2], mau()[:1], [[]], [5],
    mau(tep={'ph': [['cccd', CCCD, KHOA, 'Dòng 1', 95, 'x']]}), mau(tep={'ph': [['cccd', '*', KHOA, 'Dòng 1', 101, 'x']]}), mau(tep={'ph': [['cccd', '*']]}),
])
def test_file_ket_qua_sai_bi_tu_choi_ca_file(tmp_path, dong):
    viet(tmp_path / 'xau.vdg', *dong)
    viet(tmp_path / 'tot.vdg', *mau())
    with pytest.raises(LOI_DOC):
        list(doc(tmp_path / 'xau.vdg'))
    st = Store(tmp_path / 'a.db')
    s = st.scan(gop(st, tmp_path).id)
    assert (s['status'], s['total']) == ('done', 1)
    assert [(m['may'], m['files'], bool(m['started'])) for m in st.nguon(s['id'])] == [('xau.vdg', 0, False), ('KT01', 1, True)]


def test_file_hong_cut_hoac_no_khi_giai_nen(tmp_path, monkeypatch):
    viet(tmp_path / 'tot.vdg', *mau())
    du = (tmp_path / 'tot.vdg').read_bytes()
    (tmp_path / 'cut.vdg').write_bytes(du[:-12])
    (tmp_path / 'rac.vdg').write_bytes(b'khong phai gzip')
    (tmp_path / 'rong.vdg').write_bytes(b'')
    monkeypatch.setattr(nhieu_may, 'DONG_DAI', 1000)
    with gzip.open(tmp_path / 'bom.vdg', 'wb') as f:
        f.write(b' ' * 5_000_000)
    st = Store(tmp_path / 'a.db')
    g = gop(st, tmp_path)
    assert [bool(m['started']) for m in st.nguon(g.id)] == [False] * 4 + [True]


def test_huy_giua_chung_bo_may_dang_do(tmp_path):
    viet(tmp_path / 'a.vdg', *mau())
    st = Store(tmp_path / 'a.db')

    goc = st.add_many

    def add(*a):
        goc(*a)
        g.huy.set()
    st.add_many = add
    g = object.__new__(Gop)
    g.huy = threading.Event()
    g.store, g.thu_muc, g.done, g.found, g.current = st, str(tmp_path), 0, 0, ''
    g.id = st.start('x', 'may')
    g._lam()
    assert st.nguon(g.id) == [] and st.overview(g.id)['files'] == 0


def test_xem_tren_web_va_pdf(chay, tmp_path):
    assert chay('KT01', nguon(tmp_path)) == 0
    (chay.chung / 'hong.vdg').write_bytes(b'x')
    st = Store(tmp_path / 'a.db')
    web = TestClient(create_app(st, b'k' * 32, 8765, MA), base_url=GOC, headers={'origin': GOC}, follow_redirects=False)
    web.get(f'/open?k={MA}')
    assert 'Task Scheduler' in web.get('/may').text
    trong = tmp_path / 'trong'
    trong.mkdir()
    r = web.post('/may', data={'path': str(trong), 'csrf': csrf(web)})
    assert r.status_code == 422 and 'không có file kết quả nào' in r.text
    assert web.post('/may', data={'path': str(chay.chung), 'csrf': 'sai'}).status_code == 403
    r = web.post('/may', data={'path': str(chay.chung), 'csrf': csrf(web)})
    assert r.status_code == 303
    noi = r.headers['location']
    while web.get(noi + '/status').json()['running']:
        time.sleep(.05)
    t = web.get(noi).text
    assert 'Các máy đã gộp' in t and 'KT01' in t and 'không đọc được' in t and 'hong.vdg' in t
    f, = st.risky(1)[0]
    ct = web.get(f'{noi}?file={f["id"]}').text
    assert 'Mỗi máy có khóa riêng' in ct and 'Mở thư mục chứa file' not in ct
    assert web.post(f'/file/{f["id"]}/mo', data={'csrf': csrf(web)}).status_code == 404
    chu = ' '.join(p.get_textpage().get_text_range() for p in pdfium.PdfDocument(io.BytesIO(report.build(st, st.scan(1)))))
    assert 'Các máy đã gộp' in chu and 'KT01' in chu and 'Không đọc được' in chu and '{' not in chu
    assert CCCD not in chu + t + ct


def test_ten_file_xuat_khong_de_len_nhau(chay, tmp_path):
    """Hai thư mục khác nhau trên cùng máy cho hai file."""
    assert chay('KT01', nguon(tmp_path, 'x')) == 0 and chay('KT01', nguon(tmp_path, 'X-')) == 0
    assert len(list(chay.chung.iterdir())) == 2


def test_xuat_file_chi_xong_khi_quet_het(tmp_path):
    x = XuatFile(tmp_path / 'a', 'M')
    x.start('D:\\', 'folder')
    x.finish(1, 'interrupted')
    assert not x.xong
