"""Số tài khoản ngân hàng. Không có định dạng chung nên chỉ báo khi có ngữ cảnh."""
import re

from . import NGUON, Hit

KIND, NAME, SHORT, WEIGHT = 'bank', 'Số tài khoản', 'STK', 8

_SO = re.compile(r'(?<!\d)\d{6,19}(?!\d)|(?<!\d)\d{2,6}(?:[ .-]\d{2,6}){1,6}(?!\d)')
_NGAY = re.compile(r'\d{1,2}[ .-]\d{1,2}[ .-]\d{2,4}|\d{4}[ .-]\d{1,2}[ .-]\d{1,2}')
_TIEN = re.compile(r'[1-9]\d{0,2}(?:[ .]\d{3})+')


def find(t):
    for m in _SO.finditer(t.low):
        so = re.sub(r'\D', '', m[0])
        if not 6 <= len(so) <= 19 or _NGAY.fullmatch(m[0]) or t.money(m.end()) or not t.loose(*m.span()):
            continue
        nhan = t.label(*m.span())
        if nhan and nhan.has(KIND, 3):
            if not (_TIEN.fullmatch(m[0]) and not t.whole(*m.span())):
                yield Hit(KIND, so, *m.span(), 85 if nhan.near else 70, f'Có nhãn số tài khoản: {NGUON[nhan.source]}')
        elif len(so) < 8 or so.endswith('000') or _TIEN.fullmatch(m[0]):
            continue  # nhãn yếu mà số tròn nghìn thì khả năng cao là số tiền
        elif nhan and nhan.has(KIND):
            gan = t.near_bank(*m.span())
            yield Hit(KIND, so, *m.span(), 85 if gan else 75, 'Có từ "tài khoản" hoặc "chuyển khoản"' + (' và tên ngân hàng cạnh số' if gan else ''))
        elif not (nhan and nhan.other(KIND)) and t.near_bank(*m.span()):
            yield Hit(KIND, so, *m.span(), 65, 'Chỉ có tên ngân hàng cạnh số')


def mask(v):
    hien = 3 if len(v) >= 9 else 2
    return '*' * (len(v) - hien) + v[-hien:]
