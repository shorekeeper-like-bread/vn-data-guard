"""Địa chỉ Việt Nam: chuỗi số nhà, đường, thôn, phường, quận, tỉnh nối nhau bằng dấu phẩy. Tên tỉnh đứng một mình không phải địa chỉ của ai."""
import re

from .. import keywords as kw
from .. import places
from . import Hit

KIND, NAME, SHORT, WEIGHT = 'address', 'Địa chỉ', 'Địa chỉ', 3

_NGUON = {'in': 'có nhãn ngay trước', 'left': 'có nhãn ở ô bên trái', 'head': 'có tiêu đề cột phù hợp', 'prev': 'có nhãn ở dòng trên'}


def _chuoi(p, kd, s):
    """(cuối, số thành phần, có tên tỉnh) của chuỗi thành phần địa chỉ bắt đầu tại s."""
    i, n, e = s, 0, s
    while True:
        if n and (cuoi := places.tinh_o(p, i)):
            return cuoi, n + 1, True
        m = places.THANH_PHAN.match(p, i)
        if not m or not re.search(r'[A-Z\d]', m[0]):
            return e, n, False
        e, n = i + len(m[0].rstrip()), n + 1
        # "12 Lê Lợi Hà Nội": tỉnh viết liền không có dấu phẩy
        ngan = places.NGAN.match(p, e)
        if not ngan:
            return e, n, bool(places.tinh_cuoi(re.sub(r'\W+', ' ', kd[i:e]).strip()))
        i = ngan.end()


def _nhan(t, s, e):
    if kw.NHAN_DIA_CHI_TRUOC.search(t.kd[max(0, s - 60):s]):
        return 'in'
    if not re.search(r'\w', t.kd[:s]):
        if t.ben_trai:
            return 'left' if t.ben_trai == 'address' else None
        if t.dong_tren:
            return 'prev' if t.dong_tren == 'address' else None
    return 'head' if t.cot_chu(s, e) == 'address' else None


def _tron(t, s, e):
    return re.sub(r'[\W_]+', ' ', t.kd[s:e]).strip()


def find(t):
    p, kd, roi = places.bo_sai_dau(t), t.kd, -1
    for m in places.DAU.finditer(p):
        s = m.start()
        if s < roi:
            continue
        so = re.match(r'\d[\d/a-z-]*\s+', kd[s:])
        if so and (places.tinh_o(p, s + so.end()) or re.match(r'\w+', t.goc[s + so.end():].lower())[0] in places.DON_VI):
            continue
        e, n, tinh = _chuoi(p, kd, s)
        doan = kd[s:e]
        tu = set(places.CO_TU.findall(doan))
        nhan = _nhan(t, s, e)
        if not nhan and (n < 2 or not tinh and not (len(tu) > 1 and places.CO_CAP.search(doan))) or not re.search(r'[a-z]{2}', doan):
            continue
        roi = e
        if nhan:
            if n > 1 or tu or tinh or re.match(r'\d', doan):
                yield Hit(KIND, _tron(t, s, e), s, e, 90, f'Đúng dạng địa chỉ, {_NGUON[nhan]}')
        else:
            yield Hit(KIND, _tron(t, s, e), s, e, 75 if tu else 65, 'Đúng dạng địa chỉ nhưng không có nhãn đi kèm')
    # có nhãn nhưng viết thường hoặc không theo khuôn: lấy đến hết ô hoặc hết câu
    cho = [(m.end(), 'in') for m in kw.NHAN_DIA_CHI.finditer(kd)]
    dau = re.search(r'\w', kd)
    if dau and not cho and (nhan := _nhan(t, dau.start(), len(kd))):
        cho = [(dau.start(), nhan)]
    for s, nguon in cho:
        m = re.match(r'\s*(\w(?:(?!;|\.\s+[A-Z]|\s{2}|[,.\s]\s*(?i:' + kw.NHAN_KE + r')\b).)*)', p[s:s + 300])
        if not m:
            continue
        a, b = s + m.start(1), s + len(m[1].rstrip(' .,-')) + m.start(1)
        doan = kd[a:b]
        phan = [x for x in re.split(r',|\s-\s', doan) if x.strip()]
        co_tinh = bool(places.tinh_cuoi(_tron(t, a, b)))
        if len(doan) <= 200 and len(doan.split()) > 2 and '@' not in doan and '://' not in doan and (len(phan) > 1 and (co_tinh or places.CO_TU.search(doan)) or re.match(r'\d+[a-z]?(?:/\d+[a-z]?)* [a-z]{2}', doan)):
            yield Hit(KIND, _tron(t, a, b), a, b, 85, f'Có số nhà, tên đường hoặc tên tỉnh, {_NGUON[nguon]}')


def mask(v):
    return ', '.join(x for x in ('***', places.tinh_cuoi(v)) if x)
