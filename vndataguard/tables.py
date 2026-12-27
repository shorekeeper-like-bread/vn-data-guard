"""Tìm xem một con số mang nhãn gì: từ khóa cùng câu, ô bên trái, tiêu đề cột, hay dòng trên."""
import re
from functools import cached_property
from typing import NamedTuple

from . import keywords as kw
from .text import co_dau, khong_d, plain

RO, YEU, TEN_NH = 3, 2, 1  # độ rõ của nhãn: rõ ràng, chung chung, chỉ có tên ngân hàng
_YEU = {kw.PHONE_YEU: kw.PHONE, kw.BANK_YEU: kw.BANK}
_LOAI = {kw.CCCD, kw.PHONE, kw.TAX, kw.BANK, kw.BHXH}
_BO_QUA = {kw.EMAIL, kw.NGAN_HANG, kw.COT, kw.KHAC_COT}

_DU_LIEU = re.compile(r'@|(?:\d\D{0,2}){5}')
_THANG = re.compile(r'(?<!\d)\d{1,2}[/.-]\d{4}(?!\d)')  # "Lương T05/2026" vẫn là tiêu đề
_SO_DAI = re.compile(r'\d[\d .()+-]{4,}\d')
_NGAY = re.compile(r'\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}')
_LIET_KE = re.compile(r'[\d\W_]*(?:(?:va|hoac|hay|or|and|so)[\d\W_]*)*')    # chỉ có số, dấu và chữ "và", "hoặc"
_LIEN_NHAN = re.compile(r'[\W_]*(?:(?:va|hoac|hay|or|and|so)[\W_]*)?')      # "CCCD/MST", "SĐT, Zalo"
# giữa nhãn và số chỉ có mấy chữ này thì nhãn nói thẳng về con số: "đơn hàng số ...", không phải "giao đơn hàng cho chị Lan ..."
_SAT = re.compile(r'[\W_]*(?:(?:so|la|ma|no|number|id|code|gtgt|vat|moi|cu|nay|sau|goc|bang|thang|nam|hien tai|ca nhan)[\W_]*)*')
_HET_CAU = re.compile(r'[;!?]|(?<=[a-zđ]{3})\.\s|[^\s:.-]\s*\n')
_DEM = re.compile(r'(?:[\d\W_]|\b(?:so|cac|loai|thong tin|danh sach|bang ke|tong|ma|ten|co|theo)\b)*')


_SAU_DAU = re.compile(r'(?:.*(?:[^\w\s]|\b(?:va|hoac|hay)\b))?\s*')  # "Anh Nam - SĐT", "Họ tên và SĐT"
_NOI_MO = re.compile(r'(?:[\d\W_]|\b(?:mo|tai|cn|pgd|chi nhanh|phong giao dich)\b)*')  # "Mở tại VCB", "CN Vietcombank Thủ Đức"
_CUOI_DONG = re.compile(r'[^\w@]*(?:[a-zđ]+[^\w@]*){0,2}')  # sau từ khóa còn nhiều nhất hai chữ


class Label(NamedTuple):
    kinds: frozenset  # loại dữ liệu mà nhãn nói tới; rỗng là nhãn của thứ khác (mã đơn, số tiền)
    level: int
    source: str       # 'in' cùng câu, 'left' ô bên trái, 'head' tiêu đề cột, 'prev' dòng trên
    near: bool = True  # nhãn nằm sát con số, không chỉ cùng câu

    def has(self, kind, level=YEU):
        return kind in self.kinds and self.level >= level

    def other(self, kind):
        """Nhãn nói rõ đây là thứ khác."""
        return self.level == RO and self.near and kind not in self.kinds


def _nhan(nhom, source, near=True):
    nhom = set(nhom)
    if ro := nhom & _LOAI:
        return Label(frozenset(ro), RO, source, near)
    if kw.KHAC in nhom or kw.KHAC_COT in nhom:
        return Label(frozenset(), RO, source)
    if yeu := {_YEU[k] for k in nhom if k in _YEU}:
        return Label(frozenset(yeu), YEU, source, near)
    return Label(frozenset({kw.BANK}), TEN_NH, source) if kw.NGAN_HANG in nhom else None


def _ap_dung(giua, k, n, xa):
    """Nhãn có áp dụng cho con số không, xét đoạn chữ nằm giữa nhãn và số. n là số chữ số."""
    giua = _NGAY.sub(' ', giua)
    dai = _SO_DAI.findall(giua)
    if dai:  # "SĐT: 0901234567 / 0912345678": áp dụng cho cả dãy nếu các số cùng độ dài
        return bool(_LIET_KE.fullmatch(giua)) and sum(ch.isdigit() for ch in dai[-1]) == n
    if '@' in giua or _HET_CAU.search(giua):
        return False
    if k == kw.KHAC:
        return bool(_SAT.fullmatch(giua))
    # nhãn yếu chỉ nói về con số đầu tiên sau nó: "Có TK 5111, 12345678"
    return len(giua) <= xa and not (k in _YEU and re.search(r'\d', giua))


def before(low, spans, s, n, source='in', xa=80):
    """Nhãn gần nhất đứng trước vị trí s."""
    nhom, moc, sat = [], s, True
    for a, b, k in reversed(spans):
        if b > s or k in _BO_QUA:
            continue
        if not nhom:
            if k == kw.NGAT or not _ap_dung(low[b:s], k, n, xa):
                return None
            sat = bool(_SAT.fullmatch(low[b:s]) or re.search(r'(?::|\bla|\bso)\s*$', low[b:s]) or _SO_DAI.search(low[b:s]))
        elif not _LIEN_NHAN.fullmatch(low[b:moc]):
            break
        nhom.append(k)
        moc = a
    return _nhan(nhom, source, sat)


def _la_nhan(low):
    """Ô này trông như một tiêu đề hoặc nhãn, không phải nội dung."""
    spans = kw.find(low) if len(low) <= 60 else []
    return bool(spans) and bool(_DEM.fullmatch(low[:spans[0][0]]))


class Columns:
    """Tiêu đề cột đang có hiệu lực của một bảng.

    Tiêu đề có thể gồm nhiều hàng: hai tầng ("Ngân hàng" trên "Số TK"), hoặc một cụm bị ngắt dòng
    ("Số tài / khoản"). Vì vậy gom các hàng liền nhau không có số, gặp hàng dữ liệu mới lập tiêu đề.
    """

    def __init__(self):
        self.heads = []     # [(trái, phải, nhãn)]
        self.cho = []       # [(số thứ tự, mode, [(trái, phải, chữ)])] các hàng có thể là tiêu đề
        self.co_so = False  # bảng đã có hàng dữ liệu
        self.roi = 0        # số dòng chữ thường liên tiếp vừa gặp

    def at(self, x0, x1, mode):
        h = max(self.heads, key=lambda h: min(x1, h[1]) - max(x0, h[0]), default=None)
        # trong PDF, chữ canh trái dưới tiêu đề canh giữa có thể lệch nhau vài điểm
        return h[2] if h and min(x1, h[1]) - max(x0, h[0]) > (0 if mode == 'grid' else -10) else None

    def feed(self, row):
        """Một hàng không chứa số cần xét."""
        cells = [(c, plain(c.text).lower()) for c in row.cells]
        if any(_DU_LIEU.search(_THANG.sub('', t)) for _, t in cells):
            return self.data(row)
        if self.cho and row.i != self.cho[-1][0] + 1:
            self._lap()
        self.cho = self.cho[-3:] + [(row.i, row.mode, [d for c, t in cells for d in self._doan(c, t)])]
        if row.mode == 'text':
            self.roi += 1
            if self.roi > 3:  # đã sang phần chữ thường, tiêu đề của bảng phía trên hết hiệu lực
                self.heads, self.co_so = [], False

    def data(self, row):
        self._lap()
        self.roi = 0
        self.co_so |= len(row.cells) > 1

    @staticmethod
    def _doan(c, t):
        """Hai tiêu đề nằm sát nhau trong PDF có thể dính thành một ô: tách theo từng từ khóa."""
        nhom = []
        for sp in kw.find(t) if c.xs else ():
            giua = t[nhom[-1][1]:sp[0]] if nhom else ''
            if nhom and not giua.isspace() and _LIEN_NHAN.fullmatch(giua):
                nhom[-1] = (nhom[-1][0], sp[1])
            else:
                nhom.append(sp[:2])
        return [(c.xs[a][0], c.xs[b - 1][1], t[a:b]) for a, b in nhom] if len(nhom) > 1 else [(c.x0, c.x1, t)]

    def _lap(self):
        """Lập tiêu đề từ các hàng đang chờ, nếu chúng đúng là tiêu đề."""
        khoi, self.cho = self.cho, []
        if not khoi:
            return
        luoi, hang = khoi[0][1] == 'grid', [h for _, _, h in khoi]
        biet = max(khoi, key=lambda k: sum(_la_nhan(t) for *_, t in k[2]))[2]
        n = sum(_la_nhan(t) for *_, t in biet)
        nhieu = [d for h in hang if len(h) > 1 for d in h]
        if not n or not nhieu and not luoi or self.co_so and nhieu and (n < 2 or n < 0.7 * len(biet)):
            return  # sau khi bảng đã có dữ liệu, một hàng như "B | chưa có | Đã chuyển khoản" không phải tiêu đề mới
        cot = []  # [trái, phải, [chữ từ trên xuống]]
        for h in hang:
            if len(h) == 1 and sum(_chong(h[0], d) for d in nhieu) > 1:
                continue  # dòng tên bảng trải trên nhiều cột
            moi = []
            for d in h:
                tren = [c for c in cot if _chong(c, d)]
                if luoi and not tren and len(cot) > 1 and len(h) > 1:  # ô gộp trong Excel chỉ có chữ ở ô đầu
                    tren = sorted((c for c in cot if c[0] < d[0]), key=lambda c: c[0])[-1:]
                gop = len(tren) == 1 and not luoi and sum(_chong(tren[0], k) for k in h) == 1
                moi.append([min(d[0], tren[0][0]) if gop else d[0], max(d[1], tren[0][1]) if gop else d[1], [t for c in tren[:1] for t in c[2]] + [d[2]]])
            cot = [c for c in cot if not any(_chong(c, d) for d in h)] + moi
        cu = [] if nhieu else [h for h in self.heads if not any(_chong(h, c) for c in cot)]
        self.heads, self.co_so = cu + [(a, b, self._nhan_cot(chu)) for a, b, chu in cot], False

    @staticmethod
    def _nhan_cot(chu):
        """Nhãn của một cột: cụm bị ngắt dòng trước, rồi đến tầng dưới, rồi tầng trên."""
        noi = ' '.join(chu)
        moc = [len(' '.join(chu[:i])) for i in range(1, len(chu))]
        ngat = [k for a, b, k in kw.find(noi) if any(a < m < b for m in moc)]
        tung = (_nhan((k for *_, k in kw.find(t)), 'head') for t in reversed(chu))
        return _nhan(ngat, 'head') or next((n for n in tung if n), None)


def _chong(a, b):
    return min(a[1], b[1]) > max(a[0], b[0])


class CotChu:
    """Cột nào của bảng là cột họ tên hoặc địa chỉ.

    Tách khỏi Columns vì bảng chỉ toàn chữ (lịch trực, sơ đồ tổ chức) không có hàng số nào để mốc tiêu đề.
    """

    def __init__(self):
        self.heads, self.truoc, self.roi = [], (None, []), 0  # [(trái, phải, loại)], (số thứ tự, các ô) của hàng trước

    def at(self, x0, x1, mode):
        h = max(self.heads, key=lambda h: min(x1, h[1]) - max(x0, h[0]), default=None)
        return h[2] if h and min(x1, h[1]) - max(x0, h[0]) > (0 if mode == 'grid' else -10) else None

    def them(self, row):
        if row.mode == 'grid' and any(_DU_LIEU.search(c.text) for c in row.cells):
            return  # hàng dữ liệu
        o = [d for c in row.cells for d in Columns._doan(c, plain(c.text).lower())]
        if row.mode == 'text':
            self.roi += 1
            if self.roi > 3:
                self.heads = []
        elif len(o) > 1 or row.mode == 'grid':
            self.roi = 0
        loai = [kw.loai_nhan(khong_d(t).strip()) for *_, t in o]
        if self.truoc[0] == row.i - 1 and row.mode == 'layout':  # "Họ và" trên, "tên" dưới
            for j, d in enumerate(o):
                tren = [t for t in self.truoc[1] if _chong(t, d)]
                if len(tren) == 1:
                    loai[j] = kw.loai_nhan(khong_d(f'{tren[0][2].strip()} {d[2].strip()}')) or loai[j]
        self.truoc = row.i, o
        if any(loai) and row.mode != 'text' and sum(bool(x) or _la_nhan(t) for x, (*_, t) in zip(loai, o)) > len(o) / 2 and not any(_DU_LIEU.search(t) for *_, t in o):
            self.heads = [h for h in self.heads if not any(_chong(h, d) for d in o)] + [(a, b, x) for (a, b, _), x in zip(o, loai)]


class Text:
    """Một ô hoặc một dòng, kèm những gì ở quanh nó. Detector chỉ làm việc với lớp này."""

    def __init__(self, text, row=None, k=0, cols=None, prev='', chu=None):
        self.plain = plain(text)
        self.low = self.plain.lower()
        self.pd, self.kd = khong_d(self.plain), khong_d(self.low)  # đ thành d, dùng cho tên và địa chỉ
        self.goc = self.plain if text.isascii() else co_dau(text, self.plain)
        self.co_dau = self.goc != self.plain  # chữ gốc có dấu, nên phân biệt được "Vũ" với "Vụ"
        self.chu = chu
        self.row, self.k, self.cols, self.prev = row, k, cols, prev
        self._nho = {}

    @cached_property
    def spans(self):
        return kw.find(self.low)

    @cached_property
    def ben_trai(self):
        """Loại nhãn của ô bên trái: 'name', 'name?', 'address'."""
        if not self.k or not self.row:
            return None
        t = khong_d(plain(self.row.cells[self.k - 1].text).lower()).strip()
        return kw.loai_nhan(t)

    @cached_property
    def dong_tren(self):
        t = khong_d(self.prev).rstrip()
        return kw.loai_nhan(t) if self.k == 0 and t.endswith(':') else None

    def cot_chu(self, s, e):
        if not self.chu or not self.row:
            return None
        c = self.row.cells[self.k]
        x0, x1 = (c.xs[s][0], c.xs[e - 1][1]) if c.xs else (c.x0, c.x1)
        return self.chu.at(x0, x1, self.row.mode)

    def label(self, s, e):
        """Nhãn chi phối con số ở [s, e)."""
        if s not in self._nho:
            self._nho[s] = self._tim(s, e, sum(ch.isdigit() for ch in self.low[s:e]))
        return self._nho[s]

    def whole(self, s, e):
        """Cả ô chỉ có con số này."""
        return not re.search(r'\w', self.low[:s] + self.low[e:])

    def cell_like(self, s, e, nhan):
        """Con số chiếm trọn một ô hoặc đứng sát nhãn, đủ chắc để thêm lại số 0 bị Excel làm mất."""
        sat = nhan.near if nhan.source in ('in', 'prev') else nhan.source == 'head' and self.row.mode == 'layout'
        return self.whole(s, e) or sat and self.loose(s, e) and not self.money(e)

    def money(self, e):
        """Sau con số là đơn vị tiền."""
        return bool(re.match(r' ?(?:đ|dong|đong|vnd|vnđ|₫|usd|trieu|ty|nghin)(?![a-z])', self.low[e:]))

    def _tim(self, s, e, n):
        if nhan := before(self.low, self.spans, s, n):
            return nhan
        trai = self._ben_trai(n)
        if trai and trai[1]:
            return trai[0]
        if self.cols and self.row:
            c = self.row.cells[self.k]
            x0, x1 = (c.xs[s][0], c.xs[e - 1][1]) if c.xs else (c.x0, c.x1)
            dau = self.cols.at(x0, x1, self.row.mode)
            # tiêu đề "Số tiền" không nói gì về con số nằm giữa một câu
            if dau and (dau.kinds and self.row.mode != 'text' or self.whole(s, e)):
                return dau
        if trai:
            return trai[0]
        if self.prev and self.k == 0 and s <= 15:  # "Số tài khoản:" xuống dòng rồi mới đến số
            spans = kw.find(self.prev)
            if spans and _CUOI_DONG.fullmatch(self.prev[spans[-1][1]:]):
                truoc = f'{self.prev} '
                return before(truoc + self.low[:s], spans, len(truoc) + s, n, 'prev', 40)
        return None

    def _ben_trai(self, n):
        """(nhãn, có dấu hai chấm) nếu ô bên trái là một nhãn."""
        if not self.k or not self.row:
            return None
        t = plain(self.row.cells[self.k - 1].text).lower().rstrip()
        spans, cham = kw.find(t), t.endswith(':')
        nhan = before(t, spans, len(t), n, 'left', 40 if cham else 3)
        if nhan and nhan.level > TEN_NH:
            if cham:
                return nhan, True
            # không có dấu hai chấm thì nhãn phải mở đầu ô: "Cước điện thoại", "Phí chuyển khoản" là nội dung
            truoc = t[:max(a for a, _, k in spans if k not in _BO_QUA)]
            if not re.search(r'\w', t[spans[-1][1]:]) and (not nhan.kinds or _DEM.fullmatch(truoc) or nhan.level == RO and _SAU_DAU.fullmatch(truoc)):
                return nhan, False
        # phiếu hai cột hay ghi thêm là số của ai: "STK nhận lương", "Số CCCD người đại diện"
        if not _la_nhan(t) or re.search(r'\d', t[spans[0][0]:]):
            return None
        nhom, cuoi = [], spans[0][0]
        for a, b, k in spans:
            if nhom and not _LIEN_NHAN.fullmatch(t[cuoi:a]):
                break
            nhom.append(k)
            cuoi = b
        nhan = _nhan(nhom, 'left')
        if not nhan or nhan.level < RO or re.match(r'\s*(?:[,;&+]|va\b)', t[cuoi:]):  # "Điện thoại, internet" là khoản chi
            return None
        if not nhan.kinds and not re.match(r'[\W\d]*(?:ma|so)\b', t):  # "Đơn hàng của chị Lan" vẫn có thể đi với số điện thoại
            return None
        # số tài khoản không có cấu trúc để kiểm tra: hạ xuống nhãn yếu để loại số tiền tròn nghìn
        return (nhan._replace(level=YEU) if kw.BANK in nhan.kinds else nhan), False

    def near_bank(self, s, e):
        """Có tên ngân hàng ngay cạnh con số, cùng ô hoặc ô kế bên."""
        for a, b, k in self.spans:
            giua = self.low[e:a] if a >= e else self.low[b:s]
            if k == kw.NGAN_HANG and len(giua) <= 30 and not re.search(r'\d', giua):
                return True
        if not self.row or not self.whole(s, e):
            return False
        ben = [plain(self.row.cells[j].text).lower() for j in (self.k - 1, self.k + 1) if 0 <= j < len(self.row.cells)]
        # "Vietcombank", "Nguyễn Văn A - VCB"; còn "Tiền gửi ngân hàng", "Trả nợ vay BIDV" thì số bên cạnh là số tiền
        return any(k == kw.NGAN_HANG and (_DEM.fullmatch(t[:a]) or _NOI_MO.fullmatch(t[:a]) or _SAU_DAU.fullmatch(t[:a])) for t in ben for a, _, k in kw.find(t))

    def loose(self, s, e):
        """Số đứng riêng, không phải một mẩu của mã, số thập phân hay đường dẫn."""
        nhan_sat = any(b <= s and s - b <= 4 and k in _LOAI | set(_YEU) for _, b, k in self.spans)
        truoc, sau = self.plain[max(0, s - 20):s], self.plain[e:e + 20]
        # "0901234567/2026" là mã; "0901234567/0912345678" là hai số
        if re.match(r'\w|@|[-/.]\d{1,8}(?!\d)', sau):
            return False
        # "KH-0901234567", "p/0901234567", "0.0901234567" là mã; "Nam-0901234567" là tên rồi đến số
        return nhan_sat or not re.search(r'(?:[^\W_]|#|[A-ZĐ\d][-_]|[^\W_][/.])$', truoc) or bool(re.search(r'\d{9}[-/.]$', truoc))
