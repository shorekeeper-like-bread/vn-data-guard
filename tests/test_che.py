"""Che chữ trước khi hỏi AI: trả lại đúng từng ký tự, không để giá trị gốc rơi xuống đĩa."""
import html
import random
import re
import time
import unicodedata

import pytest

from test_web import app, csrf, web  # noqa: F401
from vndataguard.che import GIOI_HAN, PhienChe

THU = '''Kính gửi: Bà Nguyễn Thị Bích Hằng
CCCD: 079 090 123 456, sđt 0901.234.567 hoặc +84 901 234 567, email Hang.NT@congty.vn
Địa chỉ: 12 Lê Lợi, phường 5, Hà Nội. MST 0100109106. STK: 0071000123456 Vietcombank

Hôm qua NGUYỄN THỊ BÍCH HẰNG có gọi, hẹn gặp ở dự án Sao Mai.
Họ tên\tSĐT\tĐịa chỉ
Trần Văn Bình\t901234567\t5 Hai Bà Trưng, Hà Nội
'''
GOC_NHAY_CAM = ['Bích Hằng', 'BÍCH HẰNG', '079 090', '0901.234', '901 234', 'Hang.NT', 'Lê Lợi', '0100109106', '0071000123456', 'Văn Bình', '901234567', 'Bà Trưng']


def phien(chu):
    p = PhienChe()
    p.dat(chu)
    return p


@pytest.mark.parametrize('dang', ['NFC', 'NFD'])
def test_che_het_va_tra_lai_dung_tung_ky_tu(dang):
    chu = unicodedata.normalize(dang, THU)
    p = phien(chu)
    da_che = p.da_che()
    assert not [x for x in GOC_NHAY_CAM if x in unicodedata.normalize('NFC', da_che)]
    assert 'Bà [TEN_1]\n' in unicodedata.normalize('NFC', da_che) and 'Hôm qua [TEN_1_2] có gọi' in unicodedata.normalize('NFC', da_che)
    assert p.khoi_phuc(da_che) == (chu, [])


def test_gia_tri_noi_qua_hai_dong():
    chu = 'Liên hệ số điện thoại 0901 234\n567 để biết thêm'
    p = phien(chu)
    assert p.da_che() == 'Liên hệ số điện thoại [SDT_1] để biết thêm' and p.khoi_phuc(p.da_che())[0] == chu


def test_cho_lap_lai_khong_co_nhan_cung_duoc_che():
    p = phien('Họ tên: Lê Thị Hoa. CCCD: 079090123456\nMã hồ sơ 079090123456, lê thị hoa đã ký. Mã 1079090123456. Hoa rất đẹp.')
    assert p.da_che() == 'Họ tên: [TEN_1]. CCCD: [CCCD_1]\nMã hồ sơ [CCCD_1], [TEN_1_2] đã ký. Mã 1079090123456. Hoa rất đẹp.'


def test_ai_sua_nhe_ma_van_tra_lai_duoc():
    p = phien('Họ tên: Lê Thị Hoa\nHọ tên: Trần Văn Bình')
    assert p.khoi_phuc(r'**[TEN\_1]**, [ten_2], [TEN 1], \[TEN_2\], TEN_1') == ('**Lê Thị Hoa**, Trần Văn Bình, Lê Thị Hoa, Trần Văn Bình, Lê Thị Hoa', [])
    assert p.khoi_phuc('[TEN_12] và TEN 1, OTEN_1, sdt 1') == ('[TEN_12] và TEN 1, OTEN_1, sdt 1', ['[TEN_12]'])


def test_chu_goc_co_san_ma():
    chu = 'Mẫu ghi [TEN_1] và TEN_2.\nHọ tên: Lê Thị Hoa'
    p = phien(chu)
    assert '[TEN_3]' in p.da_che()
    assert p.khoi_phuc(p.da_che())[0] == chu


def test_ma_giu_nguyen_giua_cac_doan():
    p = phien('Họ tên: Lê Thị Hoa')
    p.dat('Họ tên: Trần Văn Bình\nHọ tên: Lê Thị Hoa')
    assert p.da_che() == 'Họ tên: [TEN_2]\nHọ tên: [TEN_1]'


def test_che_them_va_dung_che():
    p = phien(THU)
    assert not p.them_chu('Sao Hôm') and not p.them_chu(' .,') and p.them_chu('DỰ ÁN sao mai')
    assert 'ở [KHAC_1].' in p.da_che()
    p.bo_che('KHAC_1')
    p.bo_che('TEN_1')
    p.bo_che('TEN_99')
    assert 'dự án Sao Mai' in p.da_che() and 'Bà Nguyễn Thị Bích Hằng' in p.da_che() and '[TEN_1' not in p.da_che()
    p.che_lai('TEN_1')
    assert 'Bà [TEN_1]\n' in p.da_che() and p.khoi_phuc(p.da_che())[0] == THU


def test_ngau_nhien_luon_tra_lai_dung():
    r = random.Random(7)
    manh = [*THU.replace('\n', ' \n ').split(' '), '\t', '|', '  ', '[TEN_1]', 'TEN_2', '́', '²', 'ﬁ', '😀', '\xa0', '\u200b', '\x0b', '\x85', '\u2028', '0', '0901234567', 'Họ tên:', 'Đ']
    for _ in range(400):
        chu = ''.join(r.choice(manh) + r.choice(['', ' ', ' ', ' ', '\n']) for _ in range(r.randrange(60)))
        p = phien(chu)
        if r.random() < 0.3:
            p.them_chu(r.choice(manh))
        assert p.khoi_phuc(p.da_che())[0] == chu, repr(chu)


def test_bang_lon_khong_treo():
    s = 'Họ tên\tSĐT\tCCCD\tĐịa chỉ\n'
    i = 0
    while len(s) < GIOI_HAN - 200:
        i += 1
        s += f'Nguyễn Văn {"ABCDEGH"[i % 7]}{"aio"[i % 3]}n\t09{i:08d}\t0790900{i:05d}\t{i} Lê Lợi, Phường {i % 30 + 1}, Hà Nội\n'
    t = time.monotonic()
    p = phien(s)
    assert p.khoi_phuc(p.da_che())[0] == s and time.monotonic() - t < 20


# Trang web

def gui(web, viec, chu=''):  # noqa: F811
    return web.post(f'/che/{viec}', data={'csrf': csrf(web), 'chu': chu})


def chu_trong(trang, id):
    return html.unescape(re.sub(r'<[^>]+>', '', re.search(rf'<pre [^>]*id="{id}"[^>]*>\n(.*?)</pre>', trang, re.S)[1]))


def test_di_het_luong_va_khong_ghi_gi_xuong_dia(web, app, tmp_path, caplog, capfd):  # noqa: F811
    caplog.set_level(0)
    assert 'Đoạn đã che' not in web.get('/che').text
    r = gui(web, 'doan', THU.replace('\n', '\r\n'))
    assert r.status_code == 303 and r.headers['location'] == '/che#da-che'
    da_che = chu_trong(web.get('/che').text, 'chu-da-che')
    assert not [x for x in GOC_NHAY_CAM if x in da_che]
    assert gui(web, 'them', 'Sao Mai').status_code == 303
    r = gui(web, 'them', 'không có đâu')
    assert r.status_code == 422 and 'Không thấy chữ này' in r.text
    gui(web, 'bo', 'STK_1')
    trang = web.get('/che').text
    assert 'STK: 0071000123456' in chu_trong(trang, 'chu-da-che') and 'Che lại' in trang
    gui(web, 'lai', 'STK_1')
    gui(web, 'tra-loi', '<b>Chào [TEN_1]</b>, số [SDT_1] ở [KHAC_1]. [TEN_77]')
    trang = web.get('/che').text
    assert chu_trong(trang, 'chu-tra') == '<b>Chào Nguyễn Thị Bích Hằng</b>, số 0901.234.567 ở Sao Mai. [TEN_77]' and '<b>Chào' not in trang
    assert 'giữ nguyên: [TEN_77]' in trang
    ghi = caplog.text + ''.join(capfd.readouterr())
    tren_dia = b''.join(f.read_bytes() for f in tmp_path.rglob('*') if f.is_file())
    assert tren_dia and not [x for x in GOC_NHAY_CAM if x in ghi or x.encode() in tren_dia]
    gui(web, 'xoa')
    assert 'Đoạn đã che' not in web.get('/che').text and not app.app.state.che.chu
    assert gui(web, 'la').status_code == 404


def test_doan_qua_dai(web):  # noqa: F811
    r = gui(web, 'doan', 'a' * (GIOI_HAN + 1))
    assert r.status_code == 422 and '200.001 ký tự' in r.text and 'a' * 1000 in r.text
