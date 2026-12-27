"""Báo cáo PDF cho quản lý, tạo trong bộ nhớ. Chỉ lấy dữ liệu từ store nên không thể có giá trị gốc."""
import io
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path, PurePath
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, ListFlowable, Paragraph, SimpleDocTemplate, Spacer, Table

from . import risk
from .config import MAX_DB_ROWS, REASONS
from .detectors import ALL, BY_KIND

FONTS = Path(__file__).parent / 'fonts'
for _ten, _file in (('Chu', 'BeVietnamPro-Regular.ttf'), ('Dam', 'BeVietnamPro-SemiBold.ttf')):
    pdfmetrics.registerFont(TTFont(_ten, FONTS / _file))
pdfmetrics.registerFontFamily('Chu', normal='Chu', bold='Dam', italic='Chu', boldItalic='Dam')

RONG = A4[0] - 36 * mm
MAX_FILES, MAX_UNREAD = 30, 300
VAT = {'folder': 'file', 'db': 'bảng', 'may': 'file'}  # một mục của lần quét gọi là gì
MAU = {'cao': '#dc3c3d', 'tb': '#a87400', 'thap': '#59616d'}
_goc = ParagraphStyle('goc', fontName='Chu', fontSize=9.5, leading=14, textColor='#191919', spaceAfter=5)
KIEU = {
    'p': _goc,
    'o': ParagraphStyle('o', _goc, fontSize=8.5, leading=11.5, spaceAfter=0),
    'so': ParagraphStyle('so', _goc, fontSize=8.5, leading=11.5, spaceAfter=0, alignment=2),
    'phu': ParagraphStyle('phu', _goc, fontSize=8.5, leading=12, textColor='#59616d'),
    'h1': ParagraphStyle('h1', _goc, fontName='Dam', fontSize=19, leading=25, spaceAfter=4),
    'h2': ParagraphStyle('h2', _goc, fontName='Dam', fontSize=12.5, leading=17, spaceBefore=13, spaceAfter=5, keepWithNext=1),
    'to': ParagraphStyle('to', _goc, fontName='Dam', fontSize=18, leading=22, spaceAfter=0),
    'bao': ParagraphStyle('bao', _goc, backColor='#fff1cf', borderPadding=6, leftIndent=6, rightIndent=6, spaceBefore=14, spaceAfter=12),
}


def _p(chu, kieu='p'):
    return Paragraph(chu, KIEU[kieu])


def _so(n):
    return f'{n:,}'.replace(',', '.')


def ten_loai(d):
    """Tên loại ở giữa câu, không cho ngắt dòng bên trong."""
    return (d.NAME if d.NAME.isupper() else d.NAME[0].lower() + d.NAME[1:]).replace(' ', '\xa0')


def _luc(iso):
    return datetime.fromisoformat(iso).strftime('%H:%M ngày %d/%m/%Y')


def _ten(path):
    """Tên file đậm, thư mục ở dòng dưới. Tên quá dài được cắt giữa để một hàng không cao hơn trang giấy."""
    path = unicodedata.normalize('NFC', path).rstrip('\\')
    path = path if len(path) <= 300 else f'{path[:145]}…{path[-150:]}'
    thu_muc, _, ten = path.rpartition('\\')
    return f'<b>{escape(ten)}</b>' + (f'<br/><font color="#59616d">{escape(thu_muc)}</font>' if thu_muc else '')


def _muc(m):
    return f'<font color="{MAU[m]}"><b>{risk.TEN_MUC[m]}</b></font>'


def _bang(dau, hang, rong, so=(), cuoi=False):
    """so: các cột căn phải. cuoi: hàng cuối là hàng tổng."""
    kieu = [('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LINEBELOW', (0, 0), (-1, 0), 0.8, colors.HexColor('#747d8a')), ('LINEBELOW', (0, 1), (-1, -1), 0.4, colors.HexColor('#dfe4ea')),
            ('LEFTPADDING', (0, 0), (-1, -1), 4), ('RIGHTPADDING', (0, 0), (-1, -1), 4), ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]
    if cuoi:
        kieu.append(('LINEABOVE', (0, -1), (-1, -1), 0.8, colors.HexColor('#747d8a')))
        hang[-1] = [f'<b>{x}</b>' for x in hang[-1]]
    o = lambda h: [_p(str(x), 'so' if i in so else 'o') for i, x in enumerate(h)]  # noqa: E731
    return Table([o([f'<b>{x}</b>' for x in dau])] + [o(h) for h in hang], colWidths=[r * RONG for r in rong], repeatRows=1, style=kieu, hAlign='LEFT')


def _viec_nen_lam(o, r, v):
    """Gợi ý theo đúng những gì tìm thấy trong lần quét này."""
    co, viec = o['kinds'], []
    if o['levels'].get('cao'):
        viec.append(f'<b>Xử lý {_so(o["levels"]["cao"])} {v} mức Cao trước.</b> Với từng {v}, xác định ai phụ trách, còn cần dùng không và những ai đang mở được.')
    if 'cccd' in co:
        viec.append(f'<b>Rà {_so(co["cccd"][1])} {v} có số CCCD.</b> Chuyển về một nơi có phân quyền. Bản sao không còn dùng thì xóa theo quy trình của công ty.')
    if 'bank' in co:
        viec.append(f'<b>Giới hạn người mở {_so(co["bank"][1])} {v} có số tài khoản ngân hàng,</b> ví dụ chỉ kế toán và nhân sự phụ trách lương.')
    if r['mixed']:
        viec.append(f'<b>Tách hoặc che bớt cột trong {_so(r["mixed"])} {v} chứa từ ba loại dữ liệu trở lên</b> trước khi gửi cho người khác, chỉ giữ cột người nhận cần.')
    if 'phone' in co or 'email' in co:
        viec.append('<b>Không gửi danh sách có số điện thoại, email qua nhóm chat hoặc email chung.</b> Khi phải gửi, đặt mật khẩu và báo mật khẩu qua kênh khác.')
    if r['in_name']:
        viec.append(f'<b>Đổi tên {_so(r["in_name"])} {v} có dữ liệu cá nhân ngay trong tên{" file hoặc tên thư mục" if v == "file" else ""}.</b> Tên {v} hiện ra cả với người không mở được {v}.')
    if r['medium']:
        viec.append(f'<b>Xem lại {_so(r["medium"])} vị trí có độ tin cậy trung bình</b> trên giao diện công cụ và đánh dấu "nhận nhầm" nếu sai.')
    if o['partial'] + o['skipped']:
        viec.append(f'<b>Xử lý {_so(o["partial"] + o["skipped"])} {v} chưa đọc trọn vẹn</b> theo mục 5.')
    return viec + ['<b>Quét lại sau khi xử lý</b> để so với báo cáo này.']


def build(store, scan):
    """Nội dung file PDF của một lần quét."""
    i, o = scan['id'], store.overview(scan['id'])
    v, la_db = VAT[scan['kind']], scan['kind'] == 'db'
    V, may = v.capitalize(), store.nguon(i)
    hong, may = [m for m in may if not m['started']], [m for m in may if m['started']]
    r, chua_doc = store.for_report(i), o['partial'] + o['skipped']
    theo_trong_so = sorted(ALL, key=lambda d: -d.WEIGHT)
    y = [_p('Báo cáo hỗ trợ rà soát dữ liệu cá nhân', 'h1'),
         _p(f'{"Database: " if la_db else "Thư mục: " if scan["kind"] == "folder" else ""}{escape(unicodedata.normalize("NFC", scan["root"]))}<br/>{"Gộp" if scan["kind"] == "may" else "Quét"} lúc {_luc(scan["started"])}. Lập báo cáo lúc {_luc(datetime.now().isoformat())}.', 'phu')]
    if scan['status'] != 'done':
        con = f', còn {_so(scan["total"] - o["files"])} trên {_so(scan["total"])} {v} chưa được quét' if scan['total'] > o['files'] else ''
        y.append(_p(f'<b>Lần quét này {"bị hủy" if scan["status"] == "cancelled" else "bị gián đoạn"} giữa chừng{con}.</b> Số liệu dưới đây chỉ gồm phần đã quét.', 'bao'))

    y.append(_p('1. Tóm tắt', 'h2'))
    if scan['kind'] == 'may':
        y.append(_p(f'Báo cáo gộp {_so(len(may))} kết quả quét từ các máy, danh sách ở mục 7.' + (f' <b>{_so(len(hong))} file kết quả không đọc được</b> nên máy tương ứng chưa có trong báo cáo.' if hong else '')))
    if o['found']:
        cao = o['levels'].get('cao', 0)
        y.append(_p(f'Công cụ xem {_so(o["files"])} {v} và tìm thấy {_so(o["found"])} vị trí có dữ liệu cá nhân trong {_so(o["risky"])} {v}. '
                    + (f'{_so(cao)} {v} ở mức rủi ro Cao, nên xử lý trước.' if cao else f'Không có {v} nào ở mức rủi ro Cao.')))
    else:
        y.append(_p(f'Công cụ xem {_so(o["files"])} {v} và không tìm thấy dữ liệu cá nhân trong các {v} đọc được.'))
    if chua_doc:
        y.append(_p(f'{_so(chua_doc)} {v} chưa đọc được trọn vẹn. Các {v} này <b>chưa được coi là sạch</b>, xem mục 5.'))
    o_so = [('Vị trí phát hiện', o['found'])] + [(f'{V} mức {ten}', o['levels'].get(m, 0)) for m, ten in risk.TEN_MUC.items()] + [(f'{V} chưa đọc trọn vẹn', chua_doc)]
    y.append(Table([[_p(_so(n), 'to') for _, n in o_so], [_p(t, 'phu') for t, _ in o_so]], colWidths=[RONG / 5] * 5, hAlign='LEFT', spaceBefore=4,
                   style=[('BOX', (0, 0), (-1, -1), 0.6, colors.HexColor('#dfe4ea')), ('LINEAFTER', (0, 0), (-2, -1), 0.6, colors.HexColor('#dfe4ea')), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                          ('BOTTOMPADDING', (0, 0), (-1, 0), 0), ('TOPPADDING', (0, 1), (-1, 1), 1)]))

    y.append(_p('2. Bảng rủi ro', 'h2'))
    y.append(_p(f'Số {v} chứa từng loại dữ liệu, chia theo mức rủi ro của {v}. Một {v} có thể chứa nhiều loại nên các cột không cộng thành hàng tổng.'))
    muc = list(risk.TEN_MUC)
    hang = [[d.NAME, *map(_so, o['kinds'].get(d.KIND, (0, 0))), *(_so(r['matrix'].get((d.KIND, m), 0)) for m in muc)] for d in theo_trong_so]
    hang.append(['Tất cả', _so(o['found']), _so(o['risky']), *(_so(o['levels'].get(m, 0)) for m in muc)])
    y.append(_bang(['Loại dữ liệu', 'Số vị trí', f'Số {v}', *(f'{V} mức {risk.TEN_MUC[m]}' for m in muc)], hang, (.24, .13, .13, .15, .2, .15), so=range(1, 6), cuoi=True))
    ct = risk.CONG_THUC
    nhan = lambda ds, dv: ', '.join(f'{t} {dv} ×{h:g}'.replace('.', ',') for t, h in ds)  # noqa: E731
    y += [Spacer(1, 6), _p(f'<b>Điểm của {v}</b> = tổng (trọng số loại × hệ số số lượng) × hệ số nhiều loại, tối đa 100. '
                           f'Trọng số: {", ".join(f"{ten_loai(d)} {d.WEIGHT}" for d in theo_trong_so)}. Hệ số số lượng: {nhan(ct["so_luong"], "giá trị khác nhau")}. Hệ số nhiều loại: {nhan(ct["nhieu_loai"], "loại")}. '
                           f'Mức: {", ".join(f"{h} {t} điểm" for t, h in ct["muc"])}. Trọng số do công cụ đặt để xếp thứ tự ưu tiên, không phải quy định pháp luật.', 'phu')]

    files, tong = store.risky(i, limit=MAX_FILES)
    y.append(_p(f'3. {V} cần xử lý trước', 'h2'))
    if files:
        y.append(_p(f'{_so(len(files))} {v} có điểm cao nhất trong {_so(tong)} {v} có dữ liệu cá nhân. Danh sách đầy đủ và từng vị trí nằm trên giao diện công cụ.' if tong > len(files) else f'Toàn bộ {_so(tong)} {v} có dữ liệu cá nhân, điểm cao xếp trước.'))
        y.append(_bang(['', V, 'Mức', 'Điểm', 'Số vị trí theo loại'],
                       [[n, _ten(f['path']), _muc(f['level']), f['score'], ', '.join(f'{ten_loai(BY_KIND[k["kind"]])}\xa0{_so(k["n"])}' for k in store.kinds(f['id']) if k['n'])] for n, f in enumerate(files, 1)],
                       (.05, .41, .13, .08, .33), so=(3,)))
    else:
        y.append(_p(f'Không có {v} nào.'))

    y.append(KeepTogether([_p('4. Gợi ý hành động', 'h2'), ListFlowable([_p(v) for v in _viec_nen_lam(o, r, v)], bulletFontName='Dam', bulletFontSize=9.5, leftIndent=16)]))

    y.append(_p(f'5. {V} chưa đọc trọn vẹn', 'h2'))
    y.append(_p(f'{_so(chua_doc)} {v} sau đây chưa được coi là sạch.' if chua_doc else f'Không có. Mọi {v} trong lần quét đều đọc được trọn vẹn.'))
    ds, tong = store.unread(i, MAX_UNREAD, bo_qua='unsupported')
    if ds:
        y.append(_bang([V, 'Lý do', 'Nên làm gì'], [[_ten(f['path']), *REASONS[f['reason']]] for f in ds], (.36, .24, .4)))
        if tong > len(ds):
            y.append(_p(f'Còn {_so(tong - len(ds))} {v} nữa, xem trên giao diện công cụ.'))
    if r['unsupported']:
        duoi = Counter(PurePath(p).suffix.lower() or 'không có đuôi' for p in r['unsupported']).most_common()
        ke = ', '.join(f'{escape(d)} ({_so(n)})' for d, n in duoi[:30]) + (f' và {_so(len(duoi) - 30)} định dạng khác' if len(duoi) > 30 else '')
        y += [Spacer(1, 6), _p(f'<b>{_so(len(r["unsupported"]))} file có định dạng chưa hỗ trợ:</b> {ke}. {REASONS["unsupported"][1]}')]

    y.append(KeepTogether([_p('6. Phạm vi và giới hạn', 'h2'), ListFlowable([_p(v) for v in filter(None, [
        'Báo cáo do công cụ lập tự động để hỗ trợ rà soát. Kết quả có thể bỏ sót hoặc nhận nhầm, không khẳng định doanh nghiệp đã tuân thủ pháp luật.',
        f'Chỉ tìm {len(ALL)} loại: {", ".join(map(ten_loai, theo_trong_so))}. Ngày sinh, hộ chiếu, dữ liệu sức khỏe và các loại khác không nằm trong báo cáo. Họ tên và địa chỉ nằm giữa câu, không có nhãn đi trước, dễ bị sót hơn.',
        f'Chỉ gồm các bảng mà tài khoản kết nối được quyền xem, tối đa {_so(MAX_DB_ROWS)} dòng đầu của mỗi bảng. Không đọc view, cột chứa ảnh hoặc file, và cột đã mã hóa.' if la_db else
        'Chỉ đọc file .docx, .xlsx, .pdf, .txt, .csv, .jpg, .png và database SQLite. Chữ trong ảnh và bản scan do máy đọc nên có thể sót hoặc sai vài chữ, nhất là ảnh mờ; chữ viết tay không đọc được.' + (f' Có {_so(o["images"])} ảnh trong {_so(o["image_files"])} file tài liệu không đọc được chữ.' if o['images'] else ''),
        r['marked'] and f'Người dùng đã đánh dấu {_so(r["marked"])} vị trí là nhận nhầm. Các vị trí này không tính vào điểm và báo cáo.',
        f'Công cụ chạy trên máy của doanh nghiệp, chỉ đọc {"dữ liệu" if la_db else "file"} và chỉ lưu giá trị đã che.'])], bulletType='bullet', leftIndent=12)]))

    if scan['kind'] == 'may':
        y += [_p('7. Các máy đã gộp', 'h2'), _p('Máy không có trong bảng là máy chưa gửi kết quả, không phải máy sạch.')]
        y.append(_bang(['Máy và thư mục', 'Quét lúc', 'File mức Cao', 'File chưa đọc trọn vẹn', 'Tổng số file'],
                       [[f'<b>{escape(m["may"])}</b><br/><font color="#59616d">{escape(unicodedata.normalize("NFC", m["root"])[:300])}</font>', _luc(m['started']), _so(m['cao']), _so(m['chua']), _so(m['files'])] for m in may]
                       + [[f'<b>{escape(m["may"])}</b>', 'Không đọc được', '', '', ''] for m in hong], (.4, .2, .12, .16, .12), so=(2, 3, 4)))

    def chan(c, doc):
        c.setFont('Chu', 8)
        c.setFillColor('#59616d')
        c.drawString(18 * mm, 11 * mm, 'VN Data Guard. Báo cáo hỗ trợ rà soát, không phải kết luận pháp lý.')
        c.drawRightString(A4[0] - 18 * mm, 11 * mm, f'Trang {doc.page}')

    ra = io.BytesIO()
    # lề trừ 6: khung chữ của reportlab tự thụt thêm 6 điểm mỗi bên
    SimpleDocTemplate(ra, pagesize=A4, leftMargin=18 * mm - 6, rightMargin=18 * mm - 6, topMargin=16 * mm, bottomMargin=19 * mm,
                      title='Báo cáo hỗ trợ rà soát dữ liệu cá nhân', author='VN Data Guard', creator='VN Data Guard', lang='vi-VN').build(y, onFirstPage=chan, onLaterPages=chan)
    return ra.getvalue()
