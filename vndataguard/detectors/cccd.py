"""Số căn cước công dân, cũng là số định danh cá nhân và mã số thuế cá nhân."""
import re
from datetime import date

from . import NGUON, Hit

KIND, NAME, SHORT, WEIGHT = 'cccd', 'CCCD', 'CCCD', 10

TINH = frozenset('''001 002 004 006 008 010 011 012 014 015 017 019 020 022 024 025 026 027 030 031 033 034 035 036 037 038 040 042 044 045 046
    048 049 051 052 054 056 058 060 062 064 066 067 068 070 072 074 075 077 079 080 082 083 084 086 087 089 091 092 093 094 095 096'''.split())
_LIEN = re.compile(r'(?<!\d)\d{12}(?!\d)')
_ROI = re.compile(r'(?<!\d)\d(?:[ .-]?\d){11}(?!\d)')
_THIEU = re.compile(r'(?<!\d)\d{10,11}(?!\d)')


def noi_khai_sinh(so):
    """'tinh', 'nuoc' hoặc None nếu sai một trong ba phần: mã nơi khai sinh, thế kỷ, năm sinh."""
    the_ky, nam = int(so[3]), int(so[4:6])
    if the_ky > 3 or 1900 + the_ky // 2 * 100 + nam > date.today().year:
        return None
    return 'tinh' if so[:3] in TINH else 'nuoc' if 101 <= int(so[:3]) <= 295 else None


def find(t):
    for m in _LIEN.finditer(t.low):
        so, nhan = m[0], t.label(*m.span())
        noi = noi_khai_sinh(so)
        if not noi or not t.loose(*m.span()):
            continue
        if nhan and (nhan.has('cccd') or nhan.has('tax')):
            la_mst = '' if nhan.has('cccd') else ' (mã số thuế cá nhân trùng số CCCD)'
            yield Hit(KIND, so, *m.span(), 95 if noi == 'tinh' else 80, f'Đúng cấu trúc, {NGUON[nhan.source]}{la_mst}')
        elif noi == 'tinh' and not (nhan and nhan.other('phone') and nhan.other('bhxh')) and not (so[3] in '01' and so[4:6] < '20'):
            yield Hit(KIND, so, *m.span(), 60, 'Đúng cấu trúc nhưng không có từ khóa đi kèm')
    for m in _ROI.finditer(t.low):
        so, nhan = re.sub(r'\D', '', m[0]), t.label(*m.span())
        if len(m[0]) > 12 and nhan and nhan.has('cccd') and noi_khai_sinh(so) and t.loose(*m.span()):
            yield Hit(KIND, so, *m.span(), 90, f'Đúng cấu trúc, viết tách nhóm, {NGUON[nhan.source]}')
    for m in _THIEU.finditer(t.low):
        so, nhan = m[0].zfill(12), t.label(*m.span())
        if m[0][0] != '0' and nhan and (nhan.has('cccd') or nhan.has('tax')) and t.cell_like(*m.span(), nhan) and noi_khai_sinh(so) == 'tinh':
            yield Hit(KIND, so, *m.span(), 80, f'Đúng cấu trúc sau khi thêm lại số 0 ở đầu, {NGUON[nhan.source]}')


def mask(v):
    return f'{v[:3]}*******{v[-2:]}'
