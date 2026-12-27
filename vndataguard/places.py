"""Tên tỉnh, thành phố và các chữ chỉ cấp hành chính trong địa chỉ. Gồm cả tên trước và sau khi sáp nhập tháng 7/2025."""
import re

from .text import khong_dau

TINH = {khong_dau(x): x for x in '''An Giang|Bà Rịa - Vũng Tàu|Bà Rịa Vũng Tàu|Bạc Liêu|Bắc Giang|Bắc Kạn|Bắc Ninh|Bến Tre|Bình Dương|Bình Định|Bình Phước|Bình Thuận|Cà Mau|Cao Bằng|Cần Thơ|Đà Nẵng|Đắk Lắk|Đắk Nông
|Điện Biên|Đồng Nai|Đồng Tháp|Gia Lai|Hà Giang|Hà Nam|Hà Nội|Hà Tĩnh|Hải Dương|Hải Phòng|Hậu Giang|Hòa Bình|Hồ Chí Minh|Huế|Hưng Yên|Khánh Hòa|Kiên Giang|Kon Tum|Lai Châu|Lạng Sơn|Lào Cai|Lâm Đồng|Long An|Nam Định
|Nghệ An|Ninh Bình|Ninh Thuận|Phú Thọ|Phú Yên|Quảng Bình|Quảng Nam|Quảng Ngãi|Quảng Ninh|Quảng Trị|Sóc Trăng|Sơn La|Tây Ninh|Thái Bình|Thái Nguyên|Thanh Hóa|Thừa Thiên Huế|Thừa Thiên - Huế|Tiền Giang|Trà Vinh
|Tuyên Quang|Vĩnh Long|Vĩnh Phúc|Yên Bái|Sài Gòn'''.replace('\n', '').split('|')} | {'hcm': 'Hồ Chí Minh', 'hcmc': 'Hồ Chí Minh', 'hn': 'Hà Nội', 'tphcm': 'Hồ Chí Minh', 'dak lak': 'Đắk Lắk', 'ha noi city': 'Hà Nội'}
# trùng dạng họ tên nhưng là địa danh
LA_DIA_DANH = set(TINH) | set('phan thiet|phan rang|ha long|ha tien|cao lanh|chau doc|ha dong|vu quang|thai lan|ha lan|ly son|mai chau|mai son|lam ha|kim son|kim bang|phan rang thap cham|ho tay|ho guom|ho hoan kiem|ho chi minh'.split('|'))

CAP = r'phuong|xa|thi tran|quan|huyen|thi xa|thanh pho|tinh|ward|district|city|province|dac khu'
CAP_TAT = r'p\.?|x\.|q\.?|h\.|tx\.?|tp\.?|t\.|tt\.'
NHO = (r'so nha|nha so|so|sn|ngo|ngach|hem|kiet|duong|pho|dai lo|quoc lo|ql|tinh lo|thon|xom|ap|ban|buon|bon|lang|to dan pho|tdp|to|khu pho|kp\.?|khom|khu dan cu|kdc|khu do thi|kdt|khu cong nghiep|kcn|khu tap the|ktt|khu|chung cu'
       r'|toa nha|toa|block|can ho|can|phong|tang|lau|lo|street|road|st\.|rd\.')
TU_DIA_CHI = f'{NHO}|{CAP}|{CAP_TAT}'

_SO_NHA = r'(?:so )?\d{1,5}[A-Za-z]?(?:[/-]\d{1,5}[A-Za-z]?){0,4}(?![\w.]*\d)'  # 12, 12A, 12/3/4B
_HOA = r"(?:[A-Z][\w']*(?:-[A-Z0-9]\w*)?|\d{1,4}[A-Z]?)"
_MANH = rf'(?:(?i:(?<!\w)(?:{TU_DIA_CHI}))(?![a-z])\s*|{_SO_NHA}\s*|{_HOA}(?![a-z])\s*)'
THANH_PHAN = re.compile(rf'(?:{_MANH}){{1,9}}')
DAU = re.compile(rf'(?<![\w/.,:@-])(?:(?i:{NHO}|phuong|xa|thi tran)(?![a-z])\.?\s*(?=[A-Z\d])|{_SO_NHA}\s+(?=[A-Z]|(?i:{NHO})\s|\d{{1,2}}(?:/\d{{1,2}}\b|\s+(?i:thang)\b)))')
NGAN = re.compile(r'\s*,\s*|\s+-\s+')
_TAT = r'\b(?:p|x|q|h|tx|tp|t|tt)(?:\.|(?=\s?\d))'
CO_TU = re.compile(rf'\b(?:{NHO}|{CAP})\b|{_TAT}')
CO_CAP = re.compile(rf'\b(?:{CAP})\b|{_TAT}')
# "12 Kiện", "10 Tấn Gạo" là số lượng, không phải số nhà
DON_VI = set('cái chiếc kiện thùng tấn tạ kg bộ hộp gói chai lon xe người tháng ngày năm giờ phút triệu tỷ nghìn đồng mét km bao túi cuốn quyển máy đơn suất phần lần trang bản con'.split())
# Chữ gốc có dấu thì các chữ này phải đúng dấu mới là một phần của địa chỉ: "phố" chứ không phải "phó", "đường" chứ không phải họ "Dương"
_DUNG_DAU = {khong_dau(x.split('/')[0]): set(x.split('/')) for x in """đường phố phòng tổ ấp bản lô ngõ ngách hẻm kiệt làng quận xã tầng căn số thôn xóm phường tỉnh lầu tòa/toà buôn/buôn huyện khóm""".split()}


def bo_sai_dau(t):
    """t.pd, trong đó chữ trùng dạng không dấu với "phố", "đường"... mà gốc là chữ khác thì đổi thành chữ vô nghĩa cùng độ dài."""
    if not t.co_dau and 'đ' not in t.low:
        return t.pd
    p = list(t.pd)
    for m in re.finditer(r'[a-z]+', t.kd):
        a, b = m.span()
        dung = _DUNG_DAU.get(m[0])
        if dung and (t.goc[a:b].lower() not in dung if t.co_dau else m[0] == 'duong' and t.low[a] == 'd'):
            p[a:b] = ('Z' if p[a].isupper() else 'z') + 'z' * (b - a - 1)
    return ''.join(p)
_TINH = re.compile(rf'(?:(?:tinh|thanh pho|tp\.?|t\.)\s*)?({"|".join(sorted(map(re.escape, TINH), key=len, reverse=True))})(?![a-z])')


def tinh_o(p, i):
    """Vị trí kết thúc của tên tỉnh bắt đầu tại i, hoặc None. "Điện Biên Phủ" không phải tỉnh Điện Biên."""
    m = _TINH.match(p.lower(), i)
    return m.end() if m and not re.match(' [A-Z]', p[m.end():]) else None


def co_tinh(v):
    return bool(re.search(rf'\b(?:{"|".join(map(re.escape, TINH))})\b', v))


def tinh_cuoi(v):
    """Tên có dấu của tỉnh nằm cuối địa chỉ."""
    chu = v.split()
    return next((TINH[k] for n in (4, 3, 2, 1) if (k := ' '.join(chu[-n:])) in TINH), '')
