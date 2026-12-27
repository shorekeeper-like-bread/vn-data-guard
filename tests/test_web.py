"""Giao diện và các lớp chống trang web khác điều khiển công cụ."""
import re
import time
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import vndataguard
from vndataguard.store import Store
from vndataguard.web import create_app

GOC, MA = 'http://127.0.0.1:8765', 'ma-bi-mat'


@pytest.fixture
def app(tmp_path):
    return create_app(Store(tmp_path / 'a.db'), b'k' * 32, 8765, MA)


@pytest.fixture
def web(app):
    c = TestClient(app, base_url=GOC, headers={'origin': GOC}, follow_redirects=False)
    assert c.get(f'/open?k={MA}').status_code == 303
    return c


def csrf(web):
    return re.search(r'name="csrf" value="([^"]+)"', web.get('/').text)[1]


def quet(web, path):
    r = web.post('/scan', data={'path': str(path), 'csrf': csrf(web)})
    assert r.status_code == 303, r.text
    for _ in range(300):
        if not web.get(r.headers['location'] + '/status').json()['running']:
            return r.headers['location']
        time.sleep(0.1)
    raise AssertionError('quét quá lâu')


def ten_file(trang):
    """Tên các file trong danh sách."""
    return re.findall(r'<span class="ten-file">([^<]+)', trang)


@pytest.mark.parametrize('sua', [
    {'host': 'ke-xau.example:8765'}, {'host': 'localhost:8765'}, {'host': '127.0.0.1:9999'}, {'host': '127.0.0.1'},
    {'sec-fetch-site': 'cross-site'}, {'sec-fetch-site': 'same-site'}, {'cookie': 'vdg8765=sai'}, {'cookie': b'vdg8765=\xe9'}])
def test_chan_yeu_cau_la(web, sua):
    assert web.get('/', headers=sua).status_code == 403


def test_chua_co_cookie_thi_khong_xem_duoc_gi(app):
    c = TestClient(app, base_url=GOC, follow_redirects=False)
    for d in ('/', '/scan/1', '/scan/1/status', '/scan/1/report.pdf', '/static/app.css', '/open', '/open?k=sai'):
        assert c.get(d).status_code == 403, d


def test_post_phai_dung_origin_va_csrf(web, tmp_path):
    ma = csrf(web)
    for d in ('/scan', '/scan/1/cancel', '/scan/1/luu', '/bao-cao/mo', '/file/1/mo', '/mark', '/che/doan', '/che/xoa'):
        assert web.post(d, data={'path': str(tmp_path)}).status_code == 403
        assert web.post(d, data={'path': str(tmp_path), 'csrf': 'sai'}).status_code == 403
        for origin in ('http://ke-xau.example', 'null', 'http://127.0.0.1:9999'):
            assert web.post(d, data={'path': str(tmp_path), 'csrf': ma}, headers={'origin': origin}).status_code == 403
        assert web.get(d).status_code in (404, 405)
    assert 'Các lần quét gần đây' not in web.get('/').text


def test_header_bao_ve_va_khong_tai_gi_tu_ngoai(web):
    h = web.get('/').headers
    assert "default-src 'none'" in h['content-security-policy'] and h['cache-control'] == 'no-store'
    assert web.get(f'/open?k={MA}').headers['set-cookie'].lower().count('httponly; path=/; samesite=strict') == 1
    for p in Path(vndataguard.__file__).parent.rglob('*'):
        if p.suffix in ('.html', '.css', '.js', '.svg'):
            chu = p.read_text(encoding='utf-8').replace('xmlns="http://www.w3.org/2000/svg"', '')
            assert not re.search(r'https?:|//\w|style=|<script>|\son\w+=', chu), p.name


@pytest.mark.parametrize('path, loi', [('', 'Hãy nhập'), ('Tai lieu', 'đường dẫn đầy đủ'), (r'C:\khong\co that', 'Không tìm thấy'), (__file__, 'Đây là một file')])
def test_duong_dan_sai(web, path, loi):
    r = web.post('/scan', data={'path': path, 'csrf': csrf(web)})
    assert r.status_code == 422 and loi in r.text and 'aria-invalid' in r.text


def test_di_het_luong(web, tmp_path):
    goc = tmp_path / 'tai lieu'
    goc.mkdir()
    (goc / 'KH <b>.txt'.replace('<', '(').replace('>', ')')).write_text('SĐT 0901234567\nHotline 0901234567\nSố CCCD: 079090123456', encoding='utf-8')
    (goc / 'lien he.txt').write_text('SĐT 0901234567', encoding='utf-8')
    (goc / 'anh.bmp').write_bytes(b'x')
    s = quet(web, f'"{goc}"')
    trang = web.get(s).text
    assert '<b>4 phát hiện</b> trong 2 file. Đã đọc trọn vẹn 2 trên 3 file.' in trang and '079090123456' not in trang and '0901234567' not in trang
    chua_doc = web.get(s + '?level=chua-doc').text
    assert ten_file(chua_doc) == ['anh.bmp'] and 'Định dạng chưa hỗ trợ' in chua_doc
    assert ten_file(web.get(s + '?kind=cccd').text) == ['KH (b).txt']
    assert 'Không có file nào khớp bộ lọc' in web.get(s + '?level=cao').text
    assert web.get(s + '?kind=la&level=la&page=abc&p=-1&dong=x').status_code == 200

    f = re.search(r'\?file=(\d+)#chi-tiet', trang)[1]
    chi_tiet = web.get(f'{s}?file={f}').text
    assert '079*******56' in chi_tiet and 'Dòng 3' in chi_tiet and '(10' not in chi_tiet and 'Rủi ro trung bình, 18/100 điểm' in chi_tiet
    so = re.search(r'name="all" value="(\d+)" aria-label="Ở mọi file 090\*', chi_tiet)[1]
    r = web.post('/mark', data={'all': so, 'csrf': csrf(web)}, headers={'referer': f'{GOC}{s}?kind=phone&file={f}'})
    assert r.headers['location'] == f'{s}?kind=phone&file={f}&dong={so}'  # giữ bộ lọc đang chọn
    trang = web.get(r.headers['location']).text
    assert '<b>1 phát hiện</b>' in trang and 'Đã loại ở mọi file' in trang and ten_file(web.get(s + '?level=bo').text) == ['lien he.txt']
    web.post('/mark', data={'undo': so, 'csrf': csrf(web)})
    assert '<b>4 phát hiện</b>' in web.get(s).text and 'level=bo' not in web.get(s).text
    r = web.get(s + '/report.pdf')
    assert r.headers['content-type'] == 'application/pdf' and r.content.startswith(b'%PDF') and 'attachment' in r.headers['content-disposition']
    for d in ('/scan/999', s + '?file=999', s + '?file=x'):
        assert web.get(d).status_code == 404, d
    assert web.post('/mark', data={'file': '999', 'csrf': csrf(web)}).status_code == 404
    s2 = quet(web, goc)
    assert web.get(f'{s2}?file={f}').status_code == 404  # file của lần quét khác


class CuaSoGia:
    """Thay cho cửa sổ thật: trả sẵn thứ người dùng chọn trong hộp thoại của Windows, rỗng là bấm Hủy."""
    chon = luu = mo_tai = ''

    def chon_thu_muc(self, mo_tai):
        self.mo_tai = mo_tai
        return self.chon

    def noi_luu(self, ten):
        return self.luu


def test_ban_co_cua_so_rieng(web, app, tmp_path, monkeypatch):
    app.app.state.cua_so = cs = CuaSoGia()
    da_goi = []
    monkeypatch.setattr('os.startfile', da_goi.append)
    monkeypatch.setattr('subprocess.Popen', da_goi.append)
    ma = {'csrf': csrf(web)}
    goc = tmp_path / 'tai lieu'
    goc.mkdir()
    (goc / 'a b.txt').write_text('SĐT 0901234567', encoding='utf-8')

    assert 'name="path"' not in web.get('/').text and web.post('/scan', data=ma).status_code == 204
    cs.chon = str(goc)
    s = quet(web, 'bỏ qua đường dẫn gửi từ trang web')
    assert ten_file(web.get(s).text) == ['a b.txt']
    cs.chon = ''
    assert web.post('/scan', data=ma).status_code == 204 and cs.mo_tai == str(goc)  # lần sau mở sẵn ở thư mục vừa quét

    assert web.post(s + '/luu', data=ma).status_code == 204 and 'Đã lưu báo cáo' not in web.get(s).text
    assert web.post('/bao-cao/mo', data=ma).status_code == 404  # chưa lưu thì không có gì để mở
    cs.luu = str(tmp_path / 'bao cao.pdf')
    r = web.post(s + '/luu', data=ma, headers={'referer': f'{GOC}{s}?kind=phone'})
    assert r.headers['location'] == f'{s}?kind=phone' and Path(cs.luu).read_bytes().startswith(b'%PDF') and 'Đã lưu báo cáo' in web.get(s).text
    assert web.post('/bao-cao/mo', data=ma).status_code == 204 and da_goi == [cs.luu]
    cs.luu = str(tmp_path / 'khong co' / 'x.pdf')
    assert 'Không lưu được báo cáo' in web.post(s + '/luu', data=ma).text

    assert web.post('/file/1/mo', data=ma).status_code == 204 and da_goi[1].endswith(f'\\explorer.exe" /select,"{goc}\\a b.txt"')
    (goc / 'a b.txt').unlink()
    assert 'Không tìm thấy file ở chỗ cũ' in web.post('/file/1/mo', data=ma).text and len(da_goi) == 2
