"""Đọc lớp chữ của PDF. Ghép ký tự thành dòng và ô theo tọa độ, để biết số nằm dưới tiêu đề cột nào."""
import functools
import math

import pypdfium2 as pdfium
import pypdfium2.raw as c

from ..config import MAX_IMAGES
from ..text import plain
from . import Cell, Row, Skip, anh

IT_CHU = 50  # trang bị ảnh phủ mà có ít ký tự hơn mức này (như dòng "Scanned by...") là trang scan
_plain = functools.lru_cache(4096)(plain)


def _ky_tu(tp):
    """([(hướng, trái, phải, đáy, cao, chữ)], số ký tự hỏng). Tọa độ đã xoay cho chữ nằm ngang."""
    o, ra, hong = c.FS_RECTF(), [], 0
    for i in range(tp.count_chars()):
        u = c.FPDFText_GetUnicode(tp, i)
        if u <= 32 or u == 0xA0:
            continue  # khoảng trắng suy ra từ tọa độ
        c.FPDFText_GetLooseCharBox(tp, i, o)
        q = round(c.FPDFText_GetCharAngle(tp, i) / (math.pi / 2)) % 4
        trai, day, phai, tren = ((o.left, o.bottom, o.right, o.top), (-o.top, o.left, -o.bottom, o.right),
                                 (-o.right, -o.top, -o.left, -o.bottom), (o.bottom, -o.right, o.top, -o.left))[q]
        hong += 0xE000 <= u <= 0xF8FF or u >= 0xFFFD or c.FPDFText_HasUnicodeMapError(tp, i) == 1
        ra.append((q, trai, phai, day, tren - day or 1, _plain(chr(u) if u < 0xFFFD else '?')))
    return ra, hong


def _dong(chars):
    """Gom ký tự thành dòng theo đáy chữ, từ trên xuống dưới, trái sang phải."""
    dong = []
    for ch in sorted(chars, key=lambda k: (k[0], -k[3])):
        d = next((d for d in dong[-3:] if d[0][0] == ch[0] and abs(d[0][3] - ch[3]) < 0.35 * min(d[0][4], ch[4])), None)
        d.append(ch) if d else dong.append([ch])
    return [sorted(d, key=lambda k: k[1]) for d in dong]


def _o(dong):
    """Tách một dòng thành ô ở những khoảng trống rộng hơn chiều cao chữ."""
    ra, chu, xs, truoc = [], '', [], None
    for _, trai, phai, _, cao, s in dong:
        ho = trai - truoc if xs else 0
        if ho > cao:
            ra.append(Cell(chu, xs[0][0], xs[-1][1], xs))
            chu, xs = '', []
        elif ho > 0.15 * cao:
            chu += ' '
            xs.append((truoc, trai))
        chu += s
        xs += [(trai, phai)] * len(s)
        truoc = phai
    return ra + [Cell(chu, xs[0][0], xs[-1][1], xs)] if xs else ra


def _anh(page):
    """[(tỷ lệ diện tích trang bị che, (trái, đáy, phải, đỉnh))] của các ảnh trên trang."""
    w, h = page.get_size()
    canh, ra = max(w, h), []
    for o in page.get_objects(filter=(c.FPDF_PAGEOBJ_IMAGE,), max_depth=3):
        l, b, r, t = o.get_bounds()
        l, b, r, t = max(l, 0), max(b, 0), min(r, canh), min(t, canh)
        if r > l and t > b:
            ra.append(((r - l) * (t - b) / (w * h or 1), (l, b, r, t)))
    return ra


def _chup(page, khung=None):
    """Vẽ trang, hoặc một khung trên trang, thành ảnh khoảng 200 dpi."""
    im = page.render(scale=max(200 / 72, 2400 / max(page.get_size())) if max(page.get_size()) < 3000 else 1, grayscale=True).to_pil()
    if khung and not page.get_rotation():
        k, cao = im.width / page.get_width(), page.get_height()
        l, b, r, t = khung
        im = im.crop((int(l * k), int((cao - t) * k), int(r * k) + 1, int((cao - b) * k) + 1))
    return im


def _co_ghim_file(page):
    """File đính kèm bằng biểu tượng ghim giấy trên trang."""
    for i in range(c.FPDFPage_GetAnnotCount(page)):
        a = c.FPDFPage_GetAnnot(page, i)
        loai = c.FPDFAnnot_GetSubtype(a)
        c.FPDFPage_CloseAnnot(a)
        if loai == c.FPDF_ANNOT_FILEATTACHMENT:
            return True
    return False


def rows(data, info):
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError:
        raise Skip('password' if c.FPDF_GetLastError() == c.FPDF_ERR_PASSWORD else 'corrupt') from None
    pdf.init_forms()  # phải gọi trước khi mở trang thì mới đọc được giá trị đã điền trong form
    scan = hong = da_chup = 0
    co_trang_anh = False
    kem = pdf.count_attachments() or pdf.get_formtype() == c.FORMTYPE_XFA_FULL  # biểu mẫu XFA chỉ hiện nội dung trong Acrobat
    for so in range(len(pdf)):
        page = pdf[so]
        kem = kem or _co_ghim_file(page)
        if c.FPDFPage_GetAnnotCount(page) > 0:  # ô form và chú thích nằm ngoài lớp chữ, gộp vào trang (chỉ trong bộ nhớ)
            c.FPDFPage_Flatten(page, c.FLAT_NORMALDISPLAY)
            page.close()
            page = pdf[so]
        tp = page.get_textpage()
        chars, la = _ky_tu(tp)
        cac_anh = _anh(page)
        if len(chars) < IT_CHU and sum(p for p, _ in cac_anh) > 0.4 or not chars and c.FPDFPage_CountObjects(page) > 0:
            chup = [None]  # trang scan: đọc cả trang
        else:  # trang có chữ: chỉ đọc ảnh đủ lớn và chưa có lớp chữ nằm đè lên
            chup = [k for p, k in cac_anh if p > 0.03 and sum(k[0] < (x[1] + x[2]) / 2 < k[2] and k[1] < x[3] < k[3] for x in chars if x[0] == 0) < 20]
        moc = so * 10_000
        for khung in chup:
            da_chup += 1
            co_san = info.get('anh_doc', 0)
            if da_chup <= MAX_IMAGES:
                yield from anh.dong(_chup(page, khung), info, 0, moc + 5_000, f'Trang {so + 1} (ảnh)', 0 if khung else len(chars))
                moc += 200
            elif khung:
                info['images'] = info.get('images', 0) + 1
            if not khung:
                if info.get('anh_doc', 0) > co_san:
                    co_trang_anh = True
                    chars, la = [], 0  # vài chữ có sẵn đã nằm trong ảnh, không tính hai lần
                else:
                    scan += 1
        hong += la > 0.3 * len(chars)
        for i, d in enumerate(_dong(chars), 1):
            o = _o(d)
            yield Row('layout' if len(o) > 1 else 'text', 0, so * 10_000 + i, o, lambda k, so=so, i=i: f'Trang {so + 1}, dòng {i}')
        tp.close()
        page.close()
    if not len(pdf):
        raise Skip('corrupt')
    if scan == len(pdf):
        raise Skip('scan')
    if scan or hong or kem or co_trang_anh:
        info['partial'] = 'scan_pages' if scan else 'garbled' if hong else 'embedded' if kem else 'ocr'
