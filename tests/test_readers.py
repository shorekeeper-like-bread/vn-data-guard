"""Đọc đúng chỗ dễ sót và không coi file lạ là "sạch"."""
import io
import os
import shutil
import zipfile
from pathlib import Path

import docx as pydocx
import openpyxl
import pypdfium2 as pdfium
import pytest
from docx.oxml import parse_xml
from openpyxl.comments import Comment
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from vndataguard import readers, worker
from vndataguard.readers import anh, docx, pdf, plain, xlsx

KEY = b'k' * 32
C, P, P2 = '079090123456', '0901234567', '0912345678'
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def luu(ghi):
    b = io.BytesIO()
    ghi(b)
    return b.getvalue()


def tim(reader, data):
    return [(h.kind, h.value, noi) for h, noi in worker.find_all(reader(data, {})) if h.kind not in ('name', 'address')]


def sua_zip(data, **doi):
    """Thêm hoặc sửa phần trong gói Office. doi: tên phần (dùng __ thay /) -> hàm nhận nội dung cũ."""
    ra = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as cu, zipfile.ZipFile(ra, 'w') as moi:
        phan = {n: cu.read(n) for n in cu.namelist()}
        for ten, fn in doi.items():
            phan[ten] = fn(phan.get(ten, b''))
        for n, d in phan.items():
            moi.writestr(n, d)
    return ra.getvalue()


# ---------------------------------------------------------------- Excel

def test_xlsx_dinh_dang_so_sheet_an_va_ghi_chu():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f'KH {P}'
    ws.append(['x', 79090123456, 901234567, 84912345678])
    ws['B1'].number_format = '000000000000'
    ws['C1'].number_format = '0### ### ###'
    ws['D1'].number_format = '#,##0'
    ws['A1'].comment = Comment(f'SĐT {P2}', 'a')
    an = wb.create_sheet('An')
    an.sheet_state = 'veryHidden'
    an.append(['SĐT', 912345678])
    ten = 'Sheet "KH 090*****67"'
    assert tim(xlsx.rows, luu(wb.save)) == [
        ('phone', P, 'Tên sheet "KH 090*****67"'), ('cccd', C, f'{ten}, ô B1'), ('phone', P, f'{ten}, ô C1'),
        ('phone', P2, f'{ten}, ghi chú ô A1'), ('phone', P2, 'Sheet "An", ô B1')]


def test_xlsx_ghi_sai_vung_du_lieu_va_hop_van_ban():
    wb = openpyxl.Workbook()
    for i in range(3):
        wb.active.append([f'dòng {i}', P])
    a = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    xdr = 'xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"'
    data = sua_zip(luu(wb.save), **{
        'xl/worksheets/sheet1.xml': lambda x: x.replace(b'ref="A1:B3"', b'ref="A1"'),
        'xl/worksheets/_rels/sheet1.xml.rels': lambda x: b'<Relationships><Relationship Id="r1" Type="x/drawing" Target="../drawings/drawing1.xml"/></Relationships>',
        'xl/drawings/drawing1.xml': lambda x: f'<xdr:wsDr {xdr} {a}><xdr:sp><xdr:txBody><a:p><a:r><a:t>ĐT 0912</a:t></a:r><a:r><a:t>345678</a:t></a:r></a:p></xdr:txBody></xdr:sp></xdr:wsDr>'.encode()})
    kq = tim(xlsx.rows, data)
    assert [k[1] for k in kq] == [P, P, P, P2]
    assert kq[-1][2] == 'Sheet "Sheet", hộp văn bản'


# ---------------------------------------------------------------- Word

def test_docx_cho_hay_bi_bo_sot():
    d = pydocx.Document()
    p = d.add_paragraph('Hợp đồng')
    p._p.append(parse_xml(f'<w:del {W}><w:r><w:delText>SĐT cũ {P}</w:delText></w:r></w:del>'))
    p._p.append(parse_xml(f'<w:r {W}><w:instrText> HYPERLINK "mailto:an@example.com" </w:instrText></w:r>'))
    t = d.add_table(2, 3)
    t.cell(0, 0).merge(t.cell(0, 1)).text = 'Số CCCD'
    t.cell(0, 2).text = 'Ghi chú'
    t.cell(1, 1).text = '79090123456'
    trong = t.cell(1, 2).add_table(1, 2)
    trong.cell(0, 0).text, trong.cell(0, 1).text = 'STK', '12345678'
    d.sections[0].footer.paragraphs[0].text = f'Hotline {P2}'
    assert tim(docx.rows, luu(d.save)) == [
        ('phone', P, 'Đoạn 1'), ('email', 'an@example.com', 'Đoạn 1'), ('bank', '12345678', 'Bảng 1, hàng 2, cột 3'),
        ('cccd', C, 'Bảng 1, hàng 2, cột 2'), ('phone', P2, 'Chân trang')]


def test_docx_do_word_online_luu_va_trang_uoc_luong():
    d = pydocx.Document()
    d.add_paragraph('Trang đầu')
    d.add_paragraph().add_run().add_break(pydocx.enum.text.WD_BREAK.PAGE)
    d.add_paragraph(f'SĐT {P}')
    data = luu(d.save)
    than = zipfile.ZipFile(io.BytesIO(data)).read('word/document.xml')
    data = sua_zip(data, **{'word/document.xml': lambda x: b'<bo/>', 'word/document2.xml': lambda x: than,
                            '_rels/.rels': lambda x: x.replace(b'word/document.xml', b'word/document2.xml')})
    assert tim(docx.rows, data) == [('phone', P, 'Đoạn 3 (khoảng trang 2)')]


# ---------------------------------------------------------------- PDF

def ve(fn, **kw):
    def ghi(b):
        c = canvas.Canvas(b, pagesize=(595, 842), **kw)
        c.setFont('Helvetica', 11)
        fn(c)
        c.save()
    return luu(ghi)


@pytest.mark.parametrize('goc', [0, 90, 180, 270])
def test_pdf_xoay(goc):
    def fn(c):
        c.translate(300, 420)
        c.rotate(goc)
        c.drawString(0, 0, f'SDT {P}')
        c.drawString(0, -20, f'CCCD {C}')
    assert [k[1:] for k in tim(pdf.rows, ve(fn))] == [(P, 'Trang 1, dòng 1'), (C, 'Trang 1, dòng 2')]


def test_pdf_tieu_de_ngat_dong_va_dinh_nhau():
    def fn(c):
        for x, y, s in [(40, 700, 'Ho ten'), (150, 706, 'So tai'), (150, 694, 'khoan'), (260, 700, 'Can cuoc'), (311, 700, 'Dien thoai'),
                        (40, 670, 'Nguyen Van A'), (150, 670, '12345678'), (250, 670, '79090123456'), (322, 670, '901234567')]:
            c.drawString(x, y, s)
    # cột CCCD và điện thoại sát nhau như PDF xuất từ Excel, tiêu đề "Số tài khoản" canh giữa nên lệch dòng
    assert [k[:2] for k in tim(pdf.rows, ve(fn))] == [('bank', '12345678'), ('cccd', C), ('phone', P)]


def test_pdf_form_va_scan(tmp_path):
    def form(c):
        c.drawString(20, 604, 'So dien thoai')
        c.acroForm.textfield(name='a', x=110, y=600, width=200, height=20, value=P)
    assert [k[1] for k in tim(pdf.rows, ve(form))] == [P]
    anh = ImageReader(Image.new('L', (300, 420), 240))
    f = tmp_path / 'a.pdf'
    f.write_bytes(ve(lambda c: (c.drawImage(anh, 0, 0, 595, 842), c.drawString(20, 20, 'Scanned by CamScanner'))))
    assert (kq := worker.analyze(str(f), 'a.pdf', KEY))['reason'] == 'scan' and kq['status'] == 'skipped'


# ---------------------------------------------------------------- txt, csv

@pytest.mark.parametrize('ma', ['utf-8', 'utf-8-sig', 'utf-16', 'utf-16-le', 'cp1258'])
def test_bang_ma(ma):
    assert tim(plain.txt_rows, f'Ghi chú\r\nSố điện thoại: {P}'.encode(ma, 'ignore'))[0] == ('phone', P, 'Dòng 2')


def test_csv():
    assert tim(plain.csv_rows, f'sep=;\r\nTên;Số CCCD;ĐT\r\n"A;B";="{C}";901234567\r\n'.encode()) == [
        ('cccd', C, 'Dòng 3, cột 2'), ('phone', P, 'Dòng 3, cột 3')]


@pytest.mark.parametrize('chu', ['Điện thoại: (090)\n1234 567', 'Điện thoại: (090) \n1234 567', 'Điện thoại: 090.\n1234.567', 'Điện thoại: 0901\n234 567'])
def test_so_dien_thoai_bi_ngat_dong(chu):
    assert tim(plain.txt_rows, chu.encode()) == [('phone', P, 'Dòng 1')]


def test_dong_rat_dai():
    assert tim(plain.txt_rows, f'a\n\u200b\n||\nSĐT {P}'.encode()) == [('phone', P, 'Dòng 4')]  # dòng chỉ có ký tự ẩn
    assert [k[1] for k in tim(plain.txt_rows, (f'x{P} abc ' * 9000 + f'SĐT {P2}').encode())] == [P2]


# ---------------------------------------------------------------- giới hạn và lý do bỏ qua

def ly_do(tmp_path, ten, data):
    (tmp_path / ten).write_bytes(data)
    kq = worker.analyze(str(tmp_path / ten), ten, KEY)
    return kq['status'], kq['reason']


def test_ly_do_bo_qua(tmp_path, monkeypatch):
    wb = luu(openpyxl.Workbook().save)
    assert ly_do(tmp_path, 'a.txt', b'ab\0cd') == ('skipped', 'corrupt')
    assert ly_do(tmp_path, 'a.xlsx', readers.OLE + b'x' * 600) == ('skipped', 'corrupt')
    assert ly_do(tmp_path, 'b.xlsx', readers.OLE + 'EncryptedPackage'.encode('utf-16-le')) == ('skipped', 'password')
    assert ly_do(tmp_path, 'a.docx', wb) == ('skipped', 'corrupt')  # Excel đổi đuôi thành Word
    assert ly_do(tmp_path, 'a.zip', wb) == ('skipped', 'unsupported')
    assert ly_do(tmp_path, 'c.xlsx', wb) == ('ok', '')
    monkeypatch.setattr(readers, 'MAX_UNZIP', 1000)
    assert ly_do(tmp_path, 'c.xlsx', wb) == ('skipped', 'unzip_limit')
    monkeypatch.setattr(worker, 'MAX_FILE', 100)
    assert ly_do(tmp_path, 'c.xlsx', wb) == ('skipped', 'too_big')
    assert worker.analyze(str(tmp_path / 'khong co.txt'), 'khong co.txt', KEY)['reason'] == 'gone'


def test_phan_nhung_ben_trong_khong_bi_coi_la_sach(tmp_path):
    wb = openpyxl.Workbook()
    wb.active.title = 'KH'
    excel, word = luu(wb.save), luu(pydocx.Document().save)
    pivot = lambda nguon: {'xl/pivotCache/pivotCacheDefinition1.xml': lambda x: f'<p xmlns:r="r"><cacheSource><worksheetSource {nguon}/></cacheSource></p>'.encode()}  # noqa: E731
    con = ('partial', 'embedded')
    assert ly_do(tmp_path, 'a.docx', word) == ('ok', '')
    assert ly_do(tmp_path, 'a.docx', sua_zip(word, **{'word/embeddings/Microsoft_Excel_Sheet1.xlsx': lambda x: excel})) == con
    assert ly_do(tmp_path, 'a.xlsx', sua_zip(excel, **{'xl/externalLinks/externalLink1.xml': lambda x: b'<e><cell r="A1"><v>1</v></cell></e>'})) == con
    assert ly_do(tmp_path, 'a.xlsx', sua_zip(excel, **pivot('sheet="KH" ref="A1:B2"'))) == ('ok', '')
    assert ly_do(tmp_path, 'a.xlsx', sua_zip(excel, **pivot('name="Bang1"'), **{'xl/tables/table1.xml': lambda x: b'<table displayName="Bang1"/>'})) == ('ok', '')
    for nguon in ('sheet="Da xoa" ref="A1:B2"', 'name="Bang1"', 'sheet="KH" ref="A1:B2" r:id="rId1"'):
        assert ly_do(tmp_path, 'a.xlsx', sua_zip(excel, **pivot(nguon))) == con, nguon

    trang = ve(lambda c: c.drawString(20, 600, f'SDT {P}'))
    kem = pdfium.PdfDocument(trang)
    kem.new_attachment('luong.xlsx').set_data(excel)
    assert ly_do(tmp_path, 'a.pdf', trang) == ('ok', '') and ly_do(tmp_path, 'a.pdf', luu(kem.save)) == con
    ghim = pdfium.PdfDocument(trang)
    pdfium.raw.FPDFPage_CloseAnnot(pdfium.raw.FPDFPage_CreateAnnot(ghim[0], pdfium.raw.FPDF_ANNOT_FILEATTACHMENT))
    assert ly_do(tmp_path, 'a.pdf', luu(ghim.save)) == con
    xfa = b'%PDF-1.7\n1 0 obj<</Type/Catalog/Pages 2 0 R/NeedsRendering true/AcroForm<</Fields[]/XFA 4 0 R>>>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n' \
          b'3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 99 99]>>endobj\n4 0 obj<</Length 0>>stream\n\nendstream endobj\ntrailer<</Root 1 0 R/Size 5>>\n%%EOF'
    assert ly_do(tmp_path, 'a.pdf', xfa) == con


def test_file_khong_doc_duoc_van_bao_ten_file(tmp_path):
    ten = f'CCCD {C}.bmp'
    (tmp_path / ten).write_bytes(b'BM')
    kq = worker.analyze(str(tmp_path / ten), ten, KEY)
    assert (kq['status'], kq['reason']) == ('skipped', 'unsupported')
    assert [(f['kind'], f['masked'], f['place']) for f in kq['findings']] == [('cccd', '079*******56', 'Tên file')]


# ---------------------------------------------------------------- ảnh

DONG = ['Họ tên: Nguyễn Văn An', f'Số CCCD: {C}', f'Điện thoại: {P}', 'Địa chỉ: 12 Lê Lợi, phường 5, Đà Nẵng']


@pytest.fixture(scope='module')
def to_giay():
    im = Image.new('RGB', (1240, 1754), 'white')
    font = ImageFont.truetype(Path(worker.__file__).parent / 'fonts' / 'BeVietnamPro-Regular.ttf', 34)
    for i, d in enumerate(DONG):
        ImageDraw.Draw(im).text((120, 160 + 80 * i), d, 'black', font)
    return im


def anh_bytes(im, kieu='PNG'):
    return luu(lambda b: im.save(b, kieu, quality=85))


def phan_tich(tmp_path, ten, data):
    (tmp_path / ten).write_bytes(data)
    kq = worker.analyze(str(tmp_path / ten), ten, KEY)
    assert C not in str(kq) and P not in str(kq)
    return kq


def loai(kq):
    return [f['kind'] for f in kq['findings']]


@pytest.mark.parametrize('goc', [0, 90, 180, 270])
def test_anh_jpg_png(tmp_path, to_giay, goc):
    kq = phan_tich(tmp_path, 'a.jpg' if goc else 'a.png', anh_bytes(to_giay.rotate(goc, expand=True), 'JPEG' if goc else 'PNG'))
    assert (kq['status'], kq['reason']) == ('partial', 'ocr')
    assert [(f['kind'], f['place']) for f in kq['findings']] == [('name', 'Ảnh, dòng 1'), ('cccd', 'Ảnh, dòng 2'), ('phone', 'Ảnh, dòng 3'), ('address', 'Ảnh, dòng 4')]
    assert kq['findings'][1]['masked'] == '079*******56'
    assert all(f['confidence'] < 80 and 'đọc từ ảnh' in f['why'] for f in kq['findings'])


def test_pdf_scan_va_anh_trong_trang_co_chu(tmp_path, to_giay):
    anh = ImageReader(to_giay)
    scan = ve(lambda c: (c.drawImage(anh, 0, 0, 595, 842), c.showPage(), c.drawString(50, 700, 'Trang nay co lop chu, khong co gi dac biet ca, chi la chu thuong thoi.')))
    kq = phan_tich(tmp_path, 'a.pdf', scan)
    assert kq['reason'] == 'ocr' and loai(kq) == ['name', 'cccd', 'phone', 'address'] and kq['findings'][0]['place'] == 'Trang 1 (ảnh), dòng 1'
    lan = ve(lambda c: (c.drawString(50, 800, f'Hop dong lao dong so 12, dien thoai lien he cua cong ty: {P2}'), c.drawImage(anh, 50, 100, 420, 594)))
    kq = phan_tich(tmp_path, 'b.pdf', lan)
    assert loai(kq) == ['name', 'cccd', 'phone', 'address', 'phone'] and kq['findings'][-1]['place'] == 'Trang 1, dòng 1'
    # trang đã có lớp chữ đè lên ảnh (scan đã OCR sẵn) thì không đọc hai lần
    san = ve(lambda c: (c.drawImage(anh, 0, 0, 595, 842), [c.drawString(50, 760 - 40 * i, f'So CCCD: {C} dien thoai {P}') for i in range(3)]))
    assert loai(phan_tich(tmp_path, 'c.pdf', san)) == ['cccd', 'phone'] * 3


def test_anh_trong_word_excel(tmp_path, to_giay):
    d = pydocx.Document()
    d.add_picture(io.BytesIO(anh_bytes(to_giay)))
    d.add_picture(io.BytesIO(anh_bytes(Image.new('L', (40, 40)))))  # biểu tượng, không tính là ảnh chưa đọc
    kq = phan_tich(tmp_path, 'a.docx', luu(d.save))
    assert loai(kq) == ['name', 'cccd', 'phone', 'address'] and kq['findings'][0]['place'] == 'Ảnh 1, dòng 1' and kq['images'] == 0
    wb = openpyxl.Workbook()
    wb.active.append(['x'])
    wb.active.add_image(openpyxl.drawing.image.Image(io.BytesIO(anh_bytes(to_giay))))
    assert loai(phan_tich(tmp_path, 'a.xlsx', luu(wb.save))) == ['name', 'cccd', 'phone', 'address']


def test_anh_khong_doc_duoc_thi_khong_coi_la_sach(tmp_path, to_giay, monkeypatch):
    trang = Image.new('L', (1240, 1754), 235)
    nhoe = to_giay.convert('L').resize((124, 175)).resize((1240, 1754))
    for im in (trang, nhoe):
        kq = phan_tich(tmp_path, 'a.png', anh_bytes(im))
        assert (kq['reason'], kq['status'] != 'ok') == ('scan', True)
        d = pydocx.Document()
        d.add_picture(io.BytesIO(anh_bytes(im)))
        assert phan_tich(tmp_path, 'a.docx', luu(d.save))['images'] == 1
    assert phan_tich(tmp_path, 'a.jpg', b'\xff\xd8 hong')['reason'] == 'corrupt'
    assert phan_tich(tmp_path, 'a.png', anh_bytes(to_giay)[:9000])['reason'] == 'corrupt'
    monkeypatch.setattr(anh, 'DIEM_ANH', 1000)
    assert phan_tich(tmp_path, 'a.png', anh_bytes(to_giay))['reason'] == 'corrupt'


def test_doc_anh_khi_duong_dan_co_dau_tieng_viet(tmp_path, to_giay, monkeypatch):
    noi = tmp_path / 'Đạt Nguyễn'
    shutil.copytree(anh.DU_LIEU, noi)
    monkeypatch.setattr(anh, 'DU_LIEU', noi)
    monkeypatch.setattr(anh, '_api', None)
    cu = os.getcwd()
    assert 'cccd' in loai(phan_tich(tmp_path, 'a.png', anh_bytes(to_giay))) and os.getcwd() == cu


def test_moi_anh_doc_xong_bao_mot_nhip(tmp_path, to_giay):
    f, dem = tmp_path / 'a.pdf', []
    f.write_bytes(ve(lambda c: [(c.drawImage(ImageReader(to_giay), 0, 0, 595, 842), c.showPage()) for _ in range(3)]))
    kq = worker.analyze(str(f), 'a.pdf', KEY, seconds=0.5, nhip=lambda: dem.append(1))  # thời gian đọc ảnh không tính vào giới hạn của file
    assert len(dem) == 3 and kq['counts']['cccd'] == 3
