"""Mã số thuế 10 số và 13 số. Loại 12 số trùng CCCD do cccd.py nhận để không đếm hai lần."""
import re

from . import NGUON, Hit

KIND, NAME, SHORT, WEIGHT = 'tax', 'Mã số thuế', 'MST', 1

_SO = re.compile(r'(?<!\d)(\d(?:[ .]?\d){9})(?: ?- ?(\d{3})|(\d{3}))?(?!\d)')
_TRONG_SO = (31, 29, 23, 19, 17, 13, 7, 5, 3)


def dung(so):
    """Chữ số thứ 10 là chữ số kiểm tra."""
    return int(so[9]) == 10 - sum(w * int(d) for w, d in zip(_TRONG_SO, so)) % 11 and so[2:9] != '0000000'


def find(t):
    for m in _SO.finditer(t.low):
        so, duoi, nhan = re.sub(r'\D', '', m[1]), m[2] or m[3] or '', t.label(*m.span())
        if not dung(so) or duoi == '000' or not t.loose(*m.span()):
            continue
        if nhan and nhan.has(KIND):
            yield Hit(KIND, so + duoi, *m.span(), 95, f'Đúng chữ số kiểm tra, {NGUON[nhan.source]}')
        elif m[2] and len(m[0]) == 14 and not (nhan and nhan.other(KIND)):
            yield Hit(KIND, so + duoi, *m.span(), 70, 'Đúng dạng 10-3 số và chữ số kiểm tra, không có từ khóa đi kèm')
    for m in re.finditer(r'(?<!\d)\d{9}(?!\d)', t.low):
        nhan = t.label(*m.span())
        if nhan and nhan.has(KIND) and t.cell_like(*m.span(), nhan) and dung('0' + m[0]):
            yield Hit(KIND, '0' + m[0], *m.span(), 80, f'Đúng chữ số kiểm tra sau khi thêm lại số 0 ở đầu, {NGUON[nhan.source]}')


def mask(v):
    return f'{v[:2]}******{v[8:10]}' + (f'-{v[10:]}' if len(v) > 10 else '')
