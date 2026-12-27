"""Tạo bộ tài liệu giả có seed cố định, kèm đáp án. Mọi tên, số, công ty đều bịa.

    python testdata/generate.py --seed 2026 --out testdata/out/dev
    python testdata/generate.py --seed 913 --final --out testdata/out/final
    python testdata/generate.py --seed 2026 --scan sach --out testdata/out/scan-sach
    python testdata/generate.py --seed 2026 --scan mo --out testdata/out/scan-mo
    python testdata/generate.py --seed 2026 --db --out testdata/out/db

Đáp án (answers.json) nằm ngoài thư mục được quét (files/). Đáp án suy ra từ chính
dữ liệu được ghi vào file, không gọi bất cứ hàm nào của phần nhận diện.
--final bật thêm các cách đặt tiêu đề, câu chữ, tên người và kiểu địa chỉ không có trong bộ dev.

Tên người và địa chỉ có thêm "nhan": true khi đứng ngay sau nhãn ("Họ tên:", "ông", "Địa chỉ:") hoặc dưới
tiêu đề cột nói rõ; false khi nằm giữa câu, không có gì báo trước. Trong mẫu câu, {n~} là không có nhãn.

--scan tạo bộ riêng gồm toàn ảnh: PDF scan, .jpg, .png và ảnh chèn trong Word, Excel. "sach" như máy scan văn phòng
200 đến 300 dpi, lệch dưới 0,6 độ. "mo" như ảnh chụp điện thoại: nhòe, lệch tới 2 độ, sáng không đều, nén mạnh.

--db tạo bộ riêng gồm các database SQLite. Kiểu cột ghi như trên máy chủ thật (NVARCHAR, BIGINT, DECIMAL) để
tests/may_chu.py chép nguyên sang SQL Server, MySQL và PostgreSQL.
"""
import argparse
import csv
import io
import json
import random
import re
import shutil
import sqlite3
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

import docx
import msoffcrypto.format.ooxml as ooxml
import openpyxl
import pypdfium2 as pdfium
from docx.oxml import parse_xml
from openpyxl.comments import Comment
from openpyxl.styles import Font
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONT_FILE = Path(__file__).parent.parent / 'vndataguard' / 'fonts' / 'BeVietnamPro-Regular.ttf'
pdfmetrics.registerFont(TTFont('VN', str(FONT_FILE)))

# ---------------------------------------------------------------- nguyên liệu bịa

HO = 'Nguyễn Trần Lê Phạm Hoàng Huỳnh Phan Vũ Võ Đặng Bùi Đỗ Hồ Ngô Dương Lý'.split()
DEM = 'Văn Thị Hữu Đức Minh Thanh Ngọc Quốc Gia Kim Anh Thùy Xuân Bảo'.split()
TEN = ('An Bình Châu Dũng Đạt Giang Hà Hải Hạnh Hiếu Hoa Hùng Hương Khánh Lan Linh Long Mai Nam Nga '
       'Nhung Oanh Phong Phúc Quân Quỳnh Sơn Tâm Thảo Thịnh Trang Tuấn Uyên Vinh Vy Yến').split()
HO_MOI = 'Trịnh Đinh Mai Lương Đoàn Tô Cao Chu Tạ Hà Lâm Quách Triệu Phùng Nông Trương'.split()
DEM_MOI = 'Hoài Tuấn Diệu Như Trọng Công Phương Khánh Bích Cẩm Hải Đình Mạnh Tấn'.split()
TEN_MOI = 'Khuê Diệp Nguyệt Vân Hậu Luân Toàn Nghĩa Khoa Kiệt Thư Trâm Nhi Ngân Quyên Lộc Tiến Thương Hòa Chiến Loan Tú Thắng Cường'.split()
DUONG = ['Lê Lợi', 'Trần Hưng Đạo', 'Nguyễn Trãi', 'Hai Bà Trưng', 'Quang Trung', 'Phan Chu Trinh']
DUONG_MOI = ['Nguyễn Văn Cừ', 'Cách Mạng Tháng Tám', 'Lý Thường Kiệt', 'Tôn Đức Thắng', 'Lạc Long Quân', 'Điện Biên Phủ', '30 Tháng 4', 'Số 7']
PHUONG = ['Bến Nghé', 'Hòa Khánh', 'Tân Phú', 'An Bình', 'Lê Lợi', 'Minh Khai', '5', '12']
XA = ['Tân Thành', 'Vĩnh Lộc', 'Đông Sơn', 'Hòa Phước', 'Nghĩa Trung', 'Phú Mỹ']
HUYEN = ['Quốc Oai', 'Bình Chánh', 'Hòa Vang', 'Thủy Nguyên', 'Đức Trọng']
QUAN = ['1', '3', 'Bình Thạnh', 'Cầu Giấy', 'Ninh Kiều', 'Hải Châu']
TINH = [('001', 'Hà Nội'), ('079', 'TP. Hồ Chí Minh'), ('048', 'Đà Nẵng'), ('031', 'Hải Phòng'), ('092', 'Cần Thơ'),
        ('038', 'Thanh Hóa'), ('040', 'Nghệ An'), ('074', 'Bình Dương'), ('075', 'Đồng Nai'), ('036', 'Nam Định'),
        ('052', 'Bình Định'), ('066', 'Đắk Lắk'), ('002', 'Hà Giang'), ('096', 'Cà Mau'), ('046', 'Huế')]
DAU_SO = '032 033 034 035 036 037 038 039 052 056 058 059 070 076 077 078 079 081 082 083 084 085 086 088 089 090 091 093 094 096 097 098'.split()
MA_VUNG = [('24', 8), ('28', 8), ('225', 7), ('236', 7), ('292', 7), ('251', 7), ('274', 7)]
CONG_TY = ['An Phát Minh Họa', 'Sao Mai Giả Định', 'Đông Hải Ví Dụ', 'Tân Việt Mẫu', 'Hòa Bình Thử Nghiệm']
NGAN_HANG = {  # tên -> cách sinh số tài khoản, độ dài khác nhau giữa các ngân hàng
    'Vietcombank': lambda r: f'00{r.randrange(10**11):011d}', 'Techcombank': lambda r: f'1903{r.randrange(10**10):010d}',
    'BIDV': lambda r: f'{r.randrange(100, 999)}10000{r.randrange(10**6):06d}', 'VietinBank': lambda r: f'10{r.randrange(10**10):010d}',
    'Agribank': lambda r: f'{r.randrange(1000, 9999)}205{r.randrange(10**6):06d}', 'ACB': lambda r: f'{r.randrange(10**7, 10**8)}',
    'MB Bank': lambda r: f'{r.randrange(10**8, 10**9)}', 'Sacombank': lambda r: f'0600{r.randrange(10**8):08d}',
}

# (dùng ở cả hai bộ, chỉ dùng ở bộ --final)
TIEU_DE = {
    'cccd': (['Số CCCD', 'CCCD', 'Số căn cước công dân', 'CMND/CCCD', 'Căn cước', 'Số định danh cá nhân'],
             ['Số CC/CCCD', 'Mã định danh', 'Giấy tờ tùy thân', 'Citizen ID', 'Số thẻ căn cước']),
    'phone': (['SĐT', 'Số điện thoại', 'Điện thoại', 'ĐT', 'Di động', 'Phone'],
              ['ĐTDĐ', 'Số ĐT liên hệ', 'Mobile', 'Tel', 'Số Zalo', 'Điện thoại liên lạc']),
    'bank': (['STK', 'Số tài khoản', 'Số TK', 'Số TK ngân hàng', 'Tài khoản ngân hàng'],
             ['TK nhận lương', 'Account No.', 'Số tài khoản thụ hưởng', 'TKNH', 'Bank account']),
    'tax': (['MST', 'Mã số thuế', 'MST cá nhân', 'Mã số thuế TNCN'], ['Mã số doanh nghiệp', 'MSDN', 'Tax code', 'MST/Tax ID']),
    'email': (['Email', 'E-mail', 'Thư điện tử'], ['Địa chỉ email', 'Email liên hệ', 'Mail']),
    'bankname': (['Ngân hàng', 'Tên ngân hàng'], ['Ngân hàng thụ hưởng', 'Bank']),
    'name': (['Họ và tên', 'Họ tên', 'Tên khách hàng'], ['Khách hàng', 'Tên nhân viên', 'Full name']),
    'address': (['Địa chỉ', 'Địa chỉ liên hệ', 'Nơi ở'], ['Địa chỉ thường trú', 'Nơi cư trú', 'Address', 'HKTT', 'Địa chỉ nhà']),
    'receiver': (['Người nhận', 'Tên người nhận'], ['Người liên hệ', 'Họ tên người nhận', 'Người đại diện']),
    'order': (['Mã đơn hàng', 'Mã đơn'], ['Order ID', 'Số đơn hàng']),
    'ship': (['Mã vận đơn', 'Vận đơn'], ['Tracking No.', 'Mã bưu gửi']),
    'invoice': (['Số hóa đơn', 'Hóa đơn số'], ['Invoice No.', 'Số chứng từ']),
    'money': (['Số tiền', 'Thành tiền', 'Tổng tiền (VND)'], ['Doanh thu', 'Giá trị đơn hàng', 'Amount']),
}


def bo_dau(s):
    s = unicodedata.normalize('NFD', s.replace('đ', 'd').replace('Đ', 'D'))
    return ''.join(c for c in s if not unicodedata.combining(c))


def chuan(s):
    """Dạng để so tên và địa chỉ: không dấu, chữ thường, bỏ dấu câu."""
    return re.sub(r'[\W_]+', ' ', bo_dau(s).lower()).strip()


class Ten(str):
    LOAI = 'name'


class DiaChi(str):
    LOAI = 'address'


def dap_an(x, nhan=True):
    return x.truth if isinstance(x, V) else [(x.LOAI, chuan(x), nhan)] if isinstance(x, (Ten, DiaChi)) else []


def mst_hop_le(chin_so):
    """Trả về MST 10 số, hoặc None nếu không có chữ số kiểm tra hợp lệ."""
    k = 10 - sum(w * int(d) for w, d in zip((31, 29, 23, 19, 17, 13, 7, 5, 3), chin_so)) % 11
    return None if k == 10 else chin_so + str(k)


class V:
    """Một giá trị ghi vào tài liệu: chữ hiện ra, và các phát hiện đúng (loại, giá trị chuẩn hóa)."""

    def __init__(self, show, *truth, raw=None):
        self.show, self.truth, self.raw = str(show), list(truth) + dap_an(show), raw

    def map(self, fn):
        return V(fn(self.show), *self.truth, raw=self.raw)


def T(mau, **kw):
    """Ghép nhiều V vào một câu, giữ nguyên đáp án của từng phần."""
    truth = [t for k, v in kw.items() for dau in ('', '~') if '{' + k + dau + '}' in mau for t in dap_an(v, not dau)]
    return V(mau.replace('~}', '}').format(**{k: v.show if isinstance(v, V) else v for k, v in kw.items()}), *truth)


# ---------------------------------------------------------------- sinh dữ liệu

class Kho:
    def __init__(self, seed, final):
        self.r, self.final = random.Random(seed), final

    def head(self, key):
        dev, moi = TIEU_DE[key]
        return self.r.choice(moi if self.final and self.r.random() < 0.6 else dev)

    def name(self):
        r = self.r
        moi = self.final and r.random() < 0.5
        ho, dem, ten = r.choice(HO_MOI if moi else HO), r.choice(DEM_MOI if moi else DEM), r.choice(TEN_MOI if moi else TEN)
        so_chu = r.random()
        if so_chu < 0.08:
            return Ten(f'{ho} {ten}')
        return Ten(f'{ho} {dem} {r.choice(TEN)} {ten}' if so_chu > 0.85 else f'{ho} {dem} {ten}')

    def day(self, y1=2015, y2=2026):
        return (date(y1, 1, 1) + timedelta(days=self.r.randrange((y2 - y1) * 365))).strftime('%d/%m/%Y')

    def cccd(self, abroad=0.0):
        r = self.r
        ma = str(r.randint(101, 295)) if r.random() < abroad else r.choice(TINH)[0]
        nam = r.randint(1958, 2007)
        so = f'{ma}{(0 if nam < 2000 else 2) + r.randrange(2)}{nam % 100:02d}{r.randrange(10**6):06d}'
        return V(so, ('cccd', so))

    def phone(self, style=None):
        r = self.r
        so = r.choice(DAU_SO) + f'{r.randrange(10**7):07d}'
        a, b, c = so[:4], so[4:7], so[7:]
        kieu = [so, so, so, f'{a} {b} {c}', f'{a}.{b}.{c}', f'{a}-{b}-{c}', f'{so[:3]} {so[3:6]} {so[6:]}', f'+84{so[1:]}',
                f'+84 {so[1:4]} {b} {c}', f'84{so[1:]}', f'(+84) {so[1:4]} {b} {c}', f'({so[:3]}) {so[3:6]} {so[6:]}']
        return V(so if style == 'plain' else r.choice(kieu), ('phone', so))

    def landline(self):
        r = self.r
        vung, n = r.choice(MA_VUNG)
        tb = str(r.randint(2, 9)) + ''.join(str(r.randrange(10)) for _ in range(n - 1))
        so = f'0{vung}{tb}'
        return V(r.choice([f'0{vung} {tb[:-4]} {tb[-4:]}', f'(0{vung}) {tb[:-4]} {tb[-4:]}', f'0{vung}.{tb}', f'0{vung}-{tb}', so]), ('phone', so))

    def email(self, name=None):
        r = self.r
        p = bo_dau(name or self.name()).lower().split()
        local = r.choice([f'{p[-1]}.{p[0]}', f'{p[0][0]}{p[1][0]}{p[-1]}{r.randint(1, 99)}', f'{p[-1]}{p[0]}_{r.randint(80, 99)}', f'{p[-1]}-{p[0]}'])
        dia_chi = f'{local}@{r.choice(["example.com", "example.net", "mail.example.org", "congty-vidu.example"])}'
        return V(dia_chi if r.random() < 0.8 else dia_chi.capitalize(), ('email', dia_chi))

    def bank(self):
        ten = self.r.choice(list(NGAN_HANG))
        so = NGAN_HANG[ten](self.r)
        return V(so, ('bank', so)), ten

    def tax(self, personal=False, branch=None):
        r = self.r
        while not (so := mst_hop_le(('8' + str(r.randrange(10)) if personal else r.choice(['01', '03', '02', '04', '31', '36', '37'])) + f'{r.randrange(1, 10**7):07d}')):
            pass
        if branch if branch is not None else (not personal and r.random() < 0.15):
            duoi = f'{r.randint(1, 40):03d}'
            return V(f'{so}-{duoi}', ('tax', so + duoi))
        return V(so, ('tax', so))

    def person(self):
        ten = self.name()
        so_tk, nh = self.bank()
        cccd = self.cccd()
        return {'name': ten, 'cccd': cccd, 'phone': self.phone(), 'email': self.email(ten), 'bank': so_tk, 'bankname': nh,
                'tax': cccd if self.r.random() < 0.6 else self.tax(personal=True)}

    # --- bẫy: đúng dáng nhưng không phải dữ liệu cần tìm
    def order(self):
        r = self.r
        return V(r.choice([f'2026{r.randint(1, 12):02d}{r.randint(1, 28):02d}{r.randrange(10**4):04d}', f'{r.randrange(10**11, 10**12)}', self.cccd().show]))

    def ship(self):
        r = self.r
        return V(r.choice([f'SPXVN{r.randrange(10**11):011d}', f'8{r.randrange(10**11):011d}', self.cccd().show, f'GHN{r.randrange(10**9):09d}']))

    def invoice(self):
        return V(f'{self.r.randrange(1, 10**self.r.choice([5, 7, 8])):08d}')

    def money(self, lo=6, hi=11):
        n = self.r.randrange(10**lo, 10**self.r.randint(lo + 1, hi)) // 1000 * 1000
        return V(f'{n:,}'.replace(',', self.r.choice('.,')), raw=n)

    def company(self):
        return f'Công ty TNHH {self.r.choice(CONG_TY)}'

    def address(self, ngan=False):
        r = self.r
        n, duong, tinh = r.randint(1, 400), r.choice(DUONG_MOI if self.final and r.random() < 0.4 else DUONG), r.choice(TINH)[1]
        p, q, x, h = r.choice(PHUONG), r.choice(QUAN), r.choice(XA), r.choice(HUYEN)
        p = f'phường {p}'
        kieu = [f'{n} {duong}, {tinh}', f'Số {n} đường {duong}, {p}, {tinh}', f'{n}/{r.randint(1, 60)} {duong}, {p.replace("phường", "P.")}, {tinh}']
        if not ngan:
            kieu += [f'{n} {duong}, {p}, quận {q}, {tinh}', f'Thôn {r.randint(1, 9)}, xã {x}, huyện {h}, {tinh}', f'Tổ {r.randint(1, 30)}, khu phố {r.randint(1, 9)}, {p}, {tinh}',
                     f'Ấp {x}, xã {x}, {tinh}', f'Căn hộ {r.choice("ABC")}{r.randint(1, 30)}-{r.randint(1, 12):02d}, chung cư {x}, {n} {duong}, {tinh}']
            if self.final:
                kieu += [f'Ngõ {n} phố {duong}, {p}, {tinh}', f'SN {n}, xóm {r.randint(1, 9)}, xã {x}, {tinh}', f'{n} {bo_dau(duong)} Street, Ward {r.randint(1, 15)}, {bo_dau(tinh)}',
                         f'{r.randint(1, 60)}/{n}{r.choice("ABC")} hẻm {r.randint(1, 99)} {duong}, Q. {q}, {tinh}', f'Khu dân cư {x}, {p} - {tinh}']
        return DiaChi(r.choice(kieu))


# ---------------------------------------------------------------- ghi file

def cot(i):
    return openpyxl.utils.get_column_letter(i)


class Bo:
    """Thư mục đang tạo. Mỗi hàm ghi một loại file và tự ghi đáp án theo vị trí."""

    font, vua_trang = 'VN', False  # vua_trang: thu nhỏ chữ trong bảng cho vừa bề ngang giấy

    def __init__(self, out, seed, final):
        self.root, self.k, self.answers = Path(out) / 'files', Kho(seed, final), {}
        if self.root.exists():
            shutil.rmtree(self.root)
        self.root.mkdir(parents=True)

    def path(self, rel):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def done(self, rel, items=(), expect='ok', reason=''):
        assert rel not in self.answers, rel
        self.answers[rel] = {'expect': expect, 'reason': reason,
                             'findings': [{'kind': k, 'value': v, 'place': place} | ({'nhan': nhan[0]} if nhan else {}) for place, val in items for k, v, *nhan in val.truth]}

    def xlsx(self, rel, sheets, password=None):
        """sheets: [(tên, lưới, {'hidden': bool, 'notes': {(hàng, cột): V}, 'formats': {cột: định dạng}})]"""
        wb, items = openpyxl.Workbook(), []
        wb.remove(wb.active)
        for ten, luoi, opt in sheets:
            ws = wb.create_sheet(ten)
            ws.sheet_state = 'hidden' if opt.get('hidden') else 'visible'
            for i, hang in enumerate(luoi, 1):
                for j, v in enumerate(hang, 1):
                    if v is None:
                        continue
                    c = ws.cell(i, j, v.raw if v.raw is not None else v.show)
                    if v.raw is not None:
                        c.number_format = opt.get('formats', {}).get(j, '#,##0' if not v.truth else 'General')
                    items.append((f'Sheet "{ten}", ô {cot(j)}{i}', v))
            for (i, j), v in opt.get('notes', {}).items():
                ws.cell(i, j).comment = Comment(v.show, 'ke toan')
                items.append((f'Sheet "{ten}", ghi chú ô {cot(j)}{i}', v))
            ws['A1'].font = Font(bold=True)
        self._save(rel, wb.save, password)
        self.done(rel, *([], 'skipped', 'password') if password else (items,))

    def _save(self, rel, save, password):
        if not password:
            return save(self.path(rel))
        buf = io.BytesIO()
        save(buf)
        with open(self.path(rel), 'wb') as f:
            ooxml.OOXMLFile(buf).encrypt(password, f)

    def csv(self, rel, luoi, delimiter=',', encoding='utf-8-sig'):
        with open(self.path(rel), 'w', encoding=encoding, newline='', errors='strict') as f:
            csv.writer(f, delimiter=delimiter).writerows([v.show if v else '' for v in hang] for hang in luoi)
        self.done(rel, [(f'Dòng {i}, cột {j}', v) for i, hang in enumerate(luoi, 1) for j, v in enumerate(hang, 1) if v])

    def txt(self, rel, dong, encoding='utf-8'):
        self.path(rel).write_bytes('\r\n'.join(v.show for v in dong).encode(encoding))
        self.done(rel, [(f'Dòng {i}', v) for i, v in enumerate(dong, 1)])

    def docx(self, rel, khoi, header=None, footer=None, password=None):
        """khoi: V là một đoạn; list là bảng; ('box', V) là hộp văn bản; ('sdt', V) là content control."""
        d, items, n_doan, n_bang = docx.Document(), [], 0, 0
        for b in khoi:
            if isinstance(b, V):
                n_doan += 1
                p = d.add_paragraph()
                giua = len(b.show) // 2  # Word hay cắt một câu thành nhiều run, có khi giữa một con số
                p.add_run(b.show[:giua])
                p.add_run(b.show[giua:]).bold = True
                items.append((f'Đoạn {n_doan}', b))
            elif isinstance(b, list):
                n_bang += 1
                t = d.add_table(rows=len(b), cols=len(b[0]))
                for i, hang in enumerate(b):
                    for j, v in enumerate(hang):
                        if v:
                            t.cell(i, j).text = v.show
                            items.append((f'Bảng {n_bang}, hàng {i + 1}, cột {j + 1}', v))
            else:
                n_doan += 1
                self._khoi_dac_biet(d, *b)
                items.append(('Hộp văn bản' if b[0] == 'box' else f'Đoạn {n_doan}', b[1]))
        for v, noi, ten in ((header, d.sections[0].header, 'Đầu trang'), (footer, d.sections[0].footer, 'Chân trang')):
            if v:
                noi.paragraphs[0].text = v.show
                items.append((ten, v))
        self._save(rel, d.save, password)
        self.done(rel, *([], 'skipped', 'password') if password else (items,))

    @staticmethod
    def _khoi_dac_biet(d, loai, v):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        if loai == 'sdt':
            d.element.body.insert(-1, parse_xml(f'<w:sdt {ns}><w:sdtContent><w:p><w:r><w:t>{v.show}</w:t></w:r></w:p></w:sdtContent></w:sdt>'))
        else:  # Word ghi hộp văn bản hai lần: bản mới trong Choice, bản cũ trong Fallback
            hop = f'<w:txbxContent><w:p><w:r><w:t>{v.show}</w:t></w:r></w:p></w:txbxContent>'
            d.element.body.insert(-1, parse_xml(
                f'<w:p {ns} xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
                f'xmlns:v="urn:schemas-microsoft-com:vml"><w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wps:wsp><wps:txbx>{hop}</wps:txbx></wps:wsp></w:drawing></mc:Choice>'
                f'<mc:Fallback><w:pict><v:shape><v:textbox>{hop}</v:textbox></v:shape></w:pict></mc:Fallback></mc:AlternateContent></w:r></w:p>'))

    def pdf(self, rel, trang, password=None, expect='ok', reason=''):
        """trang: danh sách trang; mỗi trang gồm V (đoạn, tự xuống dòng), list (bảng) hoặc 'scan'."""
        c = canvas.Canvas(str(self.path(rel)), pagesize=A4, invariant=1, encrypt=StandardEncryption(password, canPrint=0) if password else None)
        items = []
        for so, khoi in enumerate(trang, 1):
            if khoi == 'scan':
                anh, dong = anh_scan(self.k)
                c.drawImage(ImageReader(anh), 0, 0, *A4)
                items += [(f'Trang {so} (ảnh)', v) for v in dong]
                c.showPage()
                continue
            y = 790
            for b in khoi:
                if isinstance(b, V):
                    c.setFont(self.font, 11)
                    for dong in simpleSplit(b.show, self.font, 11, 480):
                        c.drawString(56, y, dong)
                        y -= 17
                    y -= 4
                else:
                    y = self._bang_pdf(c, b, y, self.font, self.vua_trang)
                items += [(f'Trang {so}', v) for v in ([b] if isinstance(b, V) else [v for hang in b for v in hang if v])]
                assert y > 30, f'{rel}: trang {so} bị tràn'
            c.showPage()
        c.save()
        self.done(rel, [] if expect == 'skipped' else items, expect, reason)

    @staticmethod
    def _bang_pdf(c, luoi, y, font, vua=False):
        co = 8
        rong = [max(pdfmetrics.stringWidth(h[j].show, font, co) if h[j] else 0 for h in luoi) + 14 for j in range(len(luoi[0]))]
        if vua and sum(rong) > A4[0] - 60:  # chữ tràn ra ngoài thì trong ảnh không còn gì để đọc
            co *= (A4[0] - 60) / sum(rong)
            rong = [r * co / 8 for r in rong]
        phai = {j for j in range(len(luoi[0])) if any(h[j] and h[j].raw is not None for h in luoi)}  # số tiền căn phải
        for hang in luoi:
            c.setFont(font, co)
            x = 36
            for j, v in enumerate(hang):
                if v:
                    c.drawRightString(x + rong[j] - 7, y, v.show) if j in phai else c.drawString(x + 4, y, v.show)
                x += rong[j]
            c.line(36, y - 4, x, y - 4)
            y -= 16
        return y - 8


def anh_scan(k):
    """(ảnh, các dòng) của một trang giấy: có chữ nhìn được bằng mắt nhưng không có lớp chữ."""
    im = Image.new('L', (1000, 1414), 246)
    ve, font, p = ImageDraw.Draw(im), ImageFont.truetype(str(FONT_FILE), 26), k.person()
    dong = [V('PHIẾU THÔNG TIN KHÁCH HÀNG'), T('Họ tên: {n}', n=p['name']), T('Số CCCD: {c}', c=p['cccd']), T('Điện thoại: {p}', p=p['phone'])]
    for i, v in enumerate(dong):
        ve.text((90, 120 + i * 60), v.show, font=font, fill=40)
    buf = io.BytesIO()
    im.save(buf, 'JPEG', quality=70)
    buf.seek(0)
    return buf, dong


# ---------------------------------------------------------------- nội dung

def bang(k, nguoi, cac_cot, mat_so_0=False):
    """Lưới có hàng tiêu đề. mat_so_0: ghi CCCD, điện thoại dạng số như Excel hay làm."""
    luoi = [[V(k.head(c) if c in TIEU_DE else c) for c in cac_cot]]
    for i, p in enumerate(nguoi, 1):
        hang = []
        for c in cac_cot:
            v = p.get(c) if c != 'STT' else V(i, raw=i)
            v = v if isinstance(v, V) or v is None else V(v)
            if mat_so_0 and v and v.truth and v.truth[0][0] in ('cccd', 'phone'):
                so = v.truth[0][1]
                v = V(int(so), *v.truth, raw=int(so))
            hang.append(v)
        luoi.append(hang)
    return luoi


def bang_luong(b):
    k = b.k
    for i in range(1, 9):
        nguoi = [k.person() | {'Mã NV': V(f'NV{k.r.randrange(10**4):04d}'), 'Lương cơ bản': k.money(7, 8), 'Thực lĩnh': k.money(7, 8)} for _ in range(k.r.randint(8, 22))]
        cot_ = ['STT', 'Mã NV', 'name', 'cccd', 'phone', 'bank', 'bankname', 'tax', 'Lương cơ bản', 'Thực lĩnh']
        ct, tong_dai = k.company(), k.landline()
        dau = [[V(ct)], [T('MST: {t} - Điện thoại: {p}', t=k.tax(), p=tong_dai)], [], [V(f'BẢNG LƯƠNG THÁNG {i}/2026')]]
        luoi = bang(k, nguoi, cot_, mat_so_0=i in (3, 6))
        opt = {}
        if i in (2, 5):  # tiêu đề hai tầng, ô gộp chỉ có chữ ở ô đầu
            tren = [V('STT'), V('Mã NV'), V('Họ tên'), V('Giấy tờ'), V('Liên hệ'), V('Thông tin ngân hàng'), None, V('Thuế'), V('Thu nhập'), None]
            luoi.insert(0, tren)
        if i == 4:
            opt['notes'] = {(8, 4): T('Số cũ bị sai, CCCD đúng là {c}', c=k.cccd())}
        cuoi = [[], [None, V('Người lập biểu'), None, None, V('Giám đốc')]]
        sheets = [(f'Lương T{i}', dau + luoi + cuoi, opt)]
        if i == 7:
            an = [k.person() for _ in range(6)]
            sheets.append(('Danh sach cu', bang(k, an, ['name', 'cccd', 'bank']), {'hidden': True}))
        b.xlsx(f'Nhan su/Bang luong T{i:02d}-2026.xlsx', sheets)
    for i, (dl, enc, mat) in enumerate([(',', 'utf-8-sig', False), (';', 'utf-8', True), ('\t', 'utf-16', False)], 1):
        nguoi = [k.person() | {'Thực lĩnh': k.money(7, 8)} for _ in range(12)]
        b.csv(f'Nhan su/xuat luong {i}.csv', bang(k, nguoi, ['STT', 'name', 'cccd', 'phone', 'bank', 'bankname', 'Thực lĩnh'], mat), dl, enc)
    nguoi = [k.person() | {'Thực lĩnh': k.money(7, 8)} for _ in range(44)]
    cot_ = ['STT', 'name', 'cccd', 'phone', 'bank', 'bankname', 'Thực lĩnh']
    luoi = bang(k, nguoi, cot_)
    b.pdf('Nhan su/Bang luong quy 1.pdf', [[V('BẢNG THANH TOÁN LƯƠNG'), luoi[:23]], [luoi[23:]]])  # trang 2 không lặp lại tiêu đề
    nguoi = [k.person() for _ in range(20)]
    b.pdf('Nhan su/Danh sach chuyen luong.pdf', [[V('DANH SÁCH CHUYỂN KHOẢN LƯƠNG'), bang(k, nguoi, ['STT', 'name', 'bank', 'bankname'])]])


def khach_hang(b):
    k = b.k
    for i in range(1, 6):
        nguoi = [k.person() | {'address': k.address(), 'Ghi chú': k.r.choice(['', 'Khách quen', 'Gọi giờ hành chính', T('SĐT phụ {p}', p=k.phone())]) or None} for _ in range(k.r.randint(10, 30))]
        cot_ = [['name', 'phone', 'email', 'address', 'Ghi chú'], ['STT', 'name', 'phone', 'address', 'email'], ['name', 'cccd', 'phone', 'Ghi chú'],
                ['STT', 'name', 'email', 'phone', 'bank'], ['name', 'phone', 'tax', 'address']][i - 1]
        b.xlsx(f'Kinh doanh/Khach hang {i}.xlsx', [('KH', bang(k, nguoi, cot_, mat_so_0=i == 3), {})])
    for i, enc in enumerate(['utf-8-sig', 'utf-8', 'cp1258'], 1):
        nguoi = [k.person() | {'address': k.address()} for _ in range(15)]
        luoi = bang(k, nguoi, ['name', 'phone', 'email', 'address'])
        if enc == 'cp1258':  # bảng mã Windows tiếng Việt dùng dấu thanh rời
            luoi = [[v and v.map(lambda s: ''.join(to_1258(c) for c in s)) for v in hang] for hang in luoi]
        b.csv(f'Kinh doanh/khach hang web {i}.csv', luoi, ',', enc)
    for i in range(1, 4):
        nguoi = [k.person() for _ in range(9)]
        b.docx(f'Kinh doanh/Danh sach moi hoi thao {i}.docx', [V('DANH SÁCH KHÁCH MỜI'), V('Phòng kinh doanh tổng hợp.'), bang(k, nguoi, ['STT', 'name', 'phone', 'email'])],
               footer=T('Liên hệ ban tổ chức: {p} - {e}', p=k.phone(), e=k.email()) if i == 2 else None)
    for i in range(1, 3):
        nguoi = [k.person() | {'address': k.address(ngan=True)} for _ in range(24)]  # bảng phải vừa khổ giấy
        b.pdf(f'Kinh doanh/Khach hang khu vuc {i}.pdf', [[V('DANH SÁCH KHÁCH HÀNG THEO KHU VỰC'), bang(k, nguoi, ['STT', 'name', 'phone', 'address', 'email'])]])


def to_1258(c):
    """cp1258 không có đủ chữ dựng sẵn: tách dấu thanh, giữ mũ và móc."""
    if len(c.encode('cp1258', 'ignore')):
        return c
    d = unicodedata.normalize('NFD', c)
    thanh = [x for x in d[1:] if x in '\u0300\u0301\u0303\u0309\u0323']
    goc = unicodedata.normalize('NFC', ''.join(x for x in d if x not in thanh))
    return goc + ''.join(thanh)


def hop_dong_lao_dong(k, kieu):
    a, p, ct = k.name(), k.person(), k.company()
    so_hd = f'{k.r.randint(1, 300):03d}/2026/HĐLĐ'
    gt = dict(ct=ct, a=a, n=p['name'], c=k.cccd(abroad=0.12), p=k.phone(), e=p['email'], b=p['bank'], nh=p['bankname'], t=k.tax(branch=False), l=k.landline(),
              d1=k.day(), d2=k.day(), dc=k.address(), dc2=k.address(), so=so_hd, m=k.money(7, 8), p2=k.phone(), e2=k.email())
    dau = ['CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'Độc lập - Tự do - Hạnh phúc', 'HỢP ĐỒNG LAO ĐỘNG', 'Số: {so}', 'Hôm nay, ngày {d1}, chúng tôi gồm:']
    cuoi = ['Điều 1. Thời hạn hợp đồng: 24 tháng kể từ ngày ký.', 'Điều 2. Mức lương: {m} đồng/tháng, trả vào ngày 05 hằng tháng.',
            'Điều 3. Hai bên cam kết thực hiện đúng các điều khoản đã ghi.', 'ĐẠI DIỆN BÊN A                    NGƯỜI LAO ĐỘNG']
    than = {
        'dong': ['BÊN A: {ct}', 'Mã số thuế: {t}', 'Địa chỉ: {dc}', 'Điện thoại: {l}', 'Đại diện: {a} - Giám đốc', 'BÊN B: Ông/Bà {n}',
                 'Số CCCD: {c} cấp ngày {d2} tại Cục Cảnh sát quản lý hành chính về trật tự xã hội', 'Địa chỉ thường trú: {dc2}', 'Điện thoại: {p}', 'Email: {e}',
                 'Số tài khoản: {b} tại Ngân hàng {nh}'],
        'cau': ['Bên A là {ct}, mã số thuế {t}, trụ sở tại {dc}, do ông {a} làm đại diện.',
                'Bên B là {n~}, CCCD số {c} do Cục Cảnh sát QLHC về TTXH cấp ngày {d2}, thường trú tại {dc2}, số điện thoại {p}, email {e}.',
                'Lương được trả vào tài khoản số {b} của người lao động mở tại {nh}.',
                'Khi cần báo nghỉ, người lao động gọi {p2} hoặc gửi thư tới {e2}.'],
        'final': ['Người sử dụng lao động: {ct} (MSDN: {t})', 'Người lao động: {n}, sinh ngày {d2}', 'Căn cước số {c} do Bộ Công an cấp', 'Số máy liên lạc: {p}; hộp thư: {e}',
                  'Tài khoản thụ hưởng: {b} ({nh} - CN Sài Gòn)', 'Người liên hệ khẩn cấp: {a} - {p2}'],
    }[kieu]
    return [T(s, **gt) for s in dau + than + cuoi]


def hop_dong_mua_ban(k):
    ben = []
    for ten in ('BÊN MUA', 'BÊN BÁN'):
        so_tk, nh = k.bank()
        ben += [T(s, x=ten, ct=k.company(), dc=k.address(), t=k.tax(), l=k.landline(), f=k.landline(), b=so_tk, nh=nh, n=k.name(), p=k.phone())
                for s in ('{x}: {ct}', 'Địa chỉ: {dc}', 'Mã số thuế: {t}', 'Điện thoại: {l}   Fax: {f}', 'Tài khoản: {b} tại {nh}', 'Người đại diện: {n}, di động {p}')]
    hang = [[V('STT'), V('Tên hàng'), V('Mã hàng'), V('Số lượng'), V('Đơn giá'), V('Thành tiền')]]
    for i in range(1, 6):
        hang.append([V(i), V(k.r.choice(['Máy in', 'Bàn làm việc', 'Màn hình', 'Ghế xoay'])), V(f'893{k.r.randrange(10**10):010d}'), V(k.r.randint(1, 50)), k.money(5, 7), k.money(6, 9)])
    return [V('HỢP ĐỒNG MUA BÁN'), V(f'Số hợp đồng: 09{k.r.randrange(10**8):08d}/2026/HĐMB')] + ben + [hang, T('Tổng giá trị hợp đồng: {m} đồng.', m=k.money(8, 11))]


def hop_dong(b):
    k = b.k
    for i in range(1, 9):
        kieu = 'final' if k.final and i % 2 else ['dong', 'cau'][i % 2]
        doan = hop_dong_lao_dong(k, kieu)
        if i == 3:
            doan = [v.map(bo_dau) for v in doan]
        if i == 4:  # Unicode tổ hợp: chữ và dấu là hai ký tự rời
            doan = [v.map(lambda s: unicodedata.normalize('NFD', s)) for v in doan]
        if i == 5:
            doan.insert(6, ('box', T('Liên hệ phòng nhân sự: {p}', p=k.phone())))
        if i == 6:
            doan.insert(6, ('sdt', T('Số CCCD người giám hộ: {c}', c=k.cccd())))
        b.docx(f'Hop dong/HDLD {i:02d}.docx', doan, header=T('Hotline: 1900 {x} - {e}', x=k.r.randint(1000, 9999), e=k.email()) if i == 2 else None)
    for i in range(1, 4):
        kieu = 'final' if k.final and i == 2 else ['dong', 'cau'][i % 2]
        b.pdf(f'Hop dong/HDLD scan lai {i}.pdf', [hop_dong_lao_dong(k, kieu)])
    b.docx('Hop dong/HDMB 01.docx', hop_dong_mua_ban(k))
    b.docx('Hop dong/HDMB 02.docx', hop_dong_mua_ban(k))
    b.pdf('Hop dong/HDMB 03.pdf', [hop_dong_mua_ban(k)])
    # mẫu đơn: nhãn ở ô trái, giá trị ở ô phải
    for i in range(1, 3):
        p = k.person()
        nhan = [('name', p['name']), ('cccd', p['cccd']), ('phone', p['phone']), ('email', p['email']), ('bank', p['bank']), ('tax', k.tax(personal=True))]
        luoi = [[V(k.head(c) + (':' if i == 1 else '')), v if isinstance(v, V) else V(v)] for c, v in nhan]
        b.docx(f'Hop dong/Phieu thong tin {i}.docx', [V('PHIẾU THÔNG TIN NHÂN VIÊN'), luoi])
        b.xlsx(f'Hop dong/Phieu thong tin {i}.xlsx', [('Phieu', [[V('PHIẾU THÔNG TIN')], []] + luoi, {})])


def ghi_chu(b):
    k = b.k
    (tk1, nh1), (tk2, nh2) = k.bank(), k.bank()
    gt = dict(c=k.cccd(), c2=k.cccd(), p=k.phone(), p2=k.phone(), p3=k.phone(), e=k.email(), e2=k.email(), b=tk1, nh=nh1, b2=tk2, nh2=nh2, o=k.order(), m=k.money(6, 8),
              t=k.tax(), n=k.name(), l=k.landline(), g=f'FT{k.r.randrange(10**12):012d}', x=k.r.randint(1000, 9999))
    chung = ['Ghi chú công việc tuần này', 'Nhắn {n~} gửi lại CMND/CCCD {c}, sđt {p}', 'Chuyển {m}đ vào STK {b} {nh} trước thứ sáu', 'Đơn hàng {o} giao trễ, khách gọi {p2} phàn nàn',
             'Mã giao dịch {g} đã đối soát', 'Hạch toán: Nợ TK 131, Có TK 5111, Có TK 33311', 'Gọi tổng đài 1900 {x} để hỗ trợ', 'Gửi báo giá tới {e} và {e2}', 'MST bên mua: {t}', 'File logo@2x.png để trong thư mục chung']
    moi = ['Căn cước của khách: {c2}', 'Zalo: {p3}', 'Thanh toán về tài khoản {b2} ({nh2})', 'Văn phòng: {l}'] if k.final else ['CCCD {c2} đã photo', 'Liên hệ: {p3}', 'stk {b2} ngân hàng {nh2}', 'ĐT văn phòng: {l}']
    b.txt('Ghi chu/viec tuan.txt', [T(s, **gt) for s in chung + moi])
    for ten, fn, enc in (('khong dau.txt', bo_dau, 'utf-8'), ('to hop.txt', lambda s: unicodedata.normalize('NFD', s), 'utf-8-sig')):
        (tk1, nh1), (tk2, nh2) = k.bank(), k.bank()
        gt |= dict(c=k.cccd(), c2=k.cccd(), p=k.phone(), p2=k.phone(), p3=k.phone(), b=tk1, nh=nh1, b2=tk2, nh2=nh2, t=k.tax(), l=k.landline(), o=k.order(), e=k.email(), e2=k.email())
        b.txt(f'Ghi chu/{ten}', [T(s, **gt).map(fn) for s in chung + moi])
    thu = []
    for _ in range(6):
        ten, nguoi = k.name(), k.name()
        thu += [T('From: {n~} <{e}>', n=ten, e=k.email(ten)), T('To: {e}', e=k.email()), V('Subject: Xác nhận lịch hẹn'),
                T('Chào {n~}, bên em xác nhận lịch ngày {d}. Có thay đổi anh gọi {p} giúp em.', n=nguoi, d=k.day(), p=k.phone()), V('')]
    b.txt('Ghi chu/thu xuat ra.txt', thu)
    dong = [V('Ho ten                 | CCCD         | SDT')] + [T('{n} | {c} | {p}', n=Ten(bo_dau(k.name()).ljust(22)), c=k.cccd(), p=k.phone('plain')) for _ in range(8)]
    b.txt('Ghi chu/ban ke cu.txt', dong)


def bay(b):
    """File không chứa (hoặc hầu như không chứa) dữ liệu cần tìm, nhưng đầy số trông giống."""
    k = b.k
    for i in range(1, 4):
        luoi = [[V(k.head('order')), V(k.head('ship')), V('Ngày đặt'), V('Sản phẩm'), V(k.head('money'))]]
        luoi += [[k.order(), k.ship(), V(k.day()), V('Áo thun'), k.money(5, 8)] for _ in range(20)]
        if i == 1:
            b.xlsx('Van hanh/Don hang thang 5.xlsx', [('Don', luoi, {})])
        elif i == 2:
            b.csv('Van hanh/don hang san TMDT.csv', luoi)
        else:
            b.pdf('Van hanh/Doi soat don hang.pdf', [[V('BIÊN BẢN ĐỐI SOÁT ĐƠN HÀNG'), luoi]])
    luoi = [[V(k.head('invoice')), V('Ký hiệu'), V('Ngày'), V('Tên người mua'), V(k.head('tax')), V('Tiền hàng'), V(k.head('money'))]]
    luoi += [[k.invoice(), V('1C26TAA'), V(k.day()), V(k.company()), k.tax(), k.money(6, 10), k.money(6, 11)] for _ in range(18)]
    b.xlsx('Ke toan/Bang ke hoa don.xlsx', [('HD ban ra', luoi, {})])
    luoi = [[V('Tháng'), V(k.head('money')), V('Chi phí'), V('Lợi nhuận')]] + [[V(f'Tháng {m}'), k.money(9, 11), k.money(8, 11), k.money(8, 10)] for m in range(1, 13)]
    b.xlsx('Ke toan/Doanh thu nam.xlsx', [('Tong hop', luoi, {})])
    b.csv('Ke toan/doanh thu.csv', luoi)
    b.docx('Ke toan/Bao cao doanh thu.docx', [V('BÁO CÁO DOANH THU'), V('Tổng doanh thu năm đạt 84.912.345.678 đồng, tăng 12% so với cùng kỳ.'),
                                             V('Chi phí bán hàng là 84,356,789,012 VND.'), luoi])
    luoi = [[V('Họ tên'), V('Giấy phép lái xe'), V('Số sổ BHXH'), V('Ngày cấp')]]
    luoi += [[V(k.name()), V(k.cccd().show), V(f'79{k.r.randrange(10**8):08d}'), V(k.day())] for _ in range(14)]
    b.xlsx('Nhan su/Theo doi GPLX BHXH.xlsx', [('GPLX', luoi, {})])
    luoi = [[V('Tên thiết bị'), V('Số seri'), V('IMEI'), V('Mã vạch')]]
    luoi += [[V(k.r.choice(['Điện thoại', 'Máy tính bảng'])), V(f'{k.r.randrange(10**12):012d}'), V(f'35{k.r.randrange(10**13):013d}'), V(f'893{k.r.randrange(10**10):010d}')] for _ in range(12)]
    b.xlsx('Van hanh/Tai san.xlsx', [('TS', luoi, {})])
    luoi = [[V('Mã khách hàng'), V('Tên khách hàng'), V('Hạng')]] + [[V(f'09000{k.r.randrange(10**5):05d}'), V(k.name()), V('Vàng')] for _ in range(12)]
    b.csv('Kinh doanh/the thanh vien.csv', luoi)
    # đúng tiêu đề nhưng giá trị không hợp lệ: sai mã tỉnh, năm sinh ở tương lai, sai chữ số kiểm tra
    sai = [[V('Họ tên'), V('Số CCCD'), V('MST')]]
    for _ in range(8):
        dung = k.tax(branch=False).show
        sai.append([V(k.name()), V(k.r.choice(['003', '099', '098', '005']) + f'0{k.r.randrange(10**8):08d}' if k.r.random() < 0.6 else f'0792{k.r.randint(40, 99)}{k.r.randrange(10**6):06d}'),
                    V(dung[:9] + str((int(dung[9]) + k.r.randint(1, 9)) % 10))])
    b.xlsx('Nhan su/Du lieu nhap sai.xlsx', [('Nhap', sai, {})])
    b.txt('Van hanh/log he thong.txt', [V(f'2026-05-{i:02d} 08:15:0{i % 10} INFO job {k.r.randrange(10**12):012d} done in {k.r.randrange(10**4)} ms') for i in range(1, 25)])


def sach(b):
    k = b.k
    b.docx('Hanh chinh/Noi quy.docx', [V('NỘI QUY LAO ĐỘNG'), V('Giờ làm việc: 8h00 đến 17h30, thứ Hai đến thứ Sáu.'), V('Nhân viên bảo quản tài sản, tiết kiệm điện nước.')])
    b.pdf('Hanh chinh/Thong bao nghi le.pdf', [[V('THÔNG BÁO NGHỈ LỄ'), V('Công ty nghỉ từ ngày 30/04/2026 đến hết ngày 03/05/2026. Mọi thắc mắc gọi tổng đài 1800 6868.')]])
    b.xlsx('Hanh chinh/Lich truc.xlsx', [('Lich', [[V('Ngày'), V('Ca sáng'), V('Ca chiều')]] + [[V(k.day()), T('{n~}', n=k.name()), T('{n~}', n=k.name())] for _ in range(10)], {})])
    b.txt('Hanh chinh/huong dan may in.txt', [V('Bước 1: bật nguồn, chờ 30 giây.'), V('Bước 2: chọn khay giấy A4, 80 gsm.')])


def ten_file_co_du_lieu(b):
    k = b.k
    c, p = k.cccd(), k.phone('plain')
    n = k.name()
    rel = f'Ho so/HS_{bo_dau(n).replace(" ", "")}_{c.show}.docx'
    b.docx(rel, [V('Hồ sơ ứng viên'), V('Vị trí: nhân viên kho')])
    b.answers[rel]['findings'] += [{'kind': 'cccd', 'value': c.show, 'place': 'Tên file'}, {'kind': 'name', 'value': chuan(n), 'place': 'Tên file', 'nhan': False}]
    n = k.name()
    b.docx(f'Ho so/Don xin viec {n}.docx', [V('ĐƠN XIN VIỆC'), T('Tôi tên là {n}, hiện ở tại {d}.', n=n, d=k.address())])
    b.answers[f'Ho so/Don xin viec {n}.docx']['findings'].append({'kind': 'name', 'value': chuan(n), 'place': 'Tên file', 'nhan': False})
    rel = f'Ho so/KH {p.show} bao gia.txt'
    b.txt(rel, [V('Báo giá máy in văn phòng')])
    b.answers[rel]['findings'].append({'kind': 'phone', 'value': p.show, 'place': 'Tên file'})


def ten_va_dia_chi(b):
    """Tên và địa chỉ có nhãn, nằm giữa câu, và những chữ trông giống nhưng không phải."""
    k = b.k
    for i in range(1, 13):
        gt = {x: k.name() for x in 'abcdefg'} | {'p': k.phone(), 'x': k.address(), 'y': k.address(), 'd': k.day(), 'm': k.money(6, 8)}
        chung = ['BIÊN BẢN HỌP GIAO BAN', 'Thời gian: 8 giờ ngày {d}. Địa điểm: phòng họp tầng 2.', 'Chủ trì: ông {a}. Thư ký: bà {b}.', 'Vắng mặt có lý do: {c~}, {d1~}.',
                 'Anh {e} báo cáo tiến độ, đề nghị bổ sung hai nhân viên kho.', '{f~} phụ trách làm việc với bên vận chuyển, hoàn thành trước ngày {d}.', 'Hàng mẫu gửi về {x~} trong tuần này.',
                 'Cuộc họp kết thúc lúc 10 giờ, các bộ phận thực hiện theo phân công.']
        moi = ['Đồng chí {g} phát biểu kết luận.', 'Theo {b~} thì kho mới ở {y~} đã sẵn sàng.', 'Kính gửi: Chị {c}'] if k.final else ['Bà {g} phát biểu kết luận.', 'Kho mới tại {y~} đã sẵn sàng.', 'Người lập biên bản: {c}']
        b.docx(f'Hanh chinh/Bien ban hop {i}.docx', [T(s, **gt, d1=gt['g']) for s in chung + moi])
    dong = []
    for _ in range(8):
        dong += [T('{h}: {n}', h=k.head('name'), n=k.name()), T('{h}: {d}', h=k.head('address'), d=k.address()), T('SĐT: {p}', p=k.phone()), V('')]
    b.txt('Hanh chinh/danh ba.txt', dong)
    luoi = [[V('STT'), V(k.head('receiver')), V(k.head('address')), V(k.head('phone')), V('Ghi chú')]]
    luoi += [[V(i, raw=i), V(k.name()), V(k.address()), k.phone(), V(k.r.choice(['Gọi trước khi giao', 'Hàng dễ vỡ', 'Giao giờ hành chính']))] for i in range(1, 21)]
    b.xlsx('Van hanh/Phieu giao hang.xlsx', [('Giao', luoi, {})])
    luoi = [[V('Phòng ban'), V('Trưởng phòng'), V('Phó phòng')]] + [[V(p), V(k.name()), V(k.name())] for p in ('Kế toán', 'Kinh doanh', 'Kho vận', 'Kỹ thuật', 'Hành chính')]
    b.docx('Nhan su/So do to chuc.docx', [V('SƠ ĐỒ TỔ CHỨC'), luoi, V('Giám đốc'), T('{n~}', n=k.name())])
    for i in range(1, 9):
        gt = {f'n{i}': k.name() for i in range(6)} | {f'd{i}': k.address() for i in range(5)} | {'p': k.phone()}
        b.txt(f'Ghi chu/giao hang {i}.txt', [T(s, **gt) for s in (
            'Chiều nay giao cho {n0~} ở {d0~} nhé', 'Khách đổi chỗ nhận sang {d1~}, gọi {p} trước khi tới', 'đã thu tiền của {n1~}, còn thiếu biên nhận', 'Nhờ {n2~} và {n3~} kiểm kho sáng mai',
            'Địa chỉ mới của khách: {d2}', 'Chị {n4} lấy hàng tại {d3~}', 'Trả hàng về kho {d4~}, người nhận: {n5}')])
    # --- bẫy
    b.docx('Hanh chinh/Doi tac.docx', [V(s) for s in (
        'DANH SÁCH ĐỐI TÁC VÀ ĐỊA ĐIỂM TỔ CHỨC', 'Công ty TNHH Nguyễn Hoàng, Công ty Cổ phần Trần Anh và Doanh nghiệp tư nhân Lê Gia là đối tác lâu năm.', 'Đường Nguyễn Trãi ngập nặng, xe tải đi đường Trần Hưng Đạo.',
        'Hội thảo tổ chức tại Trường THPT Lê Quý Đôn và Bệnh viện Nguyễn Tri Phương.', 'Chi nhánh đặt tại Hà Nội, Đà Nẵng, Cần Thơ và TP. Hồ Chí Minh.', 'Lý Do Thay Đổi Nhà Cung Cấp', 'Hồ Sơ Năng Lực Công Ty', 'Đào Tạo Nội Bộ Quý 3',
        'Cao Su Đà Nẵng tăng giá, Kim Loại Màu giảm nhẹ.', 'Xe chạy tuyến Phan Thiết, Phan Rang, Vũng Tàu mỗi ngày hai chuyến.', 'Nhân viên phường, xã hỗ trợ phát tờ rơi.', 'Khách hàng có nhu cầu bảo hành liên hệ phòng kỹ thuật.')])
    b.txt('Van hanh/he thong.txt', [V(s) for s in ('Địa chỉ IP: 192.168.1.20', 'Địa chỉ website: https://congty-vidu.example/lien-he', 'Địa chỉ MAC: 00:1A:2B:3C:4D:5E', 'Tên máy chủ: may-chu-ke-toan', 'Tên đăng nhập: quantri',
                                                 'Địa chỉ email nhận báo cáo do phòng kỹ thuật cấp', 'Người dùng chưa đăng nhập sẽ bị khóa sau 15 phút', 'Tên file: bao cao thang 5.xlsx')])
    luoi = [[V('Mã'), V('Tên sản phẩm'), V('Hãng'), V('Khu vực'), V('Đơn giá')]]
    luoi += [[V(f'SP{i:03d}'), V(k.r.choice(['Bánh Hoàng Gia', 'Trà Thái Nguyên', 'Cà phê Trung Nguyên', 'Gạo Lý Tưởng', 'Nước mắm Phan Thiết', 'Kẹo dừa Bến Tre'])), V(k.r.choice(['Kinh Đô', 'Hồng Hà', 'Minh Long', 'Thái Tuấn'])),
              V(k.r.choice(TINH)[1]), k.money(4, 6)] for i in range(1, 21)]
    b.xlsx('Van hanh/San pham.xlsx', [('SP', luoi, {})])
    luoi = [[V('Khách hàng'), V('Tỉnh'), V('Số đơn'), V('Doanh số')]] + [[V(k.r.choice(['Công ty TNHH ', 'Cửa hàng ', 'Đại lý ', 'Siêu thị ']) + k.r.choice(['Minh Anh', 'Hoàng Long', 'Phan Anh', 'Thanh Hà', 'Lê Vy'])), V(k.r.choice(TINH)[1]), V(k.r.randint(1, 90)), k.money(6, 9)] for _ in range(15)]
    b.csv('Kinh doanh/doanh so dai ly.csv', luoi)


def khong_doc_duoc(b):
    k = b.k
    p = k.person()
    b.docx('Luu tru/Hop dong mat khau.docx', [T('Số CCCD: {c}', c=p['cccd'])], password='matkhau')
    b.xlsx('Luu tru/Luong mat khau.xlsx', [('L', bang(k, [p], ['name', 'cccd']), {})], password='matkhau')
    b.pdf('Luu tru/Quyet dinh mat khau.pdf', [[T('Số CCCD: {c}', c=p['cccd'])]], password='matkhau', expect='skipped', reason='password')
    for rel, data in (('Luu tru/Bien ban hong.docx', None), ('Luu tru/Bang ke hong.xlsx', b'PK\x03\x04' + bytes(k.r.randrange(256) for _ in range(3000))),
                      ('Luu tru/To trinh hong.pdf', b'%PDF-1.7\n' + bytes(k.r.randrange(256) for _ in range(3000))), ('Luu tru/Rong.docx', b'')):
        if data is None:
            nguon = (b.root / 'Hanh chinh/Noi quy.docx').read_bytes()
            data = nguon[:len(nguon) * 6 // 10]
        b.path(rel).write_bytes(data)
        b.done(rel, expect='skipped', reason='corrupt')
    b.pdf('Luu tru/Phieu khach hang scan.pdf', ['scan'], expect='partial', reason='ocr')
    b.pdf('Luu tru/Ho so scan nhieu trang.pdf', ['scan', 'scan', 'scan'], expect='partial', reason='ocr')
    b.pdf('Luu tru/Hop dong lan trang scan.pdf', [hop_dong_lao_dong(k, 'dong'), 'scan'], expect='partial', reason='ocr')
    for ten in ('Cong van cu.doc', 'So quy cu.xls'):
        b.path(f'Luu tru/{ten}').write_bytes(bytes.fromhex('d0cf11e0a1b11ae1') + bytes(2000))
        b.done(f'Luu tru/{ten}', expect='skipped', reason='unsupported')
    anh, dong = anh_scan(k)
    b.path('Luu tru/anh the.jpg').write_bytes(anh.read())
    b.done('Luu tru/anh the.jpg', [('Ảnh', v) for v in dong], 'partial', 'ocr')


# ---------------------------------------------------------------- ảnh scan

def lam_ban(im, r, mo):
    """Giả lập máy scan (mo=False) hoặc ảnh chụp bằng điện thoại (mo=True)."""
    w, h = im.size
    im = im.rotate(r.uniform(-2, 2) if mo else r.uniform(-0.6, 0.6), Image.BICUBIC, fillcolor=255)
    if mo:
        im = im.filter(ImageFilter.GaussianBlur(r.uniform(0.6, 1.3)))
        sang = Image.linear_gradient('L').rotate(r.choice([0, 90, 180, 270])).resize((w, h)).point(lambda v: 150 + v * 105 // 255)
        im = ImageChops.multiply(im, sang)
    im = im.point(lambda v: 25 + v * 220 // 255)  # mực không đen hẳn, giấy không trắng hẳn
    nen = Image.effect_noise((w, h), r.uniform(8, 16) if mo else r.uniform(3, 8))  # nhiễu không theo seed, không ảnh hưởng đáp án
    return ImageChops.add(im, nen, offset=-128)


def bo_scan(b, mo):
    """Dựng tài liệu thành PDF có chữ (kèm đáp án), chụp từng trang thành ảnh, rồi ghi lại dưới dạng chỉ có ảnh."""
    k, r = b.k, b.k.r
    b.vua_trang, fonts = True, ['VN']
    for ten in ('times', 'arial'):  # phông hay gặp nhất trong văn bản công ty; không có thì dùng phông của dự án
        f = Path('C:/Windows/Fonts', f'{ten}.ttf')
        if f.exists():
            pdfmetrics.registerFont(TTFont(ten, str(f)))
            fonts.append(ten)

    def luong():
        nguoi = [k.person() | {'Thực lĩnh': k.money(7, 8)} for _ in range(r.randint(12, 24))]
        return [V('BẢNG THANH TOÁN LƯƠNG'), bang(k, nguoi, ['STT', 'name', 'cccd', 'phone', 'bank', 'bankname', 'Thực lĩnh'])]

    def khach():
        nguoi = [k.person() | {'address': k.address(ngan=True)} for _ in range(r.randint(12, 24))]
        return [V('DANH SÁCH KHÁCH HÀNG'), bang(k, nguoi, ['STT', 'name', 'phone', 'address', 'email'])]

    def don_hang():
        return [V('BIÊN BẢN ĐỐI SOÁT ĐƠN HÀNG'), [[V('Mã đơn hàng'), V('Mã vận đơn'), V('Ngày đặt'), V('Thành tiền')]] + [[k.order(), k.ship(), V(k.day()), k.money(5, 8)] for _ in range(20)]]

    def phieu():
        p = k.person()
        return [V('PHIẾU THÔNG TIN KHÁCH HÀNG')] + [T(s, n=p['name'], c=p['cccd'], p=p['phone'], e=p['email'], b=p['bank'], h=p['bankname'], d=k.address(), t=k.tax(branch=False)) for s in (
            'Họ tên: {n}', 'Số CCCD: {c}', 'Điện thoại: {p}', 'Email: {e}', 'Địa chỉ: {d}', 'Số tài khoản: {b} tại {h}', 'Mã số thuế: {t}')]

    mau = [('Hop dong lao dong', lambda: hop_dong_lao_dong(k, 'dong')), ('Hop dong lao dong cau', lambda: hop_dong_lao_dong(k, 'cau')), ('Hop dong mua ban', lambda: hop_dong_mua_ban(k)),
           ('Bang luong', luong), ('Khach hang', khach), ('Doi soat', don_hang), ('Phieu', phieu)]
    for lan in range(4):
        for so, (ten, dung) in enumerate(mau):
            b.font = r.choice(fonts)
            tam = 'tam.pdf'
            b.pdf(tam, [dung()] + ([phieu()] if lan == 0 else []))
            items = b.answers.pop(tam)['findings']
            with pdfium.PdfDocument(b.path(tam).read_bytes()) as pdf:
                dpi = r.choice([150, 200]) if mo else r.choice([200, 300])
                trang = [lam_ban(p.render(scale=dpi / 72, grayscale=True).to_pil().convert('L'), r, mo) for p in pdf]
            b.path(tam).unlink()
            jpg = [io.BytesIO() for _ in trang]
            for im, f in zip(trang, jpg):
                im.save(f, 'JPEG', quality=r.randint(35, 60) if mo else 80)
            loai = ['pdf', 'jpg', 'png', 'docx', 'xlsx'][(lan + so) % 5] if len(trang) == 1 else 'pdf'
            rel, cho = f'{ten} {lan + 1}.{loai}', 'Ảnh' if loai in ('jpg', 'png') else 'Ảnh 1'
            if loai == 'pdf':
                c = canvas.Canvas(str(b.path(rel)), pagesize=A4, invariant=1)
                for f in jpg:
                    c.drawImage(ImageReader(f), 0, 0, *A4)
                    c.showPage()
                c.save()
            elif loai == 'png':
                trang[0].save(b.path(rel))
            elif loai == 'jpg':
                b.path(rel).write_bytes(jpg[0].getvalue())
            elif loai == 'docx':
                d = docx.Document()
                d.add_paragraph('Ảnh chụp tài liệu')
                d.add_picture(jpg[0], width=docx.shared.Cm(15))
                d.save(b.path(rel))
            else:
                wb = openpyxl.Workbook()
                wb.active['A1'] = 'Ảnh chụp tài liệu'
                wb.active.add_image(openpyxl.drawing.image.Image(jpg[0]), 'A3')
                wb.save(b.path(rel))
            b.done(rel, expect='ok' if loai in ('docx', 'xlsx') else 'partial', reason='' if loai in ('docx', 'xlsx') else 'ocr')
            b.answers[rel]['findings'] = [x | {'place': f'{x["place"]} (ảnh)' if loai == 'pdf' else cho} for x in items]


# ---------------------------------------------------------------- database
COT_DB = {  # tên cột: (dùng ở cả hai bộ, chỉ dùng ở bộ --final)
    'name': (['ho_ten', 'HoTen', 'HOTEN', 'ten_khach_hang', 'TenNhanVien', 'full_name'], ['HoVaTen', 'TENKH', 'customer_name', 'FullName', 'ten_nv']),
    'cccd': (['cccd', 'so_cccd', 'SoCCCD', 'CMND', 'CanCuoc', 'cmnd_cccd'], ['SoDinhDanh', 'national_id', 'id_card', 'SOCMND', 'so_giay_to']),
    'phone': (['sdt', 'so_dien_thoai', 'SoDienThoai', 'DIENTHOAI', 'phone', 'phone_number'], ['Mobile', 'DienThoaiLienHe', 'SODT', 'sdt_kh', 'contact_phone', 'tel_no']),
    'bank': (['stk', 'so_tai_khoan', 'SoTaiKhoan', 'SOTK', 'account_no'], ['bank_account', 'TaiKhoanNganHang', 'stk_nhan_luong', 'AccountNumber']),
    'bankname': (['ngan_hang', 'NganHang', 'bank_name'], ['TenNganHang', 'NGANHANG']),
    'tax': (['mst', 'ma_so_thue', 'MaSoThue', 'MST'], ['tax_code', 'MASOTHUE', 'TaxId', 'mst_ca_nhan']),
    'email': (['email', 'Email', 'dia_chi_email'], ['EMAIL_LIENHE', 'user_email', 'mail']),
    'address': (['dia_chi', 'DiaChi', 'DIACHI', 'address'], ['DiaChiThuongTru', 'shipping_address', 'noi_o', 'DC_LIENHE', 'home_address']),
    'order': (['ma_don_hang', 'MaDonHang', 'order_code'], ['MADH', 'OrderNo']),
    'ship': (['ma_van_don', 'MaVanDon', 'tracking_no'], ['MAVANDON', 'shipment_code']),
    'invoice': (['so_hoa_don', 'SoHoaDon', 'invoice_no'], ['SOHD', 'InvoiceNumber']),
    'money': (['tong_tien', 'ThanhTien', 'amount', 'SOTIEN'], ['GiaTri', 'total_price', 'DONGIA']),
}


def bo_db(b):
    k, r = b.k, b.k.r

    def ten(c):
        dev, moi = COT_DB[c]
        return r.choice(moi if k.final and r.random() < 0.6 else dev)

    def ghi(rel, cac_bang, expect='ok', reason=''):
        """cac_bang: {tên bảng: ([(tên cột, kiểu)], [[giá trị]])}. V có raw thì ghi raw, không thì ghi chữ."""
        dap = []
        with sqlite3.connect(b.path(rel)) as db:
            for bang_, (cac_cot, hang) in cac_bang.items():
                db.execute(f'CREATE TABLE "{bang_}"({", ".join(f'"{c}" {kieu}' for c, kieu in cac_cot)})')
                for i, h in enumerate(hang, 1):
                    h = [x if isinstance(x, V) or x is None else V(x, raw=x) if isinstance(x, (int, float, bytes)) else V(x) for x in h]
                    db.execute(f'INSERT INTO "{bang_}" VALUES({", ".join("?" * len(h))})', [x and (x.show if x.raw is None else x.raw) for x in h])
                    dap += [(f'Bảng {bang_}, cột {c}, dòng {i}', x) for (c, _), x in zip(cac_cot, h) if x]
        db.close()
        b.done(rel, dap, expect, reason)

    def nguoi(n):
        return [k.person() | {'address': k.address()} for _ in range(n)]

    def so(v):
        """Như khi cột có kiểu số: mất số 0 ở đầu."""
        return V(v.show, *v.truth, raw=int(v.truth[0][1]))

    def co_the_trong(v):
        return v if r.random() > 0.1 else None

    ngay = lambda: '-'.join(reversed(k.day().split('/')))  # noqa: E731
    for lan in range(1, 4):
        cot_ = ['name', 'cccd', 'phone', 'email', 'address', 'bank', 'bankname', 'tax']
        cot_nv = [('id', 'INT'), ('MaNV', 'VARCHAR(20)')] + [(ten(c), 'NVARCHAR(200)') for c in cot_] + [('luong_co_ban', 'DECIMAL(18,2)'), ('NgaySinh', 'DATE'), ('dang_lam', 'BIT')]
        ghi(f'nhan su {lan}.db', {
            'nhan_vien' if lan < 3 else 'NHANVIEN': (cot_nv, [[i, f'NV{r.randrange(10**4):04d}'] + [co_the_trong(p[c]) for c in cot_] + [float(r.randrange(5000, 60000) * 1000), ngay(), r.randrange(2)] for i, p in enumerate(nguoi(40), 1)]),
            'cham_cong': ([('id', 'BIGINT'), ('ma_nv', 'VARCHAR(20)'), ('gio_vao', 'DATETIME'), ('dau_thoi_gian', 'BIGINT'), ('ma_may', 'VARCHAR(20)')],
                          [[r.randrange(10**11, 10**12), f'NV{r.randrange(10**4):04d}', f'{ngay()} 08:{r.randrange(60):02d}:00', r.randrange(1_600_000_000, 1_790_000_000), f'{r.randrange(10**10):010d}'] for _ in range(40)]),
            'nguoi_dung': ([('ten_dang_nhap', 'VARCHAR(50)'), ('mat_khau', 'VARCHAR(64)'), ('lan_cuoi', 'DATETIME')],
                           [[f'user{r.randrange(1000)}', f'{r.randrange(16**64):064x}', f'{ngay()} 10:20:30'] for _ in range(20)])})
        dh = [(ten('order'), 'VARCHAR(30)'), (ten('ship'), 'VARCHAR(30)'), (ten('name'), 'NVARCHAR(100)'), (ten('phone'), 'VARCHAR(30)'), (ten('address'), 'NVARCHAR(300)'), (ten('money'), 'BIGINT'), ('ghi_chu', 'NTEXT'), ('ngay_tao', 'DATETIME')]
        ghi(f'ban hang {lan}.db', {
            'khach_hang' if lan < 3 else 'Customers': ([('ma_khach_hang', 'BIGINT'), (ten('name'), 'NVARCHAR(100)'), (ten('phone'), 'BIGINT'), (ten('cccd'), 'BIGINT'), (ten('email'), 'VARCHAR(100)'), ('diem', 'INT')],
                           [[r.randrange(9 * 10**8, 10**9), p['name'], so(p['phone']), so(p['cccd']), co_the_trong(p['email']), r.randrange(5000)] for p in nguoi(40)]),
            'don_hang': (dh, [[k.order(), k.ship(), p['name'], p['phone'], p['address'], r.randrange(50, 9000) * 1000,
                               r.choice([None, 'Gọi trước khi giao', T('Giao cho {n~}, gọi {p}', n=k.name(), p=k.phone()), T('Người nhận: {n}\nSĐT: {p}', n=k.name(), p=k.phone())]), f'{ngay()} 09:00:00'] for p in nguoi(40)]),
            'san_pham': ([('ma_vach', 'VARCHAR(20)'), ('ten_san_pham', 'NVARCHAR(100)'), ('don_gia', 'DECIMAL(18,2)'), ('so_luong', 'INT')],
                         [[f'893{r.randrange(10**10):010d}', r.choice(['Áo thun', 'Trà Thái Nguyên', 'Bánh Hoàng Gia']), float(r.randrange(10, 900) * 1000), r.randrange(10**6)] for _ in range(20)])})
        ghi(f'ke toan {lan}.db', {
            'nha_cung_cap' if lan < 3 else 'NHACUNGCAP': ([('TenNhaCungCap', 'NVARCHAR(200)'), (ten('tax'), 'VARCHAR(20)'), (ten('phone'), 'VARCHAR(30)'), (ten('address'), 'NVARCHAR(300)'), ('NguoiLienHe', 'NVARCHAR(100)')],
                             [[k.company(), k.tax(), k.landline(), k.address(), k.name()] for _ in range(25)]),
            'hoa_don': ([(ten('invoice'), 'VARCHAR(20)'), ('ky_hieu', 'VARCHAR(10)'), (ten('tax'), 'VARCHAR(20)'), (ten('money'), 'DECIMAL(18,2)'), ('ngay_lap', 'DATE')],
                        [[k.invoice(), '1C26TAA', k.tax(), float(r.randrange(100, 90000) * 1000), ngay()] for _ in range(25)]),
            'giao_dich': ([('ma_giao_dich', 'VARCHAR(20)'), (ten('bank'), 'VARCHAR(30)'), ('so_du', 'BIGINT'), ('noi_dung', 'NVARCHAR(400)')],
                          [[f'{r.randrange(10**11, 10**12)}', k.bank()[0], r.randrange(10**6, 10**10), T('Thanh toan don hang {o}', o=k.order()) if r.random() < 0.6 else T('Chuyen khoan cho {n~}, STK {b}', n=k.name(), b=k.bank()[0])] for _ in range(25)]),
            'cau_hinh': ([('khoa', 'VARCHAR(50)'), ('gia_tri', 'NVARCHAR(400)')],
                         [['hotline', k.phone('plain')], ['email', k.email()], ['phien_ban', '20260512001'], ['so_dong_moi_trang', '50'], ['khach', T('{{"full_name": "{n}", "phone": "{p}", "order_id": "{o}"}}', n=k.name(), p=k.phone('plain'), o=k.order())]])})
    ghi('tai lieu.sqlite', {'ho_so': ([('id', 'INT'), ('ten_file', 'NVARCHAR(200)'), ('noi_dung', 'VARBINARY(1000)')], [[i, f'ho so {i}.pdf', b'%PDF-1.7 abc'] for i in range(1, 6)]),
                                'trong': ([('id', 'INT'), ('sdt', 'VARCHAR(20)')], [])}, 'partial', 'db_part')
    b.path('hong.db').write_bytes(b'SQLite format 3\0' + bytes(r.randrange(256) for _ in range(5000)))
    b.done('hong.db', expect='skipped', reason='corrupt')


def main(seed, out, final=False, scan='', db=False):
    b = Bo(out, seed, final)
    if scan:
        bo_scan(b, scan == 'mo')
    if db:
        bo_db(b)
    for phan in () if scan or db else (bang_luong, khach_hang, hop_dong, ghi_chu, bay, sach, ten_file_co_du_lieu, ten_va_dia_chi, khong_doc_duoc):
        phan(b)
    (Path(out) / 'answers.json').write_text(json.dumps({'seed': seed, 'final': final, 'files': b.answers}, ensure_ascii=False, indent=1), encoding='utf-8')
    return b.answers


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')  # console Windows mặc định không in được tiếng Việt
    ap = argparse.ArgumentParser()
    ap.add_argument('--seed', type=int, required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--final', action='store_true')
    ap.add_argument('--scan', choices=['sach', 'mo'], default='')
    ap.add_argument('--db', action='store_true')
    a = ap.parse_args()
    dap_an = main(a.seed, a.out, a.final, a.scan, a.db)
    dem = {}
    for f in dap_an.values():
        for x in f['findings']:
            dem[x['kind']] = dem.get(x['kind'], 0) + 1
    print(f'{len(dap_an)} file, {sum(dem.values())} phát hiện đúng:', dem)
