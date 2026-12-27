"""Đọc .xlsx theo dòng, gồm sheet ẩn, ghi chú ô và hộp văn bản."""
import io
import os
import re
import warnings
import xml.etree.ElementTree as ET

os.environ['OPENPYXL_LXML'] = 'False'  # máy phát triển có lxml, máy khách thì không: luôn dùng cùng một bộ đọc XML
import openpyxl  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

from ..masking import mask_name  # noqa: E402
from . import Cell, Row, Skip, anh, name, open_zip  # noqa: E402
from .docx import attr, rels  # noqa: E402

warnings.filterwarnings('ignore', module='openpyxl')


def _chu(o):
    """Chữ như người dùng nhìn thấy trong ô, ở mức đủ để phân biệt số tiền với số điện thoại."""
    v = o.value
    if isinstance(v, str):
        return v
    if v is None or isinstance(v, bool):
        return ''
    if not isinstance(v, (int, float)):
        return v.strftime('%d/%m/%Y') if hasattr(v, 'strftime') else str(v)
    if isinstance(v, float):
        if not v.is_integer() or abs(v) >= 1e19:
            return repr(v)
        v = int(v)
    dang = (o.number_format or '').replace('\\', '').replace('"', '')
    if ',' in dang:
        return f'{v:,}'
    if v >= 0 and dang.startswith('0') and re.fullmatch(r'[0# ()-]+', dang):  # 000000000000, 0### ### ###
        return str(v).zfill(dang.count('0') + dang.count('#'))
    return str(v)


def _ngoai_luoi(z, sheet_part):
    """Ghi chú và hộp văn bản: openpyxl ở chế độ đọc dần không trả về."""
    for loai, part in rels(z, sheet_part).values():
        if part not in z.NameToInfo or loai not in ('comments', 'drawing'):
            continue
        for el in ET.fromstring(z.read(part)).iter():
            if name(el.tag) == 'comment':
                yield f'ghi chú ô {el.get("ref")}', ''.join(t.text or '' for t in el.iter() if name(t.tag) == 't')
            elif name(el.tag) == 'txBody':
                yield 'hộp văn bản', '\n'.join(''.join(t.text or '' for t in p.iter() if name(t.tag) == 't') for p in el if name(p.tag) == 'p')


def _con_du_lieu_an(z, sheet):
    """File nhúng, hoặc dữ liệu Excel chép sẵn: ô lấy từ file khác, bảng pivot mà sheet hay bảng nguồn không còn trong file."""
    co = sheet | {ET.fromstring(z.read(n)).get('displayName') for n in z.namelist() if '/tables/table' in n}
    for n in z.namelist():
        if '/embeddings/' in n or '/externalLinks/externalLink' in n and b'<v>' in z.read(n):
            return True
        if '/pivotCache/pivotCacheDefinition' in n:
            nguon = [e.get('sheet') or e.get('name') for e in ET.fromstring(z.read(n)).iter() if name(e.tag) == 'worksheetSource' and not attr(e, 'id')]
            if not co.issuperset(nguon or [None]):
                return True
    return False


def rows(data, info):
    with open_zip(data) as z:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
        if not wb.worksheets:
            raise Skip('corrupt')
        if _con_du_lieu_an(z, {ws.title for ws in wb.worksheets}):
            info['partial'] = 'embedded'
        for ws in wb.worksheets:
            ten = f'Sheet "{mask_name(ws.title)}"'
            yield Row('text', ws.title, 0, [Cell(ws.title)], lambda k, ten=ten: f'Tên {ten[0].lower()}{ten[1:]}')
            ws.reset_dimensions()  # file do phần mềm khác xuất hay ghi sai vùng dữ liệu, tin vào đó sẽ sót
            for i, hang in enumerate(ws.iter_rows(), 1):
                o = [(j, s) for j, c in enumerate(hang, 1) if c.value is not None and (s := _chu(c)).strip()]
                if o:
                    yield Row('grid', ws.title, i, [Cell(s, j, j + 1) for j, s in o],
                              lambda k, i=i, o=o, ten=ten: f'{ten}, ô {get_column_letter(o[k][0])}{i}')
            for noi, s in _ngoai_luoi(z, ws._worksheet_path):
                if s.strip():
                    yield Row('text', noi, 0, [Cell(s)], lambda k, noi=noi, ten=ten: f'{ten}, {noi}')
        yield from anh.trong_goi(z, info)
