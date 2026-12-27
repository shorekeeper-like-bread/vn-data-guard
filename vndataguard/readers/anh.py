"""Đọc chữ trong ảnh bằng Tesseract, chạy ngay trong tiến trình con, không gửi đi đâu."""
import io
import os
import re
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageMath, ImageOps, ImageStat

from ..config import MAX_IMAGES
from ..text import plain
from . import Row, Skip, pdf

DU_LIEU = Path(__file__).resolve().parent.parent / 'ocr'
KIEU = ('JPEG', 'PNG', 'BMP', 'GIF', 'TIFF', 'WEBP')  # không mở WMF/EMF: Pillow nhờ Windows vẽ hộ
DIEM_ANH = 80_000_000   # A3 ở 600 dpi
GIAY = 60               # tối đa cho một lần đọc
TIN = 60                # độ chắc chắn trung bình dưới mức này thì coi như ảnh chưa đọc được
RONG = 595              # quy mọi ảnh về bề ngang trang A4 tính bằng point, như PDF
CO = 3000, 2800, 2400, 1.3  # cạnh dài hơn số đầu thì thu về số thứ hai, ngắn hơn số thứ ba thì phóng to
_api = None


def tu_anh(place):
    return place.startswith('Ảnh') or ' (ảnh)' in place[:20]


def _may():
    """Tesseract đã nạp dữ liệu tiếng Việt, dùng lại cho mọi ảnh."""
    global _api
    if not _api:
        os.environ['OMP_THREAD_LIMIT'] = '1'  # nhiều luồng không nhanh hơn mà chiếm hết CPU của người đang làm việc
        from tesserocr import OEM, PSM, PyTessBaseAPI
        cu = os.getcwd()
        os.chdir(DU_LIEU)  # Tesseract không mở được đường dẫn có dấu tiếng Việt, như C:\Users\Đạt
        try:
            _api = PyTessBaseAPI(path='./', lang='vie', psm=PSM.SPARSE_TEXT, oem=OEM.LSTM_ONLY)
        finally:
            os.chdir(cu)
    return _api


def _goc_lech(im):
    """Độ nghiêng của các dòng chữ: góc làm cho tổng độ đen từng hàng ngang chênh nhau nhiều nhất."""
    nho = ImageOps.invert(im.resize((500, max(1, im.height * 500 // im.width)), Image.BOX))

    def net(goc):
        hang = nho.rotate(goc, Image.BILINEAR).resize((1, nho.height), Image.BOX).tobytes()
        return sum((a - b) ** 2 for a, b in zip(hang, hang[1:]))
    tho = max(range(-6, 7), key=net)
    return max((tho + k / 5 for k in range(-4, 5)), key=net)


def chuan_bi(im):
    """Ảnh xám, vừa cỡ, nền sáng đều, chữ nằm ngang."""
    im = ImageOps.exif_transpose(im)
    if im.mode in ('RGBA', 'LA', 'P', 'PA'):  # chữ đen trên nền trong suốt
        im = im.convert('RGBA')
        im = Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im)
    im = im.convert('L')
    dai = max(im.size)
    lon, thu, nho, phong = CO
    k = thu / dai if dai > lon else phong if dai < nho else 1
    if k != 1:
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.BICUBIC, reducing_gap=2)
    nen = im.reduce(8).filter(ImageFilter.GaussianBlur(8)).resize(im.size)
    im = ImageMath.lambda_eval(lambda a: a['convert'](a['min'](a['a'] * 255 / (a['b'] + 1), 255), 'L'), a=im, b=nen)
    if ImageStat.Stat(ImageChops.difference(im, im.filter(ImageFilter.GaussianBlur(1)))).median[0] >= 4:  # nhiễu hạt nặng: Tesseract tưởng mỗi chấm là một chữ
        im = im.filter(ImageFilter.GaussianBlur(0.7))
    goc = _goc_lech(im)
    return im.rotate(goc, Image.BICUBIC, fillcolor=255) if abs(goc) > 0.1 else im


def _nhan_chu(im):
    """([(hướng, trái, phải, đáy, cao, chữ)] như lớp chữ PDF, độ chắc chắn trung bình)."""
    from tesserocr import RIL
    may, ra, diem, k = _may(), [], [], RONG / im.width
    may.SetImage(im)
    may.SetSourceResolution(200)
    try:
        if not may.Recognize(GIAY * 1000):
            return [], 0
        it = may.GetIterator()
        while it:
            chu, tin = (it.GetUTF8Text(RIL.WORD) or '').strip() if not it.Empty(RIL.WORD) else '', it.Confidence(RIL.WORD)
            if chu and (tin > 20 or re.search(r'\d|@', chu)):  # chữ rất mờ thì bỏ, nhưng số thì giữ để không sót
                trai, _, phai, day = it.BoundingBox(RIL.WORD)
                chan = it.Baseline(RIL.WORD)
                day = (chan[0][1] + chan[1][1]) / 2 if chan else day
                ra.append((0, trai * k, phai * k, -day * k, (it.RowAttributes()['row_height'] or 20) * k, _sua(chu)))
                diem += [tin] * len(chu)
            if not it.Next(RIL.WORD):
                break
    finally:
        may.Clear()
    return ra, sum(diem) / len(diem) if diem else 0


_SO = str.maketrans('OoSsIlB§', '00551188')
_DUOI = {'com', 'net', 'org', 'vn', 'edu', 'gov', 'info'}


def _noi(dong):
    """Email hay bị tách ở dấu _, @ và dấu chấm: "lan_ 90@", "abc@gmail com"."""
    ra = []
    for ch in dong:
        if ra and ch[1] - ra[-1][2] < 0.7 * ch[4]:
            a, b = ra[-1][5], ch[5]
            cham = '@' in a and '.' not in a.partition('@')[2] and b.lower() in _DUOI
            if cham or a[-1:] in '_@' or b[:1] in '_@':
                ra[-1] = (*ra[-1][:2], ch[2], *ch[3:5], a + '.' * cham + b)
                continue
        ra.append(ch)
    return ra


def _sua(chu):
    """Lỗi hay gặp: 8 thành §, 0 thành O giữa dãy số; @ thành (@, ) hoặc (¿; hai từ dính nhau."""
    if sum(s.isdigit() for s in chu) >= max(3, len(chu) / 2) and re.fullmatch(r'[\dOoSsIlB§().,+-]+', chu):
        return chu.translate(_SO)
    chu = re.sub(r'§(?=[\d§.,@-])|(?<=[\d_.,-])§', '8', chu)
    chu = re.sub(r'(?<=[a-z0-9])[(){}©®¿@]+[02]?(?=[a-z][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,}\.?$)', '@', chu)
    if '@' not in chu:
        chu = re.sub(r'(?<=[^\W\d_A-Z])(?=[A-ZĐ][^\W\d_A-Z])', ' ', plain(chu))
    return plain(chu)


def doc(im, info, co_san=0):
    """(các ô từng dòng, đọc được hay không). Ảnh nằm ngang hoặc lộn ngược thì tự xoay.

    co_san: số ký tự của dòng đóng dấu như "Scanned by..." nằm đè lên ảnh. Chỉ đọc được chừng đó thì ảnh vẫn là chưa đọc được.
    """
    dau = time.monotonic()
    im = chuan_bi(im)
    chu, tin = _nhan_chu(im)
    if tin < 65:  # ảnh sai chiều luôn dưới mức này
        cac = [(chu, tin)]
        for goc in (0, 90, 270, 180):
            cac.append(_nhan_chu(im.rotate(goc, expand=True) if goc else im.filter(ImageFilter.GaussianBlur(0.8))))
            if cac[-1][1] >= 65:
                cac = cac[-1:]
                break
        chu, tin = max(cac, key=lambda c: c[1] ** 2 * sum(len(x[5]) for x in c[0]))
    info['giay_anh'] = info.get('giay_anh', 0) + time.monotonic() - dau
    if info.get('nhip'):
        info['nhip']()
    return [pdf._o(_noi(d)) for d in pdf._dong(chu)], tin >= TIN and sum(len(c[5]) for c in chu) >= 4 + co_san


def mo(data):
    """Ảnh từ dữ liệu file, hoặc None nếu không đọc được."""
    try:
        im = Image.open(io.BytesIO(data), formats=KIEU)
        if im.width * im.height > DIEM_ANH:
            return None
        im.load()
        return im
    except Exception:  # Pillow ném đủ loại lỗi với ảnh hỏng
        return None


def dong(im, info, nhom, i, noi, co_san=0):
    """Row của một ảnh; ghi vào info ảnh này đọc được hay không."""
    cac_dong, duoc = doc(im, info, co_san)
    info['anh_doc' if duoc else 'images'] = info.get('anh_doc' if duoc else 'images', 0) + 1
    for n, o in enumerate(cac_dong, 1):
        yield Row('layout' if len(o) > 1 else 'text', nhom, i + n, o, lambda k, n=n: f'{noi}, dòng {n}')


def rows(data, info):
    """File .jpg, .png."""
    im = mo(data)
    if not im:
        raise Skip('corrupt')
    yield from dong(im, info, 0, 0, 'Ảnh')
    info.pop('images', 0)
    if not info.get('anh_doc'):
        raise Skip('scan')
    info['partial'] = 'ocr'


def trong_goi(z, info):
    """Ảnh chèn trong Word, Excel."""
    ten = sorted((n for n in z.namelist() if '/media/' in n), key=lambda n: [int(s) if s.isdigit() else s for s in re.split(r'(\d+)', n)])
    for so, n in enumerate(ten, 1):
        im = mo(z.read(n)) if so <= MAX_IMAGES and re.search(r'\.(jpe?g|png|bmp|gif|tiff?|webp)$', n.lower()) else None
        if im and min(im.size) < 60:  # biểu tượng, đường kẻ
            continue
        if im:
            yield from dong(im, info, n, 0, f'Ảnh {so}')
        else:
            info['images'] = info.get('images', 0) + 1
