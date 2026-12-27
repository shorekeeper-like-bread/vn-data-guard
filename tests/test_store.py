"""Che, khóa, lưu trữ và điểm rủi ro."""
import pytest

from vndataguard import detectors, keys, risk, worker
from vndataguard.masking import mask_name
from vndataguard.store import Store


@pytest.mark.parametrize('ten, che', [
    ('HS_NguyenVanAn_079090123456.docx', 'HS_N*****V**A*_079*******56.docx'),
    ('CV Trần Thị Bích Hằng.pdf', 'CV T*** T** B*** H***.pdf'),
    ('Khảo sát 12 Lê Lợi, phường 5, Hà Nội.docx', 'Khảo sát ** L* L**, p***** *, H* N**.docx'),
    ('KH 0901.234.567 báo giá.pdf', 'KH 090*.***.*67 báo giá.pdf'),
    ('thư của an.nguyen@example.com.txt', 'thư của a********@example.com.txt'),
    ('Chuyển tiền 12345678901234.xlsx', 'Chuyển tiền 123*********34.xlsx'),   # không rõ là số gì nhưng dài thì vẫn che
    ('Báo cáo 2026-05-12 081532.docx', 'Báo cáo 2026-05-12 081532.docx'),
    ('IMG_20260512_081532.jpg', 'IMG_20260512_081532.jpg'),
    ('Bang luong T05-2026.xlsx', 'Bang luong T05-2026.xlsx'),
])
def test_che_ten(ten, che):
    assert mask_name(ten) == che


@pytest.mark.parametrize('loai, goc, che', [
    ('cccd', '079090123456', '079*******56'), ('phone', '0901234567', '090*****67'), ('phone', '02838251234', '028******34'), ('email', 'an.nguyen@example.com', 'a***@example.com'),
    ('bank', '0071000123456', '**********456'), ('bank', '12345678', '******78'), ('tax', '0100109106', '01******06'), ('tax', '0100109106001', '01******06-001')])
def test_che_gia_tri(loai, goc, che):
    assert detectors.BY_KIND[loai].mask(goc) == che


def test_khoa_dpapi(tmp_path):
    key, mat = keys.load(tmp_path)
    assert len(key) == 32 and not mat
    assert key not in (tmp_path / 'hmac.key').read_bytes()       # trên đĩa chỉ có bản đã mã hóa
    assert keys.load(tmp_path) == (key, False)
    (tmp_path / 'hmac.key').write_bytes(b'khoa cua may khac')
    moi, mat = keys.load(tmp_path)
    assert mat and moi != key and keys.load(tmp_path) == (moi, False)


def test_diem():
    assert risk.score({}) == 0 and risk.level(0) == ''
    assert risk.score({'cccd': 50}) == 50 and risk.level(50) == 'cao'
    assert risk.score({'phone': 1}) == 4 and risk.level(4) == 'thap'
    hop_dong = {'cccd': 1, 'bank': 1, 'phone': 2, 'email': 1, 'tax': 1}
    assert risk.score(hop_dong) == 44 and risk.level(44) == 'tb'
    assert risk.score({'cccd': 500, 'bank': 500, 'phone': 500}) == 100
    dong, nhan = risk.explain(hop_dong)
    assert int(sum(d[4] for d in dong) * nhan + 0.5) == 44       # phép tính hiện ra khớp điểm


def ket(*gia_tri, status='ok', reason=''):
    f = [{'kind': k, 'value_key': v, 'masked': '***', 'place': 'Dòng 1', 'confidence': 95, 'why': ''} for k, v in gia_tri]
    return {'status': status, 'reason': reason, 'findings': f, 'counts': {k: sum(x['kind'] == k for x in f) for k, _ in gia_tri}, 'images': 0}


def test_nhan_nham_nho_qua_cac_lan_quet(tmp_path):
    st = Store(tmp_path / 'a.db')
    lan1 = st.start('C:\\x')
    st.add(lan1, 'a', 'ka', ket(('phone', 'hotline'), ('phone', 'hotline'), ('cccd', '1')))
    st.add(lan1, 'b', 'kb', ket(('phone', 'hotline'), ('phone', '2')))
    a, b = (r['id'] for r in st.risky(lan1)[0])
    assert [st.file(x)['score'] for x in (a, b)] == [18, 8] and st.by_kind(lan1) == {'cccd': (1, 1), 'phone': (4, 2)}

    hot = next(x['id'] for x in st.findings(st.file(a))[0] if x['kind'] == 'phone')
    assert st.mark(hot, True) == a                                # chỉ trong file a, cả hai vị trí
    assert [st.file(x)['score'] for x in (a, b)] == [10, 8] and st.by_kind(lan1)['phone'] == (2, 1)
    st.mark(hot, True, moi_file=True)
    assert [st.file(x)['score'] for x in (a, b)] == [10, 4]
    assert [x['bo'] for x in st.findings(st.file(b))[0]] == [2, 0]

    lan2 = st.start('C:\\x')
    st.add(lan2, 'a', 'ka', ket(('phone', 'hotline'), ('cccd', '1')))
    assert st.risky(lan2)[0][0]['score'] == 10                    # lần quét sau vẫn nhớ
    st.mark(hot, False)
    assert [r['score'] for r in st.risky(lan1)[0]] == [18, 8] and st.risky(lan2)[0][0]['score'] == 18
    assert st.mark(999, True) is None


def test_file_da_loai_het_van_tim_lai_duoc(tmp_path):
    st = Store(tmp_path / 'a.db')
    s = st.start('x')
    st.add(s, 'a', 'ka', {**ket(('phone', 'hotline')), 'counts': {'phone': 9000}})  # quá nhiều vị trí nên chỉ lưu một phần
    st.add(s, 'b', 'kb', ket(('email', 'e')))
    st.mark(st.findings(st.file(1))[0][0]['id'], True)
    ten = lambda ds: [r['path'] for r in ds[0]]  # noqa: E731
    assert ten(st.risky(s)) == ['b'] and st.by_kind(s) == {'email': (1, 1)} and st.overview(s)['hidden'] == 1
    assert ten(st.risky(s, level='bo')) == ten(st.risky(s, kind='phone', level='bo')) == ['a'] and st.risky(s, kind='email', level='bo')[1] == 0
    st.mark(1, False)
    assert ten(st.risky(s)) == ['a', 'b'] and st.by_kind(s)['phone'] == (9000, 1) and st.overview(s)['hidden'] == 0


def test_loc_va_danh_sach_khong_doc_duoc(tmp_path):
    st = Store(tmp_path / 'a.db')
    s = st.start('x')
    st.add(s, 'cao', '1', ket(*[('cccd', str(i)) for i in range(60)]))
    st.add(s, 'thap', '2', ket(('email', 'a')))
    st.add(s, 'sach', '3', ket())
    st.add(s, 'khoa', '4', ket(status='skipped', reason='password'))
    st.add(s, 'anh', '5', ket(('phone', 'p'), status='skipped', reason='unsupported'))
    ten = lambda ds: [r['path'] for r in ds[0]]  # noqa: E731
    assert ten(st.risky(s)) == ['cao', 'anh', 'thap'] and ten(st.risky(s, kind='email')) == ['thap'] and ten(st.risky(s, level='cao')) == ['cao']
    assert st.risky(s, limit=1, offset=1)[1] == 3
    assert ten(st.unread(s)) == ['khoa', 'anh'] and ten(st.unread(s, bo_qua='unsupported')) == ['khoa']
    assert st.by_level(s) == {'cao': 1, 'thap': 2, '': 2}
    assert Store(tmp_path / 'a.db').scan(s)['status'] == 'interrupted'  # tắt máy giữa chừng


def test_qua_nhieu_vi_tri_van_dem_du_loai_va_gia_tri(tmp_path, monkeypatch):
    monkeypatch.setattr(worker, 'MAX_PLACES', 5)
    dong = ['Hotline 0901234567'] * 50 + [f'SĐT 09120000{i:02d}' for i in range(20)] + ['CCCD 079090123456']
    (tmp_path / 'a.txt').write_text('\n'.join(dong), encoding='utf-8')
    k = worker.analyze(str(tmp_path / 'a.txt'), 'a.txt', b'k')
    assert k['counts'] == {'phone': 70, 'cccd': 1}
    assert len({f['value_key'] for f in k['findings']}) == 22 and len(k['findings']) == 26
