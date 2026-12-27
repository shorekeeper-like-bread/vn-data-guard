"""Che dữ liệu cá nhân nằm trong tên file, tên thư mục và tên sheet."""
import os
import re
import unicodedata

from .detectors import detect
from .keys import fingerprint
from .tables import Text
from .text import plain

_DAU_CHU = re.compile(r'(?<![A-Za-z])[a-z]|(?<![A-Z])[A-Z]')  # chữ cái đầu của mỗi từ, kể cả viết liền "NguyenVanA"
_SO_DAI = re.compile(r'\d(?:[ .-]?\d){8,}')
_THOI_GIAN = re.compile(r'20\d\d[ .-]?(?:0[1-9]|1[0-2])[ .-]?(?:0[1-9]|[12]\d|3[01])(?:[ .-]?\d){0,9}')


def name_text(name):
    """Tên file dùng dấu gạch dưới thay dấu cách."""
    return Text(name.replace('_', ' '))


def mask_path(path):
    return '\\'.join(mask_name(p) for p in path.split('\\'))


def mask_name(name):
    """Thay chữ số, phần tên email, họ tên và địa chỉ bằng *, giữ nguyên độ dài để người dùng vẫn nhận ra file."""
    name = unicodedata.normalize('NFC', name).encode('utf-8', 'replace').decode()  # NTFS cho phép tên có ký tự Unicode hỏng, SQLite thì không
    goc = [i for i, ch in enumerate(name) for _ in plain(ch.replace('_', ' '))]  # vị trí trong chữ đã chuẩn hóa -> vị trí trong tên
    t = name_text(name)
    can = [(h.start, h.end, h.kind in ('name', 'address')) for h in detect(t)]
    can += [(*m.span(), False) for m in _SO_DAI.finditer(t.low) if not _THOI_GIAN.fullmatch(m[0])]
    ra = list(name)
    for s, e, la_chu in can:
        a_cong = t.low.find('@', s, e)
        if la_chu:
            dau = {s + m.start() for m in _DAU_CHU.finditer(t.pd[s:e])}
            che = [k for k in range(s, e) if t.low[k].isalnum() and k not in dau]
        else:
            che = range(s + 1, a_cong) if a_cong > 0 else [k for k in range(s, e) if t.low[k].isdigit()][3:-2]
        for k in che:
            ra[goc[k]] = '*'
    return ''.join(ra)


def tim_lai(root, path, path_key, key):
    """Đường dẫn thật của một file mà database chỉ có tên đã che, hoặc None. Dò trên ổ đĩa rồi xác nhận bằng HMAC."""
    o_dia, phan = os.path.splitdrive(os.path.join(root, path))
    cho = [o_dia + '\\']
    for p in filter(None, phan.split('\\')):
        moi = []
        for d in cho:
            if '*' not in p:
                moi.append(os.path.join(d, p))
                continue
            try:
                with os.scandir(d) as it:
                    moi += [e.path for e in it if mask_name(e.name) == p]
            except OSError:
                pass
        cho = moi
    return next((p for p in cho if path_key in (fingerprint(key, os.path.normcase(p)), fingerprint(key, os.path.normcase(os.path.realpath(p)))) and os.path.exists(p)), None)
