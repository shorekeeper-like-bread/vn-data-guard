"""Đọc .docx thẳng từ XML, vì python-docx bỏ qua hộp văn bản, content control và chú thích."""
import posixpath
import re
import xml.etree.ElementTree as ET

from ..config import MAX_WORD_XML
from . import Cell, Row, Skip, anh, name, open_zip

PHAN_PHU = {'header': 'Đầu trang', 'footer': 'Chân trang', 'footnotes': 'Chú thích cuối trang',
            'endnotes': 'Chú thích cuối tài liệu', 'comments': 'Bình luận'}
VO_BOC = {'sdt', 'sdtContent', 'customXml', 'smartTag', 'ins', 'moveTo', 'footnote', 'endnote', 'comment'}


def attr(el, ten):
    return next((v for k, v in el.items() if name(k) == ten), None)


def rels(z, part):
    """{id: (loại, đích)} của một phần trong gói Office."""
    d, f = posixpath.split(part)
    p = posixpath.join(d, '_rels', f + '.rels')
    if p not in z.NameToInfo:
        return {}
    ra = {}
    for r in ET.fromstring(z.read(p)):
        dich = r.get('Target', '')
        if r.get('TargetMode') != 'External':
            dich = dich.lstrip('/') if dich.startswith('/') else posixpath.normpath(posixpath.join(d, dich))
        ra[r.get('Id')] = (r.get('Type', '').rpartition('/')[2], dich)
    return ra


def con(el, *can):
    """Phần tử con có tên trong can, nhìn xuyên qua các lớp vỏ như content control."""
    for c in el:
        t = name(c.tag)
        if t in can:
            yield t, c
        elif t in VO_BOC:
            yield from con(c, *can)


class _Doc:
    def __init__(self, links):
        self.links, self.para, self.table, self.page = links, 0, 0, 1

    def text(self, p):
        """Chữ của một đoạn và các hộp văn bản neo trong nó."""
        out, an, hop = [], [], []

        def di(el):
            for c in el:
                t = name(c.tag)
                if t == 't':
                    out.append(c.text or '')
                elif t == 'delText':  # chữ đã xóa nhưng còn trong lịch sử sửa đổi: vẫn lộ khi gửi file
                    an.append(c.text or '')
                elif t == 'tab':
                    out.append(' ')
                elif t in ('br', 'cr'):
                    out.append('\n')
                    self.page += attr(c, 'type') == 'page'
                elif t == 'lastRenderedPageBreak':
                    self.page += 1
                elif t == 'noBreakHyphen':
                    out.append('-')
                elif t == 'txbxContent':
                    hop.append(c)
                elif t == 'instrText':
                    an.extend(re.findall(r'(?:mailto|tel):([^"?\s]+)', c.text or ''))
                elif t not in ('pPr', 'rPr', 'moveFrom', 'Fallback'):  # Fallback chép lại nội dung của Choice cho Word cũ
                    di(c)
                    if t == 'hyperlink':
                        an.extend(re.findall(r'^(?:mailto|tel):([^?]+)', self.links.get(attr(c, 'id'), ('', ''))[1]))
        di(p)
        s = ''.join(out)
        them = [x for x in an if x.strip() and x not in s]
        return '\n'.join([s, ' '.join(them)] if them else [s]), hop

    def rows(self, t, el, noi=None):
        """noi=None: đang ở thân tài liệu, tự đánh số đoạn và bảng."""
        if t == 'p':
            s, hop = self.text(el)
            self.para += noi is None
            noi_nay = noi or f'Đoạn {self.para}' + (f' (khoảng trang {self.page})' if self.page > 1 else '')
            if s.strip():
                yield Row('text', noi or 0, self.para, [Cell(s)], lambda k: noi_nay)
            for h in hop:
                for t2, e in con(h, 'p', 'tbl'):
                    yield from self.rows(t2, e, 'Hộp văn bản')
            return
        self.table += noi is None
        nhom, bang = object(), self.table
        for i, (_, tr) in enumerate(con(el, 'tr'), 1):
            cells, noi_o, x = [], [], 0
            for j, (_, tc) in enumerate(con(tr, 'tc'), 1):
                cho = noi or f'Bảng {bang}, hàng {i}, cột {j}'
                chu = []
                for t2, e in con(tc, 'p', 'tbl'):
                    if t2 == 'p':
                        s, hop = self.text(e)
                        chu.append(s)
                        for h in hop:
                            for t3, e3 in con(h, 'p', 'tbl'):
                                yield from self.rows(t3, e3, 'Hộp văn bản')
                    else:
                        yield from self.rows('tbl', e, cho)
                rong = next((int(attr(g, 'val') or 1) for pr in tc if name(pr.tag) == 'tcPr' for g in pr if name(g.tag) == 'gridSpan'), 1)
                if (s := '\n'.join(chu)).strip():
                    cells.append(Cell(s, x, x + rong))
                    noi_o.append(cho)
                x += rong
            if cells:
                yield Row('grid', nhom, i, cells, noi_o.__getitem__)


def _khoi(f):
    """Đọc dần từng khối của thân tài liệu rồi bỏ đi, để file dài không chiếm hết bộ nhớ."""
    sau = 0
    for ev, el in ET.iterparse(f, ('start', 'end')):
        if not sau and name(el.tag) != 'document':
            raise Skip('corrupt')  # file Office loại khác đổi đuôi
        sau += 1 if ev == 'start' else -1
        if ev == 'end' and sau == 2:
            yield el
            el.clear()


def rows(data, info):
    with open_zip(data) as z:
        chinh = next((d for loai, d in rels(z, '').values() if loai == 'officeDocument'), None)
        if chinh not in z.NameToInfo:
            raise Skip('corrupt')
        if sum(i.file_size for i in z.infolist() if i.filename.endswith('.xml')) > MAX_WORD_XML:
            raise Skip('unzip_limit')
        if any('/embeddings/' in n or '/afchunk' in n.lower() for n in z.namelist()):  # biểu đồ dán từ Excel cũng mang theo cả file gốc
            info['partial'] = 'embedded'
        d = _Doc(rels(z, chinh))
        with z.open(chinh) as f:
            for el in _khoi(f):
                for t, e in con([el], 'p', 'tbl'):
                    yield from d.rows(t, e)
        thay = set()  # Word chép cùng một đầu trang cho nhiều section
        for part in z.namelist():
            m = re.fullmatch(re.escape(posixpath.dirname(chinh)) + r'/([a-z]+)\d*\.xml', part)
            if not m or m[1] not in PHAN_PHU:
                continue
            d.links = rels(z, part)
            for t, e in con(ET.fromstring(z.read(part)), 'p', 'tbl'):
                for r in d.rows(t, e, PHAN_PHU[m[1]]):
                    khoa = (m[1], tuple(c.text for c in r.cells))
                    if khoa not in thay:
                        thay.add(khoa)
                        yield r
        yield from anh.trong_goi(z, info)
