"""Che dữ liệu cá nhân trong một đoạn chữ trước khi người dùng đem hỏi AI, rồi trả lại chữ gốc vào câu trả lời.

Khác với phần quét file, ở đây giá trị gốc nằm trong tiến trình chính vì phải trả lại được. Tất cả chỉ ở trong bộ nhớ
của một PhienChe: không ghi vào database, log hay file, mất khi người dùng bấm xóa hoặc đóng phần mềm.
"""
import re
from itertools import accumulate

from .detectors import BY_KIND
from .readers.plain import DAI, cat_dai, mot_dong
from .text import khong_d, plain
from .worker import find_all

GIOI_HAN = 200_000  # ký tự; dài hơn thì nhận diện mất nhiều giây
MA = {'cccd': 'CCCD', 'phone': 'SDT', 'email': 'EMAIL', 'bank': 'STK', 'tax': 'MST', 'name': 'TEN', 'address': 'DIACHI', 'khac': 'KHAC'}
_TEN_MA = '|'.join(MA.values())
# AI hay sửa nhẹ mã: thêm \ trước dấu gạch dưới, đổi hoa thường, bỏ ngoặc. Mã không ngoặc phải đúng nguyên dạng để "STK 1" không bị hiểu nhầm.
_MA = re.compile(rf'\\?\[\s*((?i:{_TEN_MA}))\s*\\?[_ -]\s*(\d+)(?:\\?_(\d+))?\s*\\?\]|(?<![A-Za-z0-9_])({_TEN_MA})\\?_(\d+)(?:\\?_(\d+))?(?![A-Za-z0-9_])')


def _ma(m):
    ten, so, dang = m[1] or m[4], m[2] or m[5], m[3] or m[6]
    return f'{ten.upper()}_{int(so)}' + (f'_{int(dang)}' if dang else '')


def _rows(text, o_dau):
    """Như reader file .txt, nhưng nơi tìm thấy là vị trí trong plain(text) thay cho số dòng. o_dau nhận vị trí của từng ô."""
    dau = 0
    for i, d in enumerate(text.split('\n'), 1):
        for s in cat_dai(plain(d)) if len(d) > DAI else (d,):
            if s.strip():
                r = mot_dong(i, s)
                if r.mode == 'grid':
                    cot = [0, *accumulate(len(plain(p)) + 1 for p in s.split(r.group))]
                    o = [dau + cot[c.x0] for c in r.cells]
                else:
                    o = [dau + c.x0 // 5 for c in r.cells]
                if o:
                    o_dau.append(o)
                    yield r._replace(place=lambda k, n=len(o_dau) - 1: (n, k))
            dau += len(plain(s))
        dau += 1


def _tim(text):
    """[(đầu, cuối, loại, giá trị)] trong plain(text)."""
    o_dau, dai, ra = [], [], []

    def rows():
        for r in _rows(text, o_dau):
            dai.append([len(plain(c.text)) for c in r.cells])
            yield r
    for h, (n, k) in find_all(rows()):
        s, het = o_dau[n][k], dai[n][k]
        # phát hiện nối sang dòng sau: phần dư nằm ở ô đầu của dòng đó
        ra.append((s + h.start, s + h.end if h.end <= het else o_dau[n + 1][0] + h.end - het - 1, h.kind, h.value))
    return ra


def _lap(kd, gia_tri):
    """(đầu, cuối, loại, giá trị) của mọi chỗ trong kd có giá trị đã biết, kể cả chỗ bộ nhận diện bỏ qua, ví dụ tên ở
    đầu thư lặp lại giữa câu. Dò một lượt cho tất cả, vì một bảng dán vào có thể có hàng nghìn giá trị."""
    chu, so, mail = {}, {}, {}
    for kind, value, goc in gia_tri:
        if kind == 'email':
            mail[goc.lower()] = kind, value
        elif kind in ('name', 'address', 'khac'):
            w = value.split()
            chu.setdefault(w[0], {})[tuple(w)] = kind, value
        else:
            so[re.sub(r'\D', '', goc)] = kind, value
    tu = [(m[0], *m.span()) for m in re.finditer(r'[^\W_]+', kd)]
    for i, (w, s, _) in enumerate(tu):
        for ca, loai in chu.get(w, {}).items():
            n = i + len(ca)
            if tuple(t[0] for t in tu[i:n]) == ca and all(tu[j + 1][1] - tu[j][2] <= 3 for j in range(i, n - 1)):
                yield s, tu[n - 1][2], *loai
    dai = max(map(len, so), default=0)
    for m in re.finditer(r'\d+(?:[ .-]\d+)*', kd):
        nhom = [(x[0], m.start() + x.start(), m.start() + x.end()) for x in re.finditer(r'\d+', m[0])]
        for i, (_, s, _) in enumerate(nhom):
            gop = ''
            for d, _, e in nhom[i:]:
                gop += d
                if len(gop) > dai:
                    break
                if gop in so:
                    yield s, e, *so[gop]
    for m in re.finditer(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+', kd):
        if m[0] in mail:
            yield *m.span(), *mail[m[0]]


class PhienChe:
    def __init__(self):
        self.goc, self.tra_loi = '', ''     # đoạn đang che; câu trả lời của AI đang khôi phục
        self.them, self.bo = [], {}         # chữ người dùng tự thêm; (loại, giá trị) người dùng bảo đừng che -> mã
        self._so, self._ma = {}, {}         # (loại, giá trị) -> số; (loại, giá trị, chữ gốc) -> mã
        self.chu, self._loai = {}, {}       # mã -> chữ gốc; mã -> (loại, giá trị)
        self._cuoi, self._dang = {}, {}     # loại -> số lớn nhất đã dùng; (loại, giá trị) -> số cách viết đã gặp
        self._thay, self._moc, self._tron, self._kd = [], [], '', ''

    def dat(self, text):
        self.goc = text
        tron = plain(text)
        self._tron, self._kd = tron, khong_d(tron.lower())
        self._moc = [i for i, ch in enumerate(text) for _ in plain(ch)]  # vị trí trong plain(text) -> vị trí trong chữ gốc
        self._thay = _tim(text)
        self.ket_qua()  # cấp mã ngay, để mã của đoạn trước giữ nguyên khi dán đoạn sau

    def them_chu(self, chu):
        """False nếu không có chữ nào trong đoạn khớp."""
        v = ' '.join(re.findall(r'[^\W_]+', khong_d(plain(chu).lower())))
        if not v or not self.goc or not any(_lap(self._kd, [('khac', v, v)])):
            return False
        if v not in self.them:
            self.them.append(v)
        return True

    def bo_che(self, ma):
        loai = self._loai.get(ma)
        if loai and loai[0] == 'khac':
            self.them = [v for v in self.them if v != loai[1]]
        elif loai:
            self.bo[loai] = ma

    def che_lai(self, ma):
        self.bo.pop(self._loai.get(ma), None)

    def _vi_tri(self, s, e):
        """Từ vị trí trong plain(text) sang vị trí trong chữ gốc, kể cả dấu tổ hợp đi theo chữ cuối."""
        a, b = self._moc[s], self._moc[e - 1] + 1
        while b < len(self.goc) and not plain(self.goc[b]):
            b += 1
        return a, b

    def _chu(self, s, e):
        return self.goc[slice(*self._vi_tri(s, e))]

    def _doan(self):
        """Các đoạn phải che trong plain(text), không chồng nhau, theo thứ tự."""
        ds = {}
        for s, e, kind, value in self._thay:
            if (kind, value) not in self.bo:
                ds[s, e] = kind, value
        biet = {(*loai, self._tron[s:e]) for (s, e), loai in ds.items()}
        co_dau = {self._chu(s, e).lower() for s, e in ds}
        for s, e, kind, value in _lap(self._kd, biet | {('khac', v, v) for v in self.them}):
            # "an bình" có thể chỉ là chữ thường gặp, nên tên ngắn phải viết hoa, tên một chữ phải đúng cả dấu
            tu = value.count(' ') + 1 if kind == 'name' else 9
            if tu > 2 or all(w[0].isupper() for w in self._tron[s:e].split()) and (tu > 1 or self._chu(s, e).lower() in co_dau):
                ds.setdefault((s, e), (kind, value))
        ra = []
        for (s, e), loai in sorted(ds.items(), key=lambda x: (x[0][0], -x[0][1])):
            if ra and s < ra[-1][1]:
                ra[-1][1] = max(ra[-1][1], e)  # chồng nhau thì che cả hai bằng một mã
            else:
                ra.append([s, e, *loai])
        return ra

    def _cap_ma(self, kind, value, chu, tranh):
        if (kind, value, chu) not in self._ma:
            so = self._so.get((kind, value))
            if so is None:
                so = self._cuoi.get(kind, 0) + 1
                while any(m.startswith(f'{MA[kind]}_{so}_') or m == f'{MA[kind]}_{so}' for m in tranh):
                    so += 1
                self._so[kind, value] = self._cuoi[kind] = so
            # cùng một người viết hai kiểu thì cùng số, khác đuôi, để AI vẫn biết là một mà vẫn trả lại đúng từng chữ
            dang = self._dang[kind, value] = self._dang.get((kind, value), 0) + 1
            ma = f'{MA[kind]}_{so}' + (f'_{dang}' if dang > 1 else '')
            self._ma[kind, value, chu], self.chu[ma], self._loai[ma] = ma, chu, (kind, value)
        return self._ma[kind, value, chu]

    def ket_qua(self):
        """(các mẩu của đoạn đã che, bảng đối chiếu). Mẩu: (chữ, có phải mã không). Bảng: [(tên loại, {mã: chữ gốc})]."""
        text = self.goc
        tranh = {_ma(m) for m in _MA.finditer(text)} - self.chu.keys()  # đoạn gốc có sẵn chữ giống mã thì không dùng lại mã đó
        manh, bang, cuoi = [], {}, 0
        for s, e, kind, value in self._doan():
            a, b = self._vi_tri(s, e)
            if a < cuoi:
                continue
            ma = self._cap_ma(kind, value, text[a:b], tranh)
            manh += [(text[cuoi:a], False), (f'[{ma}]', True)]
            bang.setdefault((kind, value), {})[ma] = text[a:b]
            cuoi = b
        manh.append((text[cuoi:], False))
        return [m for m in manh if m[0]], [(BY_KIND[k].NAME if k in BY_KIND else 'Bạn tự thêm', x) for (k, _), x in bang.items()]

    def da_che(self):
        return ''.join(chu for chu, _ in self.ket_qua()[0])

    def khoi_phuc(self, text):
        """(chữ đã trả lại, các mã lạ)."""
        la = []

        def thay(m):
            chu = self.chu.get(_ma(m))
            if chu is None:
                la.append(m[0])
                return m[0]
            return chu
        return _MA.sub(thay, text), list(dict.fromkeys(la))

