"""Số điện thoại Việt Nam, di động và cố định."""
import re

from . import NGUON, Hit

KIND, NAME, SHORT, WEIGHT = 'phone', 'Số điện thoại', 'ĐT', 4

DI_DONG = frozenset('32 33 34 35 36 37 38 39 52 55 56 58 59 70 76 77 78 79 81 82 83 84 85 86 87 88 89 90 91 92 93 94 95 96 97 98 99'.split())
MA_VUNG = frozenset('24 28'.split() + [str(n) for a, b in ((203, 216), (218, 222), (225, 229), (232, 239), (251, 252), (254, 263), (269, 277), (290, 294), (296, 297), (299, 299))
                                       for n in range(a, b + 1)])
_N = r'[ .()-]{0,3}\d'
_SO = re.compile(r'(?<!\d)(?:\(?\+ ?84\)?|\(84\)|0084|84|\(?0)(?:[ .-]{0,3}(?:\(0\)|0))?'
                 rf'([ .()-]{{0,3}}(?:2(?:{_N}){{9}}|[3-57-9](?:{_N}){{8}}))(?!\d)')
_THIEU = re.compile(r'(?<!\d)(?:[35789]\d{8}|2\d{9})(?!\d)')
_TIEN = re.compile(r'\d{1,3}(?:\.\d{3})+')


def loai(so):
    """so là số quốc gia không có 0 ở đầu. Trả về 'cap' (đầu số đã cấp), 'quy hoach', 'co dinh' hoặc None."""
    if len(so) == 9:
        return 'cap' if so[:2] in DI_DONG else 'quy hoach' if so[0] in '345789' and so[:2] != '80' else None
    vung = so[:2] if so[:2] in MA_VUNG else so[:3]
    return 'co dinh' if len(so) == 10 and vung in MA_VUNG and so[len(vung)] in '23456789' else None


def find(t):
    for m in _SO.finditer(t.low):
        s, e = m.span()
        so = re.sub(r'\D', '', m[1])
        kieu, nhan = loai(so), t.label(s, e)
        if not kieu or nhan and nhan.other(KIND) or not t.loose(s, e):
            continue
        co_nhan = nhan and nhan.has(KIND)
        # cụm số dài hơn viết cùng kiểu, ví dụ số tài khoản "0381 000 123 456"
        if (d := re.search(r'\d([ .-])\d', m[0])) and re.match(rf'[{d[1]}][1-9]\d{{1,3}}(?!\d)', t.low[e:]):
            continue
        if not co_nhan and (kieu == 'quy hoach' or re.match(r'0\.|\d\d\.\d{9}', m[0])  # 0.912345678 là số thập phân
                            or m[0][0] != '0' and (_TIEN.fullmatch(m[0]) or t.money(e))):  # 84.912.345.678 là số tiền
            continue
        if co_nhan:
            yield Hit(KIND, '0' + so, s, e, 90 if kieu == 'co dinh' else 95, f'Đúng đầu số, {NGUON[nhan.source]}')
        else:
            yield Hit(KIND, '0' + so, s, e, 60 if kieu == 'co dinh' else 75, 'Đúng đầu số nhưng không có từ khóa đi kèm')
    for m in _THIEU.finditer(t.low):
        nhan = t.label(*m.span())
        if nhan and nhan.has(KIND, 3) and loai(m[0]) and t.cell_like(*m.span(), nhan):
            yield Hit(KIND, '0' + m[0], *m.span(), 80, f'Đúng đầu số sau khi thêm lại số 0 ở đầu, {NGUON[nhan.source]}')


def mask(v):
    return f'{v[:3]}{"*" * (len(v) - 5)}{v[-2:]}'
