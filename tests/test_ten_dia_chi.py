"""Họ tên và địa chỉ. Mọi tên và địa chỉ đều bịa."""
import os
import unicodedata

import pytest

from vndataguard import masking
from vndataguard.detectors import BY_KIND, CHU, detect
from vndataguard.keys import fingerprint
from vndataguard.readers import Cell, Row
from vndataguard.tables import Text
from vndataguard.text import khong_dau, plain
from vndataguard.worker import find_all

T, D = 'nguyen thi bich hang', '12 le loi phuong 5 ha noi'
CAU = [
    ('Họ tên: Nguyễn Thị Bích Hằng', [('name', T)]), ('họ tên: nguyễn thị bích hằng, sđt 0901234567', [('name', T)]), ('ho ten nguyen thi bich hang sdt 0901234567', [('name', T)]),
    ('Đại diện: Bà NGUYỄN THỊ BÍCH HẰNG - Chức vụ: Giám đốc', [('name', T)]), ('Đã giao cho Nguyễn Thị Bích Hằng hôm qua', [('name', T)]), ('Nguyễn  Thị Bích Hằng', [('name', T)]), ('Hồ sơ Nguyễn Thị Bích Hằng', [('name', T)]),
    ('Người lao động: Vũ Thị Mơ', [('name', 'vu thi mo')]), ('Họ và tên: H\'Hen Niê', [('name', 'h hen nie')]), ('Nhắn Đặng Đức An gửi lại', [('name', 'dang duc an')]), ('Chủ trì: ông Lê Hữu Uyên. Thư ký: bà Phan Hữu Đạt.', [('name', 'le huu uyen'), ('name', 'phan huu dat')]),
    # --- không phải tên người
    ('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', []), ('Công ty TNHH Nguyễn Hoàng, Công ty Cổ phần Trần Anh', []), ('CÔNG TY TNHH THƯƠNG MẠI GIA DŨNG', []), ('Đường Nguyễn Thị Minh Khai ngập nặng', []), ('Trường THPT Lê Quý Đôn', []),
    ('Hồ Sơ Xin Việc', []), ('LÝ LỊCH TRÍCH NGANG', []), ('Lưu Ý Quan Trọng', []), ('Từ Điển Anh Việt', []), ('Vương Quốc Anh, Hàn Quốc, Thái Lan', []), ('Người nhận: Phòng Kế Toán', []), ('Tên sản phẩm: Bánh Hoàng Gia', []), ('Khách hàng: Công ty CP Sữa Việt Nam', []),
    ('Anh Tuấn gọi chị Lan', []), ('Chi nhánh tại TP. Hồ Chí Minh', []), ('Người dùng: admin', []),
    # --- địa chỉ
    ('Địa chỉ: 12 Lê Lợi, phường 5, Hà Nội', [('address', D)]), ('Hàng gửi về 12 Lê Lợi, phường 5, Hà Nội trong tuần này', [('address', D)]), ('địa chỉ: 12 lê lợi, phường 5, hà nội', [('address', D)]),
    ('Thường trú: Tổ 5, Khu 2, P. Hồng Hải, TP. Hạ Long, Quảng Ninh', [('address', 'to 5 khu 2 p hong hai tp ha long quang ninh')]),
    ('Địa chỉ: 245 Điện Biên Phủ, P. Đa Kao, Q.1, TP.HCM, SĐT: 0901234567', [('address', '245 dien bien phu p da kao q 1 tp hcm')]), ('Giao ở 75 đường 30 Tháng 4, Cần Thơ nhé', [('address', '75 duong 30 thang 4 can tho')]),
    ('Chi nhánh đặt tại Hà Nội, Đà Nẵng, Cần Thơ', []), ('Địa chỉ IP: 192.168.1.20', []), ('Địa chỉ website: https://vi-du.example/lien-he', []), ('Địa chỉ: xem phụ lục 1', []), ('Nhân viên phường, xã hỗ trợ', []),
    ('Tổng 12 Kiện, 3 Thùng, Hà Nội', []), ('Vắng mặt: Dương Ngọc Hải, Ngô Anh Đạt', [('name', 'duong ngoc hai'), ('name', 'ngo anh dat')]), ('Phó Giám Đốc Kinh Doanh, Trưởng Phòng Nhân Sự', []), ('Hôm nay, ngày 12 tháng 5 năm 2025, tại Hà Nội', []),
]


def tim(s):
    return [(h.kind, h.value) for h in detect(Text(s), CHU)]


@pytest.mark.parametrize('cau, dung', CAU)
def test_cau(cau, dung):
    assert tim(cau) == dung
    assert tim(unicodedata.normalize('NFD', cau)) == dung


@pytest.mark.parametrize('cau, dung', [c for c in CAU if c[1]])
def test_khong_dau(cau, dung):
    """PDF chỉ còn chữ không dấu, nhiều người cũng gõ không dấu."""
    assert tim(plain(cau).replace('đ', 'd').replace('Đ', 'D')) == dung


def bang(*hang, mode='grid', rong=1):
    rows = [Row(mode, 0, i, [Cell(s, j * rong, (j + 1) * rong) for j, s in enumerate(h) if s], lambda k, i=i: i) for i, h in enumerate(hang, 1)]
    return [(h.value, noi) for h, noi in find_all(rows) if h.kind in ('name', 'address')]


def test_bang():
    assert bang(['STT', 'Họ tên', 'Nơi ở', 'SĐT'], ['1', 'Nguyễn Thị Bích Hằng', '12 Lê Lợi, phường 5, Hà Nội', '0901234567']) == [(T, 2), (D, 2)]
    assert bang(['Họ tên', 'Địa chỉ', 'Ca'], ['Y Moan Êban', '', 'Sáng'], ['phòng kho', '', 'Chiều']) == [('y moan eban', 2)]   # tên dân tộc thiểu số, bảng không có số nào
    assert bang(['Mã', 'Tên sản phẩm', 'Hãng'], ['SP1', 'Hoàng Gia', 'Lê Vy']) == []
    assert bang(['Khách hàng', 'Tỉnh'], ['Đại lý Phan Anh', 'Hà Nội'], ['Trần Văn Bình', 'Hà Nội']) == [('tran van binh', 3)]
    assert bang(['Họ tên', 'Nguyễn Thị Bích Hằng'], ['Địa chỉ', '12 Lê Lợi, phường 5, Hà Nội'], ['Chức vụ', 'Kế toán']) == [(T, 1), (D, 2)]


def test_ho_va_ten_o_hai_cot():
    assert bang(['Họ đệm', 'Tên', 'Lớp'], ['Nguyễn Thị Bích', 'Hằng', 'A1']) == [(T, 2)]


def dong(*chu):
    rows = [Row('text', 0, i, [Cell(s, 0, len(s) * 5, [(k * 5, k * 5 + 5) for k in range(len(s))])], lambda k, i=i: i) for i, s in enumerate(map(plain, chu), 1)]
    return [(h.value, noi) for h, noi in find_all(rows)]


def test_ngat_dong():
    dai = 'Biên bản này được lập tại trụ sở công ty và gửi cho các bên có liên quan biết'
    assert dong(dai, dai[:-22] + ' giao Nguyễn Thị Bích', 'Hằng giữ một bản') == [(T, 2)]
    assert dong(dai, dai[:-26] + ' tại 12 Lê Lợi, phường 5,', 'Hà Nội giữ một bản') == [(D, 2)]
    assert dong(dai, dai[:-26] + ' Nguyễn Thị Bích Hằng', 'Trần Văn Bình') == [(T, 2), ('tran van binh', 3)]


def test_che():
    assert BY_KIND['name'].mask(T) == 'N***** T** B*** H***'
    assert BY_KIND['address'].mask(D) == '***, Hà Nội' and BY_KIND['address'].mask('phuong 2 quan phu nhuan') == '***'


def test_tim_lai_file_co_ten_da_che(tmp_path):
    """Database chỉ có tên đã che; nút "Mở thư mục" vẫn phải tìm ra đúng file."""
    goc, key = os.path.realpath(tmp_path), b'k' * 32
    for ten in ('CV Nguyễn Văn An.txt', 'CV Nguyễn Văn Ân.txt', 'thường.txt'):
        (tmp_path / 'Hồ sơ Lê Thị Hoa').mkdir(exist_ok=True)
        (tmp_path / 'Hồ sơ Lê Thị Hoa' / ten).write_text('')
        rel = f'Hồ sơ Lê Thị Hoa\\{ten}'
        that, che = os.path.join(goc, rel), masking.mask_path(rel)
        assert 'Hoa' not in che and khong_dau('Văn An') not in khong_dau(che)
        assert masking.tim_lai(goc, che, fingerprint(key, os.path.normcase(that)), key) == that
    assert masking.tim_lai(goc, che, 'khác', key) is None
