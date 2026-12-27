"""Điểm rủi ro của một file. Trọng số là lựa chọn của dự án, không phải quy định pháp luật.

Điểm = tổng (trọng số loại x hệ số số lượng) x hệ số nhiều loại, tối đa 100.
Số lượng là số giá trị khác nhau, đã trừ các phát hiện bị đánh dấu nhận nhầm.
"""
from .detectors import ALL, BY_KIND

SO_LUONG = ((100, 8), (10, 5), (2, 2), (1, 1))          # (từ bao nhiêu giá trị khác nhau, hệ số)
NHIEU_LOAI = ((3, 1.5), (2, 1.25), (1, 1))              # (từ bao nhiêu loại, hệ số)
MUC = ((50, 'cao', 'Cao'), (15, 'tb', 'Trung bình'), (1, 'thap', 'Thấp'))
TEN_MUC = {ma: ten for _, ma, ten in MUC}


def _khoang(bang):
    """Đổi bảng trên thành [('2–9', hệ số)] tăng dần, để giao diện và báo cáo luôn khớp với code."""
    ra = []
    for (tu, h), tren in zip(bang, (None, *(t for t, _ in bang))):
        ra.append((f'từ {tu}' if not tren else str(tu) if tren == tu + 1 else f'{tu}–{tren - 1}', h))
    return ra[::-1]


CONG_THUC = {'trong_so': sorted(((d.NAME, d.WEIGHT) for d in ALL), key=lambda x: -x[1]), 'so_luong': _khoang(SO_LUONG),
             'nhieu_loai': _khoang(NHIEU_LOAI), 'muc': _khoang([(tu, ten) for tu, _, ten in MUC])}


def _bac(bang, n):
    return next((h for tu, h in bang if n >= tu), 0)


def score(counts):
    """counts: {loại: số giá trị khác nhau}."""
    co = {k: n for k, n in counts.items() if n}
    diem = sum(BY_KIND[k].WEIGHT * _bac(SO_LUONG, n) for k, n in co.items()) * _bac(NHIEU_LOAI, len(co))
    return min(100, int(diem + 0.5))


def level(diem):
    return next((ma for tu, ma, _ in MUC if diem >= tu), '')


def explain(counts):
    """Các dòng phép tính để hiện cạnh điểm: [(tên loại, trọng số, số giá trị, hệ số, thành phần)], hệ số nhiều loại."""
    dong = [(d.NAME, d.WEIGHT, counts[d.KIND], _bac(SO_LUONG, counts[d.KIND]), d.WEIGHT * _bac(SO_LUONG, counts[d.KIND])) for d in ALL if counts.get(d.KIND)]
    return sorted(dong, key=lambda x: -x[4]), _bac(NHIEU_LOAI, len(dong))
