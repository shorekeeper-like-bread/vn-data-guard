"""Đọc và nhận diện một file. Đây là nơi duy nhất giá trị gốc tồn tại; ra khỏi hàm này chỉ còn bản đã che."""
import _winapi
import ctypes
import json
import msvcrt
import os
import re
import sys
import time
from pathlib import PurePath

from .config import FILE_SECONDS, MAX_FILE, MAX_PLACES
from .detectors import ALL, BY_KIND, CHU, detect
from .keys import fingerprint
from .masking import name_text
from .readers import Skip, anh, csdl, docx, pdf, plain, xlsx
from .tables import Columns, CotChu, Text
from .text import plain as norm

READERS = {'.docx': docx.rows, '.xlsx': xlsx.rows, '.pdf': pdf.rows, '.txt': plain.txt_rows, '.csv': plain.csv_rows,
           '.jpg': anh.rows, '.jpeg': anh.rows, '.png': anh.rows, '.db': csdl.sqlite_rows, '.sqlite': csdl.sqlite_rows, '.sqlite3': csdl.sqlite_rows, '.db3': csdl.sqlite_rows}
_UNG_VIEN = re.compile(r'@|(?:\d[^\w\n]{0,3}){6}')  # ô không khớp mẫu này thì chắc chắn không có gì để tìm


_CO_CHU = re.compile(r'[^\W\d_][\W_]+[^\W\d_]')  # tên và địa chỉ cần ít nhất hai chữ
_CO_NHAN = re.compile(r'[^:]{1,40}:')  # "Địa chỉ: ..." là dòng mới, không phải phần nối của dòng trên
_NGAT_SO = re.compile(r'\d[ .)-]{0,2}$')


_NGAY = re.compile(r'(?<![\d.])(?:(?:(?:0?[1-9]|[12]\d|3[01])[/.-])?(?:0?[1-9]|1[0-2])[/.-](?:19|20)\d\d|(?:19|20)\d\d-[01]\d-[0-3]\d)(?:[ T]+\d\d?:\d\d(?::\d\d)?)?(?![\d.])')


def find_all(rows):
    """(Hit, vị trí) của mọi phát hiện trong các Row do reader trả về.

    Hit nối hai dòng thuộc về ô cuối của dòng trên; end dài hơn ô đó, phần dư trừ 1 là phần nằm ở ô đầu của dòng dưới.
    """
    cot, truoc, truoc_i, truoc_noi = {}, '', None, ''
    rong, cuoi, doi = 0, None, []  # cho tên và địa chỉ bị ngắt dòng: mép phải của văn bản, ô cuối của dòng trước, các phát hiện chờ xác nhận
    for row in rows:
        if not row.cells:  # dòng chỉ có ký tự ẩn hoặc dấu ngăn cột
            continue
        cols, chu = cot.setdefault(row.group, (Columns(), CotChu()))
        chu.them(row)
        co = [k for k, c in enumerate(row.cells) if _UNG_VIEN.search(c.text) and _UNG_VIEN.search(_NGAY.sub('', c.text))]
        lien = row.mode != 'grid' and truoc_i is not None and row.i == truoc_i + 1
        if lien and _NGAT_SO.search(truoc) and row.cells[0].text[0].isdigit():  # số viết tách nhóm bị ngắt sang dòng sau
            dau = truoc[-60:]
            for h in detect(Text(f'{dau} {row.cells[0].text[:30]}')):
                if h.start < len(dau) < h.end:
                    yield h._replace(start=h.start + len(truoc) - len(dau), end=h.end + len(truoc) - len(dau)), truoc_noi
        noi_dong = 0
        if lien and cuoi and cuoi.xs and cuoi.x1 >= max(250, 0.9 * rong) and row.mode == 'text' and not _CO_NHAN.match(row.cells[0].text):  # dòng trước kéo tới mép phải nên có thể còn nối xuống
            goc, moi = norm(cuoi.text), norm(row.cells[0].text)
            cat = max(0, len(goc) - 200)
            dau = goc[cat:]
            for h in detect(Text(f'{dau}\v{moi[:200]}'), CHU):
                if h.start < len(dau) < h.end - 1:
                    doi = [(d, n) for d, n in doi if d.end <= h.start + cat]
                    noi_dong = h.end - len(dau) - 1
                    yield h._replace(start=h.start + cat, end=h.end + cat), truoc_noi
        yield from doi
        doi = []
        if co:
            cols.data(row)
        else:
            cols.feed(row)
        for k, c in enumerate(row.cells):
            if k in co or _CO_CHU.search(c.text) or chu.at(c.x0, c.x1, row.mode) == 'ho':
                for h in detect(Text(c.text, row, k, cols, truoc if lien else '', chu), ALL if k in co else CHU):
                    if k or h.start >= noi_dong:
                        if h.kind in ('name', 'address') and row.mode != 'grid' and k == len(row.cells) - 1:
                            doi.append((h, row.place(k)))
                        else:
                            yield h, row.place(k)
        if row.mode == 'grid':
            truoc_i = cuoi = None
        else:
            cuoi = row.cells[-1]
            rong = max(rong, cuoi.x1)
            truoc, truoc_i, truoc_noi = norm(row.cells[-1].text).lower(), row.i, row.place(len(row.cells) - 1)
    yield from doi


def _doc(path):
    """Mở chỉ đọc và cho phép chương trình khác vẫn đọc, ghi, đổi tên file trong lúc này."""
    chi_doc, chia_se_het, da_co_san = 0x80000000, 7, 3
    h = _winapi.CreateFile(path, chi_doc, chia_se_het, 0, da_co_san, 0, 0)  # khác open(): cho biết mã lỗi Windows
    with open(msvcrt.open_osfhandle(h, os.O_RDONLY | os.O_BINARY), 'rb') as f:
        return f.read(MAX_FILE + 1)


def _con_han(rows, het_gio, info):
    for r in rows:
        if time.monotonic() > het_gio + info.get('giay_anh', 0):  # đọc ảnh có giới hạn riêng
            raise Skip('timeout')
        yield r


def _rows_file(path, info):
    duoi = PurePath(path).suffix.lower()
    if duoi not in READERS:
        raise Skip('unsupported')
    data = _doc(path)
    if len(data) > MAX_FILE:
        raise Skip('too_big')
    info['wal'] = os.path.exists(path + '-wal') and os.path.getsize(path + '-wal') > 0  # SQLite đang mở: phần mới ghi còn nằm ở file này
    return READERS[duoi](data, info)


def analyze(path, rel, key, seconds=None, skip='', nhip=None):
    """Kết quả đã che của một file, hoặc của một bảng khi path là (cấu hình kết nối, bảng) của readers.csdl.

    rel: đường dẫn tương đối, dùng để xét tên file. skip: lý do đã biết trước là không đọc nội dung.
    nhip: gọi sau mỗi ảnh đọc xong, để tiến trình chính biết file dài chứ không treo.
    """
    ket = {'status': 'ok', 'reason': '', 'findings': [], 'counts': {}, 'images': 0}
    info, khac, het_gio = {'nhip': nhip}, {}, time.monotonic() + (seconds or 1e9)

    def ghi(h, place):
        if anh.tu_anh(place):
            h = h._replace(confidence=min(h.confidence, 79), why=f'{h.why}, đọc từ ảnh nên có thể sai vài chữ')
        n = ket['counts'][h.kind] = ket['counts'].get(h.kind, 0) + 1
        vk, da_co = fingerprint(key, h.value), khac.setdefault(h.kind, set())
        # quá giới hạn thì vẫn giữ giá trị mới cho đủ 100 giá trị khác nhau, mức mà điểm rủi ro không tăng thêm nữa
        if n <= MAX_PLACES or len(da_co) < 100 and vk not in da_co:
            ket['findings'].append({'kind': h.kind, 'value_key': vk, 'place': place, 'masked': BY_KIND[h.kind].mask(h.value), 'confidence': h.confidence, 'why': h.why})
        da_co.add(vk)

    ten, la_bang = PurePath(rel), not isinstance(path, str)
    for phan, noi in [(rel, 'Tên bảng')] if la_bang else [(p, 'Tên thư mục') for p in ten.parts[:-1]] + [(ten.stem, 'Tên file')]:
        for h in detect(name_text(phan)):
            ghi(h, noi)
    truoc = len(ket['findings'])
    try:
        if skip:
            raise Skip(skip)
        for h, noi in find_all(_con_han(csdl.rows(*path, info) if la_bang else _rows_file(path, info), het_gio, info)):
            if noi != csdl.TEN_COT:
                ghi(h, noi)
        ket['reason'] = info.get('partial', '')
        ket['status'] = 'partial' if ket['reason'] else 'ok'
    except Skip as e:
        ket['reason'] = 'db_limit' if la_bang and e.code == 'timeout' else e.code
        ket['status'] = 'partial' if len(ket['findings']) > truoc or ket['reason'] == 'db_limit' else 'skipped'
    except FileNotFoundError:
        ket.update(status='skipped', reason='gone')
    except PermissionError as e:
        ket.update(status='skipped', reason='locked' if e.winerror in (32, 33) else 'denied')
    except MemoryError:
        ket.update(status='skipped', reason='too_big')
    except Exception as e:  # thư viện đọc file ném đủ loại lỗi với file hỏng; thông báo lỗi có thể chứa nội dung nên chỉ giữ tên lớp
        ket.update(status='skipped', reason='corrupt', error=type(e).__name__)
    ket['images'] = info.get('images', 0)
    return ket


def serve(conn, key):
    """Vòng lặp của tiến trình con: nhận (đường dẫn, tên, lý do bỏ qua), trả kết quả đã che dạng JSON. Không có tên: liệt kê các bảng của một database."""
    ctypes.windll.kernel32.SetErrorMode(0x8003)  # có sập cũng không để Windows gửi báo cáo lỗi kèm nội dung bộ nhớ
    sys.stdout = sys.stderr = open(os.devnull, 'w')
    while True:
        try:
            path, rel, skip = conn.recv()
        except (EOFError, KeyboardInterrupt):
            return
        ket = analyze(path, rel, key, FILE_SECONDS, skip, lambda: conn.send_bytes(b'')) if rel else csdl.liet_ke(path)
        conn.send_bytes(json.dumps(ket).encode())
