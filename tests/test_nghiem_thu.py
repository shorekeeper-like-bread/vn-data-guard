"""Nghiệm thu: chạy công cụ thật trên bộ dữ liệu giả như người dùng, rồi soi mọi thứ nó đọc, ghi, hiển thị và gửi đi."""
import ast
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import evaluate
import generate
import httpx
import pypdfium2 as pdfium
import pytest

from vndataguard import keys
from vndataguard.readers import xlsx
from vndataguard.text import khong_dau

# Nạp vào công cụ và các tiến trình con của nó, ghi lại mọi lần mở file, nối mạng, xóa hay đổi tên.
THEO_DOI = '''
import os, sys
_f = open(os.environ["THEO_DOI"] + str(os.getpid()), "w", encoding="utf-8", buffering=1)
def _ghi(ten, ts):
    if ten in ("open", "sqlite3.connect") or ten.startswith(("socket.", "os.", "shutil.", "subprocess.", "_winapi.Create", "winreg.Set", "winreg.Create", "urllib.", "http.")):
        try:
            _f.write(repr((ten, [a if isinstance(a, (str, int, tuple, type(None))) else str(a) for a in ts])) + "\\n")
        except Exception:
            pass
sys.addaudithook(_ghi)
'''
GHI = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


@pytest.fixture(scope='module')
def bo(tmp_path_factory):
    d = tmp_path_factory.mktemp('bo')
    generate.main(2026, d)
    return d


def test_precision_va_recall_tu_95(bo):
    diem, loi, trang_thai = evaluate.evaluate(bo)
    assert not trang_thai
    assert all(min(evaluate.ty_le(c)) >= 0.95 for k, c in diem.items() if '~' not in k), (evaluate.bang(diem), loi)
    assert all(min(evaluate.ty_le(c)) >= 0.9 for c in diem.values()), evaluate.bang(diem)  # tên và địa chỉ giữa câu: không hứa 95%, nhưng không được tụt


def anh_chup(goc):
    """Tên, kích thước, giờ sửa và SHA-256 của mọi thứ trong thư mục."""
    return {str(p.relative_to(goc)): p.is_dir() or (p.stat().st_size, p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(goc.rglob('*'))}


def lo_gia_tri(du_lieu, gia_tri):
    """Các giá trị gốc có trong dữ liệu, kể cả khi viết tách nhóm, mất số 0 đầu hoặc lưu UTF-16."""
    ra = set()
    for bang_ma in ('utf-8', 'utf-16-le'):
        chu = du_lieu.decode(bang_ma, 'replace').lower()
        lien = re.sub(r'(?<=\d)[ .\-\xa0]+(?=\d)', '', chu)
        tron = f" {re.sub(r'[^a-z0-9]+', ' ', khong_dau(chu))} "  # tên và địa chỉ so ở dạng không dấu
        ra |= {v for v in gia_tri if (f' {v} ' in tron if ' ' in v else v.lower() in chu if '@' in v else v.lstrip('0') in lien)}
    return ra


def lam_file_gay_loi(mau, moi, so):
    """Excel có ô hỏng khiến thư viện đọc ném lỗi mang theo giá trị gốc, để thử log có chép lại không."""
    with zipfile.ZipFile(mau) as vao, zipfile.ZipFile(moi, 'w') as ra:
        for ten in vao.namelist():
            data = vao.read(ten)
            ra.writestr(ten, re.sub(rb'<v>\d+</v>', f'<v>{so} x</v>'.encode(), data) if ten.startswith('xl/worksheets/sheet') else data)
    with pytest.raises(ValueError, match=so):
        list(xlsx.rows(moi.read_bytes(), {}))


def dung_app(tmp_path):
    """Bản chép của công cụ có gắn bộ theo dõi: (thư mục, biến môi trường)."""
    app = tmp_path / 'app'
    shutil.copytree(Path(keys.__file__).parent, app / 'vndataguard', ignore=shutil.ignore_patterns('__pycache__'))
    for d in ('data', 'theo doi', 'tam'):
        (app / d).mkdir()
    (app / 'theo doi' / 'sitecustomize.py').write_text(THEO_DOI, encoding='utf-8')
    (app / 'data' / 'hmac.key').write_bytes(keys.protect(b'khoa co dinh de ket qua lap lai.'))
    return app, {**os.environ, 'PYTHONPATH': str(app / 'theo doi'), 'PYTHONDONTWRITEBYTECODE': '1', 'THEO_DOI': str(app / 'theo doi' / 'nhat ky '), 'TEMP': str(app / 'tam'), 'TMP': str(app / 'tam')}


def su_kien_cua(app):
    return [ast.literal_eval(d) for f in (app / 'theo doi').glob('nhat ky *') for d in f.read_text(encoding='utf-8').splitlines()]


def trong(x, goc):
    return os.path.normcase(str(x)).removeprefix('\\\\?\\').startswith(os.path.normcase(str(goc)) + '\\')


def test_khong_ro_ri_khong_sua_file_nguon_khong_ra_mang(bo, tmp_path):
    nguon, (app, moi_truong) = bo / 'files', dung_app(tmp_path)
    lam_file_gay_loi(nguon / 'Kinh doanh' / 'Khach hang 3.xlsx', nguon / 'loi.xlsx', '079201012345')
    gia_tri = {'079201012345'} | {x['value'] for f in json.loads((bo / 'answers.json').read_text(encoding='utf-8'))['files'].values() for x in f['findings']
                                  if x['kind'] != 'name' or x['value'].count(' ') > 1}  # tên hai chữ như "le an" có thể trùng chữ thường trên giao diện
    assert len(gia_tri) > 1000 and {'@' in v or ' ' in v for v in lo_gia_tri((nguon / 'Ghi chu' / 'viec tuan.txt').read_bytes(), gia_tri)} == {True, False}  # phép soi này thật sự tìm được giá trị gốc
    truoc = anh_chup(nguon)

    p = subprocess.Popen([sys.executable, '-u', '-m', 'vndataguard', '--no-browser'], cwd=app, env=moi_truong, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8')
    ra = {}
    try:
        man_hinh = ''
        while '/open?k=' not in man_hinh:
            dong = p.stdout.readline()
            assert dong, man_hinh
            man_hinh += dong
        link = re.search(r'http://127\.0\.0\.1:\d+/open\?k=\S+', man_hinh)[0]
        with httpx.Client(base_url=link.split('/open')[0], headers={'origin': link.split('/open')[0]}, follow_redirects=True, timeout=60, trust_env=False) as web:
            def xem(d):
                r = web.get(d)
                assert r.status_code == 200, d
                ra[d] = r.content
                return r.text
            csrf = re.search(r'name="csrf" value="([^"]+)"', web.get(link).text)[1]
            assert web.post('/scan', data={'path': str(nguon), 'csrf': csrf}).status_code == 200
            for i in range(600):
                if not json.loads(xem('/scan/1/status'))['running']:
                    break
                ra[f'trang thai {i}'] = ra['/scan/1/status']
                time.sleep(0.05)
            trang = xem('/scan/1') + xem('/scan/1?page=2') + xem('/scan/1?level=chua-doc') + xem('/')
            files = sorted(set(re.findall(r'\bfile=\d+', trang)))
            assert len(files) > 50
            so = [int(x) for f in files for x in re.findall(r'name="file" value="(\d+)"', xem(f'/scan/1?{f}'))]
            for nut, x in (('file', so[0]), ('all', so[-1]), ('undo', so[0])):
                r = web.post('/mark', data={nut: x, 'csrf': csrf})
                assert r.status_code == 200
                ra[f'nhan nham {nut}'] = r.content
            ra['pdf'] = b' '.join(t.get_textpage().get_text_range().encode() for t in pdfium.PdfDocument(web.get('/scan/1/report.pdf').content))
            assert 'File cần xử lý trước'.encode() in ra['pdf']
            for f in (app / 'data').iterdir():
                if f.name != 'lock':
                    ra[f'data/{f.name}'] = f.read_bytes()
    finally:
        p.kill()
    ra['man hinh'] = (man_hinh + p.communicate()[0]).encode()

    assert {'data/vndataguard.db', 'data/vndataguard.log'} <= set(ra) and b'corrupt (ValueError)' in ra['data/vndataguard.log']
    assert {k: lo for k, v in ra.items() if (lo := lo_gia_tri(v, gia_tri))} == {}
    assert anh_chup(nguon) == truoc
    assert not list((app / 'tam').iterdir())

    su_kien = su_kien_cua(app)
    mo_nguon = [ts for ten, ts in su_kien if ten == '_winapi.CreateFile' and trong(ts[0], nguon)]
    assert len(mo_nguon) > 60 and all(ts[1] == 0x80000000 and ts[3] == 3 for ts in mo_nguon)  # chỉ quyền đọc, chỉ mở file có sẵn
    for ten, ts in su_kien:
        if ten in ('subprocess.Popen', '_winapi.CreateProcess') and str(ts[1]).lower().endswith('\\system32\\cmd.exe /c "ver"'):
            continue  # platform.uname() của Python hỏi phiên bản Windows bằng lệnh này khi WMI không kịp trả lời vì máy quá bận
        if ten == 'open':
            mo_lai = isinstance(ts[0], int)  # handle hoặc pipe đã được ghi nhận lúc tạo
            assert mo_lai or not trong(ts[0], nguon) and (not ts[2] & GHI or trong(ts[0], app / 'data') or ts[0] == 'nul'), (ten, ts)
        elif ten == 'sqlite3.connect':
            assert trong(ts[0], app / 'data')
        elif ten in ('socket.connect', 'socket.bind', 'socket.sendto'):
            assert ts[1][0] == '127.0.0.1', (ten, ts)
        elif ten in ('os.mkdir', 'os.remove'):
            assert trong(ts[0], app / 'data') or ts[0] == str(app / 'data'), (ten, ts)
        elif ten == '_winapi.CreateFile':
            assert trong(ts[0], nguon) or ts[0].startswith('\\\\.\\pipe\\'), (ten, ts)  # pipe nối với tiến trình con
        elif ten == 'os.add_dll_directory':
            assert Path(ts[0]).name == 'tesserocr.libs', (ten, ts)
        elif ten == '_winapi.CreateProcess':
            assert Path(ts[0]).name == 'python.exe', (ten, ts)
        else:
            assert ten in ('os.listdir', 'os.scandir', 'os.chdir', 'os.putenv', 'socket.__new__', 'socket.gethostname', '_winapi.CreateNamedPipe', '_winapi.CreatePipe'), (ten, ts)


def test_quet_ngam_khong_ro_ri_va_khong_dung_mang(bo, tmp_path):
    """Chế độ --quet --xuat: file kết quả chỉ có giá trị đã che, không mở kết nối mạng nào, chỉ ghi vào data và thư mục chung."""
    nguon, (app, moi_truong), chung = bo / 'files', dung_app(tmp_path), tmp_path / 'chung'
    chung.mkdir()
    gia_tri = {x['value'] for f in json.loads((bo / 'answers.json').read_text(encoding='utf-8'))['files'].values() for x in f['findings'] if x['kind'] != 'name' or x['value'].count(' ') > 1}
    truoc = anh_chup(nguon)
    r = subprocess.run([sys.executable, '-m', 'vndataguard', '--quet', str(nguon), '--xuat', str(chung)], cwd=app, env=moi_truong, capture_output=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    p, = chung.iterdir()
    chu = gzip.decompress(p.read_bytes())
    assert chu.count(b'\n') > 60 and sum(len(json.loads(d).get('ph', ())) for d in chu.splitlines()) > 1000
    ra = {'ket qua': json.dumps([json.loads(d) for d in chu.splitlines()], ensure_ascii=False).encode(), 'ten': p.name.encode(), 'man hinh': r.stdout + r.stderr,
          **{f.name: f.read_bytes() for f in (app / 'data').iterdir()}}
    assert {k: lo for k, v in ra.items() if (lo := lo_gia_tri(v, gia_tri))} == {}
    assert anh_chup(nguon) == truoc
    su_kien = su_kien_cua(app)
    assert not [x for x in su_kien if x[0].startswith('socket.') and x[0] not in ('socket.__new__', 'socket.gethostname')]
    ghi = [ts[0] for ten, ts in su_kien if ten == 'open' and isinstance(ts[0], str) and ts[2] & GHI and ts[0] != 'nul']
    assert ghi and all(trong(x, app / 'data') or trong(x, chung) for x in ghi), ghi
    assert all(trong(x, app / 'data') or trong(x, chung) for ten, ts in su_kien if ten in ('os.remove', 'os.rename') for x in ts[:2] if isinstance(x, str))
