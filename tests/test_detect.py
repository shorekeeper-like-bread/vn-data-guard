"""Luật nhận diện. Mọi số đều bịa, trừ MST công khai của doanh nghiệp lớn dùng để thử chữ số kiểm tra."""
import unicodedata

import pytest

from vndataguard.detectors import ALL, CHU, detect
from vndataguard.readers import Cell, Row
from vndataguard.tables import Text
from vndataguard.text import plain
from vndataguard.worker import find_all


CO_SO = [d for d in ALL if d not in CHU]  # file này thử các loại có chữ số; tên và địa chỉ ở test_ten_dia_chi.py


def tim(s):
    return [(h.kind, h.value) for h in detect(Text(s), CO_SO)]


C, C2, P, P2, M = '079090123456', '001302004567', '0901234567', '0912345678', '0100109106'

CAU = [
    # --- CCCD
    (f'CCCD: {C}', [('cccd', C)]),
    ('Số CCCD/CMND: 079 090 123 456', [('cccd', C)]),
    ('CCCD số 079.090.123.456 do Cục Cảnh sát cấp', [('cccd', C)]),
    (f'căn cước công dân số: {C2}, cấp ngày 10/05/2021 tại Cục CS', [('cccd', C2)]),
    (f'cccd{C}', [('cccd', C)]),
    (f'CCCD-{C}', [('cccd', C)]),
    (f'Khách để lại {C} hôm qua', [('cccd', C)]),
    (f'Hộ chiếu/CCCD: {C}', [('cccd', C)]),
    (f'CCCD: {C}, {C2}', [('cccd', C), ('cccd', C2)]),
    ('CCCD: 79090123456', [('cccd', C)]),                       # trộn thư từ Excel sang Word làm mất số 0
    ('CCCD: 201090123456', [('cccd', '201090123456')]),        # khai sinh ở nước ngoài
    ('Mã 201090123456 đã nhập kho', []),
    (f'Số hộ chiếu: {C}', []),
    (f'Mã đơn hàng: {C}', []),
    (f'Đơn hàng số {C}, {C2}', []),
    (f'Kiện HS-{C}', []),
    ('CCCD: 099090123456', []),                                 # không có mã 099
    ('CCCD: 079290123456', []),                                 # sinh năm 2090
    ('CCCD: 079490123456', []),                                 # số thứ tư không hợp lệ
    ('CMND: 024567890', []),
    ('0790901234567', []),
    # --- số thuế
    (f'MST: {M}', [('tax', M)]),
    (f'Mã số thuế: {M}-001', [('tax', M + '001')]),
    (f'MSDN {M} do Sở KHĐT cấp', [('tax', M)]),
    ('Mã số thuế (Tax code): 0 1 0 0 1 0 9 1 0 6', [('tax', M)]),
    (f'Chi nhánh {M}-001', [('tax', M + '001')]),
    (f'MST cá nhân: {C}', [('cccd', C)]),                       # không đếm hai lần
    (f'MST/CCCD người mua: {C}', [('cccd', C)]),
    ('MST: 0100109107', []),                                    # sai chữ số kiểm tra
    (f'Số {M}', []),
    ('MST: 0901234567', []),
    # --- điện thoại
    (f'SĐT {P}', [('phone', P)]),
    ('+84901234567', [('phone', P)]),
    ('84 901 234 567', [('phone', P)]),
    ('(+84) 901-234-567', [('phone', P)]),
    ('0084901234567', [('phone', P)]),
    ('+84 (0) 901 234 567', [('phone', P)]),
    ('090.123.4567', [('phone', P)]),
    ('0901 23 45 67', [('phone', P)]),
    ('0901–234–567', [('phone', P)]),
    ('0901 234 567 - 0912 345 678', [('phone', P), ('phone', P2)]),
    (f'SĐT: {P}/{P2}', [('phone', P), ('phone', P2)]),
    ('Tel: 028.3825.1234', [('phone', '02838251234')]),
    ('ĐT: (024) 3825 1234 (máy lẻ 123)', [('phone', '02438251234')]),
    ('Tel: (84-28) 3825 1234 - Fax: (84-28) 3825 1235', [('phone', '02838251234'), ('phone', '02838251235')]),
    ('+84 225 3825 123', [('phone', '02253825123')]),
    ('SĐT: 901234567', [('phone', P)]),
    (f'https://zalo.me/{P}', [('phone', P)]),
    (f'Giao đơn hàng cho chị Lan {P}', [('phone', P)]),
    (f'Photo CCCD và hộ khẩu của khách {P}', [('phone', P)]),
    ('Số CCCD người đại diện: 79090123456', [('cccd', C)]),
    (f'STK người đại diện: 104709122467, MST của người đại diện: {M}', [('bank', '104709122467'), ('tax', M)]),
    (f'anh Nam-{P}', [('phone', P)]),
    (f'anh Tiến {P}, chị Lương: {P2}', [('phone', P), ('phone', P2)]),  # bỏ dấu thì trùng "tiền", "lương"
    (f'1,{P},{C},01/01/1990', [('phone', P), ('cccd', C)]),
    ('Hotline 1900 1234 hoặc 1800 6868', []),
    ('Doanh thu 84.912.345.678 đồng', []),
    ('đạt 84912345678 VND', []),
    ('tỷ lệ 0.912345678', []),
    (f'Số hợp đồng: {P}/2026/HĐMB', []),
    (f'Hóa đơn số {P}', []),
    (f'DH-{P}', []),
    (f'https://example.com/p/{P}', []),
    ('901234567', []),
    ('slope=3.02447542484, t=00:00:02.123456789, [0.70710678-0.j, 0.060310671139]', []),
    ('239, 0xfff21363ac183226, 0x7f12ac44', []),
    ('AC 12000000 BTU', []),
    ('job 2026-05-12 08:15:32 id a0901234567b', []),
    # --- email
    ('Email: Nguyen.Van.A@Congty.example.vn.', [('email', 'nguyen.van.a@congty.example.vn')]),
    ('<a@example.com>,b_1@example.com', [('email', 'a@example.com'), ('email', 'b_1@example.com')]),
    (f'{P}@example.com', [('email', f'{P}@example.com')]),
    ('logo@2x.png, a@b, @nguyenvana', []),
    # --- tài khoản
    ('STK: 0071000123456 - Vietcombank - Nguyễn Văn A', [('bank', '0071000123456')]),
    ('Số tài khoản 19031234567890 tại Techcombank', [('bank', '19031234567890')]),
    ('Tài khoản ngân hàng BIDV số 12010001234567', [('bank', '12010001234567')]),
    ('A/C No: 123-456-789012', [('bank', '123456789012')]),
    ('STK 0381 000 123 456', [('bank', '0381000123456')]),
    ('0071000123456 VCB', [('bank', '0071000123456')]),
    (f'STK {P} MB', [('bank', P)]),
    ('Tài khoản: 123456789 tại ngân hàng X', [('bank', '123456789')]),
    ('Mã 0071000123456', []),
    ('0071000123456', []),
    ('Nợ TK 131, Có TK 5111, Có TK 33311', []),
    ('Số tiền chuyển khoản: 15000000', []),
    ('chuyển khoản 15000000 cho kho', []),
    ('Nội dung CK: 202612240001', []),
    ('Số thẻ: 9704 1234 5678 9012', []),
    (f'Chủ TK: Nguyễn Văn A - {P}', [('phone', P)]),
    # --- nhiều loại trong một câu
    (f'Bà Lan, CCCD {C}, SĐT {P}, STK 0071000123456 VCB, email lan@example.com, MST {M}',
     [('cccd', C), ('phone', P), ('bank', '0071000123456'), ('email', 'lan@example.com'), ('tax', M)]),
]


@pytest.mark.parametrize('cau, dung', CAU, ids=[c[:45] for c, _ in CAU])
def test_cau(cau, dung):
    assert tim(cau) == dung


@pytest.mark.parametrize('cau, dung', CAU, ids=[c[:45] for c, _ in CAU])
def test_khong_phu_thuoc_kieu_go_dau(cau, dung):
    assert tim(unicodedata.normalize('NFD', cau)) == dung
    assert tim(cau.upper()) == dung or 'zalo.me' in cau or 'anh Nam-' in cau  # chữ hoa dính gạch là dáng của mã
    if 'ĐT:' not in cau:  # "DT" không dấu là nhãn yếu, xem test_dt
        assert tim(plain(cau).replace('đ', 'd').replace('Đ', 'D')) == dung


def test_dt():
    """ĐT là điện thoại; DT không dấu có thể là doanh thu nên không được tự thêm số 0."""
    assert tim('ĐT: 901234567') == [('phone', P)]
    assert tim('DT: 901234567') == []
    assert tim(f'DT: {P}') == [('phone', P)]


def bang(*hang, mode='grid'):
    rows = [Row(mode, 0, i, [Cell(s, j, j + 1) for j, s in enumerate(h) if s], lambda k, i=i: i) for i, h in enumerate(hang, 1) if any(h)]
    return [(h.kind, h.value, noi) for h, noi in find_all(rows) if h.kind not in ('name', 'address')]


def test_tieu_de_cot():
    assert bang(['Họ tên', 'Số CCCD', 'SĐT', 'Mã đơn'], ['A', '79090123456', '901234567', C]) == [('cccd', C, 2), ('phone', P, 2)]
    assert bang(['STT', 'CCCD', 'Lương T05/2026'], ['1', '1302004567', '15000000']) == [('cccd', C2, 2)]  # mất hai số 0


def test_tieu_de_hai_tang():
    assert bang(['Họ tên', 'Căn cước', '', 'Ngân hàng', ''], ['', 'Số', 'Ngày cấp', 'STK', 'Chi nhánh'], ['A', '79090123456', '01/01/2020', '12345678', 'HN']) == [
        ('cccd', C, 3), ('bank', '12345678', 3)]


def test_hang_ghi_chu_khong_xoa_tieu_de():
    assert bang(['Họ tên', 'CCCD', 'SĐT', 'Ghi chú'], ['A', '79090123456', '901234567', ''], ['B', 'chưa có', 'chưa có', 'Đã chuyển khoản'], ['C', '79090123456', '901234567', '']) == [
        ('cccd', C, 2), ('phone', P, 2), ('cccd', C, 4), ('phone', P, 4)]


def test_bang_thu_hai_trong_cung_sheet():
    assert bang(['Họ tên', 'SĐT'], ['A', '901234567'], ['Mã hàng', 'Số lượng'], ['X', '901234567']) == [('phone', P, 2)]


def test_nhan_o_trai():
    assert bang(['Số CCCD', '79090123456'], ['Số TK:', '12345678'], ['Tên thiết bị', 'Điện thoại']) == [('cccd', C, 1), ('bank', '12345678', 2)]
    assert bang(['Tên thiết bị', 'Số seri'], ['Điện thoại', P]) == []


@pytest.mark.parametrize('nhan, so, dung', [
    ('MST cá nhân', M, [('tax', M)]), ('1. Mã số thuế công ty', M, [('tax', M)]), ('MST/CCCD người mua', '79090123456', [('cccd', C)]),
    ('STK nhận lương', '104709122467', [('bank', '104709122467')]), ('Số tài khoản của nhân viên', P, [('bank', P)]), ('SĐT người thân', '901234567', [('phone', P)]),
    ('Số CCCD người đại diện', '79090123456', [('cccd', C)]), ('CCCD/CMND của bên B', '79090123456', [('cccd', C)]), ('Đơn hàng của chị Lan', P, [('phone', P)]),
    ('Số tài khoản mở mới trong năm', '1250000', []), ('Tài khoản ngân hàng đầu kỳ', '250000000', []), ('Đã chuyển STK cho anh Nam', '15000000', []), ('Tài khoản tạm ứng', '15234567', []),
    ('Mã đơn hàng khách đặt', C, []), ('Số sổ BHXH người lao động', '0791234567', []), ('Thuế TNCN đã nộp', M, [])])
def test_nhan_o_trai_co_them_chu_phia_sau(nhan, so, dung):
    """Phiếu thông tin hai cột, không có dấu hai chấm."""
    assert [k[:2] for k in bang(['PHIẾU THÔNG TIN'], ['Họ tên', 'Nguyễn Văn A'], [nhan, so])] == dung


@pytest.mark.parametrize('chu, so', [
    ('Phí chuyển khoản', '206847930'), ('Khách hàng chuyển khoản', '246830448'), ('Tiền gửi ngân hàng Vietcombank', '835807233'), ('Trả nợ vay ngân hàng BIDV', '2786014368'),
    ('Rút tiền mặt từ tài khoản BIDV', '154628337'), ('Thanh toán cước điện thoại', '352345671'), ('Điện thoại, internet', '912345678')])
def test_so_tien_trong_so_ke_toan(chu, so):
    """Tiêu đề kiểu "Thu", "Chi" hoặc không có tiêu đề thì không gì nói đây là số tiền, trừ chính nội dung bên trái."""
    assert bang(['Nội dung', 'Thu', 'Chi'], [chu, so, '19345678']) == []
    assert bang([chu, so]) == []


@pytest.mark.parametrize('chu, so, dung', [(c, '0071000123456', ('bank', '0071000123456', 1)) for c in ('Vietcombank', 'NH Vietcombank CN Thủ Đức', 'Mở tại VCB', 'Nguyễn Văn A - VCB', 'Tài khoản')] + [
    ('Anh Nam - SĐT', '901234567', ('phone', P, 1)), ('Họ tên và số CCCD', '79090123456', ('cccd', C, 1))])
def test_nhan_o_trai_khong_o_dau_o(chu, so, dung):
    assert bang([chu, so]) == [dung]


def test_dong_tren():
    assert bang(['Số tài khoản:'], ['0071000123456'], mode='text') == [('bank', '0071000123456', 2)]
    assert bang(['Có TK 33311'], ['Gọi 1900 1234'], mode='text') == []
    assert bang(['liên hệ theo số 0901 234'], ['567 để được hỗ trợ'], mode='text') == [('phone', P, 1)]  # PDF ngắt số sang dòng sau
