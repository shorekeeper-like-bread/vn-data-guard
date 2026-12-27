"""Họ tên người Việt. Dựa vào nhãn, tiêu đề cột, cách xưng hô, danh sách họ và danh sách chữ hay dùng để đặt tên.

Tên một chữ ("chị Lan") không báo vì chưa đủ chỉ ra một người cụ thể.
"""
import re

from .. import keywords as kw
from ..places import LA_DIA_DANH, TU_DIA_CHI, co_tinh
from ..text import khong_d, khong_dau
from . import Hit

KIND, NAME, SHORT, WEIGHT = 'name', 'Họ tên', 'Tên', 1

# Họ có dấu. Chữ gốc có dấu thì phải khớp cả dấu: "Vũ" là họ, "Vụ" thì không.
_HO_MANH = set('Nguyễn Trần Lê Phạm Huỳnh Hoàng Phan Vũ Võ Đặng Bùi Đỗ Ngô Dương Trịnh Đinh Đoàn Trương Phùng'.lower().split())
_HO = _HO_MANH | set('''hồ lý đào vương lâm mai tô hà tạ thái châu cao quách lưu lương thạch kiều tăng từ triệu chu tống khổng nghiêm ninh thân mạc bạch bành cù doãn
    diệp đàm đồng đậu giang giáp hứa hàn kim khưu khương kha lại liêu lục lữ lò lường ma mã mạch nông nhan nhữ phí phó quàng sầm tiêu tòng tôn thiều thẩm trang trình ung uông
    ưng vi viên giàng thào sùng hạng cầm hầu đèo đới âu bế chử chung danh dư điền hạ hoa khuất lãnh lầu lỗ ngụy ngân nhâm phương tưởng vừ trà cung quan sơn văn hồng tiết lăng vàng la'''.split())
_HO_TRON, _HO_MANH_TRON = ({khong_dau(h) for h in ds} for ds in (_HO, _HO_MANH))
# Chữ hay dùng làm tên đệm và tên, không dấu. Chỉ cần khi không có nhãn nào nói đây là tên người.
_CHU_TEN = set('''a an anh ai ân au bac bach bang bao be bich binh boi bon buu ca cam can canh cat chau chi chien chieu chinh chuc chung chuong chuyen co con cong cu cuc cuong da dai dan dang danh dao dat dau
    di dich diem dien diep dieu dinh do doan doanh don dong du duc dung duong duy duyen en gam gia giac giang giao giap gioi ha hai han hang hanh hao hau hien hiep hieu hoa hoai hoan hoang hoat hoe hoi hong hop hue hung huan
    huong huu huy huyen huynh ich ke kha khai khang khanh khai khac khiem khiet khoa khoi khue khuong khuyen kien kiet kieu kim ky la lac lai lam lan lang lanh le lich lien lieu linh loan loc loi long luan luat luc luong luu luy ly
    mai man manh mau mi minh mo mong my nam nang nga ngan nghi nghia nghiem nghiep ngo ngoan ngoc nguyen nguyet nhan nhat nhi nhien nhu nhuan nhung nhuong ninh nu nuong oanh pha phan phat phi phong phu phuc phung phuoc phuong
    quan quang que qui quoc quy quyen quyet quynh sam san sang sao sau sen si sinh song son su suong sy tai tam tan tao thach thai tham than thang thanh thao the theu thi thien thiep thiet thieu thinh thinh tho thoa thoai thoi thom thong thu thua
    thuan thuc thuong thuy thuyen thy tien tiep tin tinh toan toai toan ton tra trac tram tran trang tri triet trieu trinh trong tru truc trung truong tu tuan tue tung tuoi tuong tuyen tuyet ty uy uyen van vi vien viet vinh vu vui vuong vy xuan xuyen y yen'''.split())
_DEM_RO = {'van', 'thi'}
# Có một trong các chữ này thì không phải tên người, dù đứng dưới cột "Khách hàng" hay sau "Người nhận:"
_KHONG = set('''cong ty tnhh cp ctcp dntn doanh nghiep tap doan cua hang dai ly sieu thi chi nhanh phong ban bo phan to nhom kho van so uy hoi truong thpt thcs benh vien khach san nha may trung tam xuong
    va hoac cac nhung cho voi duoc khong chua da se theo tai khi neu day la gui nhan mua sam bill total group ltd co jsc corp company inc shop store khach le nhan vien ke toan giam doc quan ly bao ve'''.split()) - _CHU_TEN
_TO_CHUC = re.compile(r'\b(?:cong ty|tnhh|co phan|ctcp|dntn|doanh nghiep|tu nhan|tap doan|cua hang|dai ly|sieu thi|nha hang|khach san|tiem|shop|thpt|thcs|tieu hoc|mam non|dai hoc|cao dang|benh vien|phong kham|nha thuoc|nha sach|nha may|xuong'
                      r'|trung tam|chi nhanh|ngan hang|cong vien|quang truong|san bay|ben xe|tuong dai|giai thuong|thuong hieu|group)(?:\s+(?:mtv|mot thanh vien|sx|tm|dv|xd|xnk|va|&|so|thuong mai|dich vu|san xuat|xay dung|dau tu|tnhh|co phan|cp|tu nhan)){0,6}\s*$')
_TO_CHUC_CO_DAU = re.compile(r'\b(?:chợ|cầu|quán|ga|quỹ|nhóm|hãng|trường|hàng)\s*$')  # bỏ dấu thì trùng "cho", "quản", "trưởng"
_TRONG_CUM = re.compile(r'\b(?:cong ty|tnhh|ctcp|cp|co phan|thuong mai|xa hoi)\b')  # "CONG TY TNHH THUONG MAI GIA DUNG"
_SO_NHA = re.compile(rf'(?:\d[a-z]?|(?<!\bho )\b(?:{TU_DIA_CHI})\.?)\s*$')  # "số" thì phải, "hồ sơ" thì không
_MO_CAU = set('nho theo gui goi giao chao nhan moi bao cho hoi khach gap cam on la va cung voi tu cua do them thay'.split())  # "Nhờ Huỳnh Lan", "Gọi Lê Tuấn"
_NHAN_VAT = set('''ho chi minh|le quy don|nguyen trai|tran hung dao|ly thuong kiet|nguyen hue|le loi|phan chu trinh|phan boi chau|vo thi sau|nguyen du|le lai|ngo quyen|dinh tien hoang|le thanh ton|le thanh tong|nguyen thi minh khai|vo van kiet
    |ton duc thang|nguyen van linh|le hong phong|tran phu|ha huy tap|nguyen tri phuong|hoang dieu|hoang hoa tham|phan dinh phung|vo nguyen giap|pham van dong|le duan|nguyen van cu|hoang van thu|nguyen binh khiem|chu van an|ly thai to|tran quoc toan'''.replace('\n', '').replace('    ', '').split('|'))
# Cụm từ thường gặp trùng dạng họ tên khi viết hoa đầu chữ
_CUM_TU = '''lưu ý|vương quốc|từ điển|thị trường|vũ trụ|võ thuật|lý do|lý lịch|hồ sơ|đào tạo|chứng khoán|kim loại|kim cương|cao su|cao đẳng|cao cấp|đại học|tư vấn|lương thực|lương thưởng|an toàn|văn phòng|thanh toán|thanh lý|văn bản|văn hóa
    |báo cáo|bảo hiểm|bảo hành|hóa đơn|quảng cáo|tài khoản|tài sản|tài liệu|tài chính|trung tâm|thực tập|thực phẩm|hợp đồng|thông tin|thông báo|thành phố|thành viên|quốc gia|giáo dục|thể thao|vận hành|công nghệ|công tác|công trình|công việc|điện tử|tin học
    |chuyên môn|chi tiết|chi phí|lợi nhuận|sự kiện|an ninh|trang trí|trang bị|trang phục|trang thiết bị|trình độ|trình duyệt|hạ tầng|hà mã|sơn dầu|sơn nước|quản trị|quan hệ|quan trọng|gia lai|gia công|gia hạn|gia đình|đồng phục|đồng bộ|đồng hồ|đồng ý
    |điền thông|phương tiện|phương án|phương pháp|tiết kiệm|thái bình dương|lãnh đạo|danh mục|danh sách|cung cấp|cung ứng|từ thiện|tiêu chuẩn|tiêu dùng|trường hợp|dương lịch|âm lịch|việt nam|sản xuất|hướng dẫn|chương trình'''.replace('\n', '').replace('    ', '')
_CUM_CO_DAU, _CUM_KHONG_DAU = (re.compile(rf'\b(?:{x})\b') for x in (_CUM_TU, khong_dau(_CUM_TU)))
_XUNG_HO = re.compile(r'\b(?:ong|ba|anh|chi|co|chu|bac|em|chau|thay|di|cau|dong chi|d/c|mr|mrs|ms|miss)\s*[.:]?\s*$')
_TU = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")  # "NguyenVanA" trong tên file là ba chữ
_HOA = re.compile(r'[A-Z]')
_GIUA = re.compile(r"[ '\v]{0,2}")  # \v là chỗ worker nối hai dòng
_NGUON = {'in': 'có nhãn ngay trước', 'left': 'có nhãn ở ô bên trái', 'head': 'có tiêu đề cột phù hợp', 'prev': 'có nhãn ở dòng trên'}


def _la_ho(t, a, b, bang=_HO, tron=_HO_TRON):
    goc = t.goc[a:b].lower()
    return goc in bang if t.co_dau else khong_d(goc) in tron


def _cum(p):
    """Các chuỗi chữ viết hoa đứng liền nhau: [[(đầu, cuối), ...]]."""
    ra, truoc = [], None
    for m in _TU.finditer(p):
        if not _HOA.match(m[0]):
            truoc = None
        elif truoc is not None and _GIUA.fullmatch(p[truoc:m.start()]) and not ('\v' in p[truoc:m.start()] and len(ra[-1]) > 2 and m[0].lower() in _HO_MANH_TRON):  # hai dòng là hai người
            ra[-1].append(m.span())
            truoc = m.end()
        else:
            ra.append([m.span()])
            truoc = m.end()
    return ra


def _nhan(t, s, e):
    """(độ rõ, nguồn) của nhãn nói đoạn chữ này là tên người. Độ rõ 2: chắc chắn là người; 1: có thể là công ty."""
    truoc = t.kd[max(0, s - 70):s]
    if _XUNG_HO.search(truoc):
        return 1, 'in'
    if m := kw.NHAN_TEN_TRUOC.search(truoc):
        return 2 if kw.loai_nhan(m[1]) == 'name' else 1, 'in'
    if not re.search(r'\w', t.kd[:s]):
        if loai := t.ben_trai:
            return (2 if loai == 'name' else 1, 'left') if loai in ('name', 'name?') else None
        if loai := t.dong_tren:
            return (2 if loai == 'name' else 1, 'prev') if loai in ('name', 'name?') else None
    loai = t.cot_chu(s, e)
    return (2 if loai == 'name' else 1, 'head') if loai in ('name', 'name?') else None


def _gia_tri(p, tu):
    return ' '.join(p[a:b] for a, b in tu).lower()


def _hai_cot(t):
    """Cột "Họ đệm" và cột "Tên" đứng cạnh nhau: ghép lại thành một tên, báo ở ô họ đệm."""
    if not t.chu or not t.row or t.k + 1 >= len(t.row.cells) or t.cot_chu(0, len(t.pd)) != 'ho':
        return
    c = t.row.cells[t.k + 1]
    if kw.loai_nhan(khong_dau(c.text).strip()) not in ('name', 'name?') and t.chu.at(c.x0, c.x1, t.row.mode) in ('name', 'name?'):
        chu = re.findall(r'[a-z]+', t.kd) + re.findall(r'[a-z]+', khong_dau(c.text))
        if 2 <= len(chu) <= 6 and chu[0] in _HO_TRON and _KHONG.isdisjoint(chu[1:]):
            yield Hit(KIND, ' '.join(chu), 0, len(t.pd), 95, 'Đúng dạng họ tên, có tiêu đề cột phù hợp')


def find(t):
    p = t.pd
    if hai_cot := list(_hai_cot(t)):
        yield from hai_cot
        return
    roi = -1
    for cum in _cum(p):
        dau = p[slice(*cum[0])].lower()
        for i, (a, b) in enumerate(cum):
            tu = cum[i:]
            if a < roi or not 2 <= len(tu) <= 6 or not _la_ho(t, a, b):
                continue
            manh = _la_ho(t, a, b, _HO_MANH, _HO_MANH_TRON)
            if not manh and len(tu) > 2 and p[a:b].lower() in _MO_CAU and _la_ho(t, *tu[1], _HO_MANH, _HO_MANH_TRON):
                continue
            v = _gia_tri(p, tu)
            chu, e = v.split(), tu[-1][1]
            truoc = t.kd[:a]
            to_chuc = _TO_CHUC.search(truoc) or t.co_dau and _TO_CHUC_CO_DAU.search(t.goc[:a].lower())
            if v in LA_DIA_DANH or _TRONG_CUM.search(t.kd[cum[0][0]:e]) or e < len(p) and (p[e] == '@' or p[e].isdigit() and p[e - 1].islower() is False) or a and p[a - 1] in '@/\\':
                continue
            nhan = _nhan(t, a, e)
            if nhan:
                if _KHONG.isdisjoint(chu[1:]) and not (nhan[1] != 'in' and to_chuc):
                    yield Hit(KIND, v, a, e, 95 if nhan[0] == 2 else 90, f'Đúng dạng họ tên, {_NGUON[nhan[1]]}')
                    roi = e
                    break
                continue
            if t.cot_chu(a, e) == 'khac':  # cột tên sản phẩm, nhãn hiệu
                continue
            if _CUM_CO_DAU.search(t.goc[a:e].lower()) if t.co_dau else _CUM_KHONG_DAU.search(t.kd[a:e]):
                continue
            ten_quen = all(c in _CHU_TEN for c in chu[1:]) or chu[1] in _DEM_RO and _KHONG.isdisjoint(chu[1:])
            du_dai = 3 <= len(tu) <= 5 and (manh or not co_tinh(v)) or len(tu) == 2 and manh and (i == 0 or i == 1 and (dau in _MO_CAU or len(dau) < 4 and p[slice(*cum[0])].isupper())) and len(chu[1]) > 1
            if ten_quen and du_dai and v not in _NHAN_VAT and not to_chuc and not _SO_NHA.search(truoc):
                yield Hit(KIND, v, a, e, 70 if len(tu) > 2 else 55, 'Đúng dạng họ tên nhưng không có nhãn đi kèm')
                roi = e
                break
    yield from _theo_nhan(t)


def _theo_nhan(t):
    """Tên viết thường, hoặc không bắt đầu bằng họ Việt quen thuộc, nhưng có nhãn nói rõ là tên người."""
    p, kd = t.pd, t.kd
    cho = [(m.end(), 'in') for m in kw.NHAN_TEN.finditer(kd) if kw.loai_nhan(m[1]) == 'name']
    cho += [(m.end(), 'in') for m in re.finditer(r'\bho (?:va )?ten\s+(?=([a-z]+))', kd) if m[1] in _HO_MANH_TRON]
    dau = re.search(r'\w', kd)
    if dau and not cho:
        nhan = _nhan(t, dau.start(), len(kd))
        if nhan and nhan[0] == 2:
            cho = [(dau.start(), nhan[1])]
    for s, nguon in cho:
        het = re.search(rf'\b(?:{kw.NHAN_KE})\b', kd[s:s + 120])
        het = s + (het.start() if het else 120)
        m = re.match(r"\s*((?:[^\W\d_]+['.]?){1,2}(?: (?:[^\W\d_]+['.]?){1,2}){1,5})\s*(?=$|[,;(|/\d-]|\s{2})", p[s:het])
        if not m:
            continue
        a, b = s + m.start(1), s + m.end(1)
        chu = re.findall(r'[a-z]+', kd[a:b])
        if _KHONG.isdisjoint(chu) and ' '.join(chu) not in LA_DIA_DANH and (chu[0] in _HO_MANH_TRON or not kw.find(t.low[a:b]) and all(w[0].isupper() for w in p[a:b].split())):
            yield Hit(KIND, ' '.join(chu), a, b, 85, f'Hai chữ trở lên, {_NGUON[nguon]}')


def mask(v):
    return ' '.join(w[0].upper() + '*' * (len(w) - 1) for w in v.split())
