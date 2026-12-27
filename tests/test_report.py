"""Báo cáo PDF: đủ mục, đúng dấu, không vỡ với tên file lạ và lần quét dở."""
import pypdfium2 as pdfium

from vndataguard import report
from vndataguard.store import Store


def ket(*gia_tri, status='ok', reason='', images=0):
    f = [{'kind': k, 'value_key': v, 'masked': '***', 'place': noi, 'confidence': tin, 'why': ''} for k, v, noi, tin in gia_tri]
    return {'status': status, 'reason': reason, 'findings': f, 'counts': {k: sum(x['kind'] == k for x in f) for k, *_ in gia_tri}, 'images': images}


def chu(st, s):
    pdf = pdfium.PdfDocument(report.build(st, st.scan(s)))
    return ' '.join(' '.join(p.get_textpage().get_text_range() for p in pdf).split())


def test_bao_cao_day_du(tmp_path):
    st = Store(tmp_path / 'a.db')
    s = st.start('D:\\Tài liệu & hồ sơ')
    st.set_total(s, 10)
    st.add(s, 'Nhân sự\\Bảng lương <T5> & thưởng.xlsx'.replace('<', '[').replace('>', ']'), '1', ket(*[('cccd', str(i), 'Dòng 1', 95) for i in range(60)], ('phone', 'p', 'Dòng 1', 60), ('email', 'e', 'Tên file', 95), images=2))
    st.add(s, 'Hợp đồng.docx', '2', ket(('bank', 'x', 'Đoạn 1', 85)))      # tên dạng tổ hợp
    st.add(s, 'a' * 5000 + '.txt', '3', ket(('tax', 't', 'Dòng 1', 95)))
    st.add(s, '📁 報告.txt', '5', ket(status='partial', reason='embedded'))   # font không có các ký tự này
    st.add(s, 'khoa.xlsx', '4', ket(status='skipped', reason='password'))
    for i, ten in enumerate(('x.jpg', 'y.JPG', 'z.doc', 'khongduoi')):
        st.add(s, ten, f'u{i}', ket(status='skipped', reason='unsupported'))
    st.finish(s, 'cancelled')
    t = chu(st, s)
    for can in ('1. Tóm tắt', '2. Bảng rủi ro', '3. File cần xử lý trước', '4. Gợi ý hành động', '5. File chưa đọc trọn vẹn', '6. Phạm vi và giới hạn',
                'D:\\Tài liệu & hồ sơ', 'Bảng lương [T5] & thưởng.xlsx', 'Hợp đồng.docx', 'bị hủy giữa chừng, còn 1 trên 10 file chưa được quét',
                'tìm thấy 64 vị trí có dữ liệu cá nhân trong 3 file', 'Có mật khẩu', '.jpg (2)', '.doc (1)', 'không có đuôi (1)', 'Đổi tên 1 file', 'Xem lại 1 vị trí',
                'Có 2 ảnh trong 1 file', 'hỗ trợ rà soát', 'Trang 1'):
        assert can in t, can
    assert '{' not in t   # quên chữ f trước chuỗi
    assert 'nhận nhầm. Các vị trí' not in t
    st.mark(st.findings(st.file(2))[0][0]['id'], True)
    t = chu(st, s)
    assert 'đánh dấu 1 vị trí là nhận nhầm' in t and 'Hợp đồng.docx' not in t


def test_khong_co_gi(tmp_path):
    st = Store(tmp_path / 'a.db')
    s = st.start('D:\\x')
    st.finish(s, 'done')
    assert 'không tìm thấy dữ liệu cá nhân' in chu(st, s)
    s = st.start('D:\\x')
    st.add(s, 'hong.pdf', '1', ket(status='skipped', reason='corrupt'))
    st.finish(s, 'done')
    t = chu(st, s)
    assert 'chưa được coi là sạch' in t and 'hong.pdf' in t
