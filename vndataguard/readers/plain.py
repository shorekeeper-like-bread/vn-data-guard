""".txt và .csv."""
import csv
import io
import re
import statistics

from ..text import plain
from . import Cell, Row, Skip

DAI = 20_000  # dòng dài hơn thì cắt ở dấu cách, để một dòng khổng lồ không làm treo regex
csv.field_size_limit(10 * 2**20)


def _bang_ma(data):
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return 'utf-16'
    dau = data[:4096]
    if dau.count(0) > len(dau) // 4:  # UTF-16 không có BOM: cứ hai byte có một byte 0
        return 'utf-16-le' if dau[1::2].count(0) >= dau[::2].count(0) else 'utf-16-be'
    if 0 in dau:
        raise Skip('corrupt')  # file nhị phân đổi đuôi
    try:
        data.decode('utf-8')
        return 'utf-8-sig'
    except UnicodeDecodeError:
        return 'cp1258'  # bảng mã Windows tiếng Việt; chữ số đọc đúng ở mọi bảng mã một byte


def _mo(data):
    return io.TextIOWrapper(io.BytesIO(data), encoding=_bang_ma(data), errors='replace', newline='')


def _dau_phan_cach(dong):
    if dong and re.fullmatch(r'sep=(.)\s*', dong[0]):
        return dong[0][4]

    def so_cot(d):
        cot = [len(h) for h in csv.reader(dong, delimiter=d) if h]
        return statistics.median(cot) if cot else 0
    return max(',;\t|', key=so_cot)


def csv_rows(data, info):
    f = _mo(data)
    dong = [d for d, _ in zip(f, range(30))]
    f.seek(0)
    for i, hang in enumerate(csv.reader(f, delimiter=_dau_phan_cach(dong)), 1):
        # ="0901..." là mẹo để Excel không xóa số 0 ở đầu
        o = [(j, v[2:-1] if v.startswith('="') else v) for j, v in enumerate(hang, 1) if v.strip()]
        if o:
            yield Row('grid', 0, i, [Cell(v, j, j + 1) for j, v in o], lambda k, i=i, o=o: f'Dòng {i}, cột {o[k][0]}')


def cat_dai(s):
    while len(s) > DAI:
        k = s.rfind(' ', 0, DAI)
        k = k if k > 0 else DAI
        yield s[:k]
        s = s[k:]
    yield s


def txt_rows(data, info):
    for i, dong in enumerate(_mo(data), 1):
        for s in cat_dai(plain(dong.rstrip('\r\n'))) if len(dong) > DAI else (dong.rstrip('\r\n'),):
            if s.strip():
                yield mot_dong(i, s)


def mot_dong(i, s):
    noi = lambda k: f'Dòng {i}'  # noqa: E731
    for d in '|\t':  # bảng ghi bằng ký tự ngăn cột
        if d in s:
            return Row('grid', d, i, [Cell(v, j, j + 1) for j, v in enumerate(s.split(d)) if v.strip()], noi)
    s = plain(s)
    # cột canh bằng dấu cách: quy mỗi ký tự thành 5 đơn vị cho cùng cỡ với tọa độ PDF
    o = [Cell(m.group(), m.start() * 5, m.end() * 5, [(k * 5, k * 5 + 5) for k in range(*m.span())]) for m in re.finditer(r'\S+(?: \S+)*', s)]
    return Row('layout' if len(o) > 1 else 'text', 0, i, o, noi)
