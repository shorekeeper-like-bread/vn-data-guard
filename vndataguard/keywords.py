"""Bảng từ khóa. Viết không dấu, chữ thường; khớp cả bản có dấu, viết liền và nối bằng _ - .

Nhóm quyết định ý nghĩa của con số đứng sau hoặc nằm dưới từ khóa. Cụm dài luôn thắng cụm ngắn,
nên "chủ tài khoản" không bị hiểu là "tài khoản".
"""
import re
from functools import lru_cache

CCCD, PHONE, EMAIL, BANK, TAX = 'cccd', 'phone', 'email', 'bank', 'tax'
BHXH = 'bhxh'            # mã BHXH: không phải điện thoại hay MST, nhưng có thể trùng số định danh
PHONE_YEU = 'phone?'     # "DT" không dấu có thể là doanh thu hoặc diện tích
BANK_YEU = 'bank?'       # "tài khoản" đứng một mình có thể là tài khoản kế toán hay tài khoản đăng nhập
NGAN_HANG = 'nganhang'   # tên ngân hàng: gợi ý số bên cạnh là số tài khoản
KHAC = 'khac'            # nhãn của thứ khác: mã đơn, số tiền, hợp đồng...
KHAC_COT = 'khac cot'    # như KHAC nhưng chỉ tin khi là tiêu đề cột, vì bỏ dấu thì trùng tên người: Tiến, Lương, Thương, Gia
NGAT = 'ngat'            # cụm có chứa từ khóa nhưng không phải nhãn của số
COT = 'cot'              # tiêu đề cột thường gặp, chỉ dùng để nhận ra hàng tiêu đề

_BANG = {
    CCCD: '''cccd|so cccd|cc cccd|can cuoc|the can cuoc|so the can cuoc|so can cuoc|can cuoc cong dan|cmnd|cmtnd|cmt|cm cc|chung minh nhan dan|chung minh thu
        |so cc|so dinh danh|so dinh danh ca nhan|ma dinh danh|ma dinh danh ca nhan|ma so dinh danh|ddcn|giay to tuy than|so giay to|giay to
        |citizen id|identity card|identity number|identity no|national id|id card|id number|personal id''',
    PHONE: '''sdt|so dien thoai|dien thoai|dien thoai di dong|dien thoai lien he|so đt|đt|đ t|đtdđ|dtdd|dt dd|di dong|so di dong|so may|may ban|hotline|duong day nong
        |zalo|viber|whatsapp|momo|lien he|so lien he|lien lac|so lien lac|fax|phone|phone number|phone no|telephone|tel|mobile|cell|cellphone|contact number''',
    PHONE_YEU: 'dt|so dt',
    EMAIL: 'email|e mail|mail|thu dien tu|hop thu|gmail',
    TAX: '''mst|ma so thue|ma thue|so thue|msdn|ma so doanh nghiep|ma doanh nghiep|ma so dn|dkkd|so dkkd|ma so kinh doanh|dang ky kinh doanh|dang ky doanh nghiep
        |tax code|tax id|tax no|tax number|tin number|vat number''',
    BANK: '''stk|so tk|so tai khoan|tai khoan so|tk so|tknh|tk nh|tk ngan hang|tai khoan ngan hang|tai khoan nhan luong|tk nhan luong|tai khoan nhan tien|tk nhan tien
        |tai khoan thu huong|tk thu huong|so tai khoan thu huong|tai khoan nhan|so tai khoan ngan hang|so tk ngan hang|account number|account no|acc no|acct no|a c|a c no|bank account''',
    BANK_YEU: 'tk|tai khoan|chuyen khoan|thong tin chuyen khoan|ck|account|atm|so atm|the atm|so the atm',
    NGAN_HANG: '''ngan hang|ten ngan hang|nh|bank|vietcombank|vcb|bidv|agribank|vbard|vietinbank|ctg|techcombank|tcb|mb|mb bank|mbbank|acb|vpbank|vp bank|sacombank|stb|hdbank|shb|vib
        |tpbank|tp bank|msb|maritime bank|ocb|scb|seabank|eximbank|lpbank|lienvietpostbank|abbank|bac a bank|bacabank|nam a bank|namabank|pvcombank|vietabank|viet a bank|baoviet bank
        |kienlongbank|saigonbank|pgbank|ncb|bvbank|gpbank|vrb|hsbc|shinhan bank|shinhan|woori bank|uob|citibank|cimb|public bank|vikki bank|mbv|cake|timo''',
    BHXH: 'bhxh|bao hiem xa hoi|ma so bhxh|so bhxh|so so bhxh|bhyt|bao hiem y te|the bhyt|so the bhyt',
    KHAC: '''don hang|ma don hang|so don hang|ma don|order|order id|order no|order number|van don|ma van don|ma buu gui|buu gui|ma kien|tracking|tracking no|tracking number|shipment
        |hoa don|so hoa don|hoa don so|ma hoa don|invoice|invoice no|chung tu|so chung tu|bien lai|phieu thu|phieu chi|phieu xuat|phieu nhap|so phieu|ma phieu|receipt
        |giao dich|ma giao dich|ma gd|so gd|so giao dich|ma tham chieu|so tham chieu|ma tra cuu|transaction|transaction id|reference|ref|trace|session|request|batch|job|but toan|so but toan
        |ma hang|ma san pham|ma sp|ma vach|ma vat tu|ma tai san|ma lo|so lo|lot|sku|barcode|qr|seri|so seri|serial|serial number|imei|model|part number
        |ma khach hang|ma kh|ma so khach hang|ma nhan vien|ma nv|msnv|ma so nhan vien|ma hoc vien|ma sinh vien|mssv|ma ho so|so ho so|ma benh nhan|ma thanh vien
        |so the|ma the|the thanh vien|the tin dung|tk no|tk co|tk doi ung|so hieu tai khoan|tai khoan ke toan|card number|ho chieu|so ho chieu|passport|visa|giay phep|giay phep lai xe|so giay phep|gplx|bang lai|bien so|bien kiem soat|so khung|so may xe
        |hop dong|so hop dong|hop dong so|so hd|ma hop dong|contract|contract no|phu luc|quyet dinh|so quyet dinh|so qd|cong van|so cong van|to trinh|bien ban|thua dat|so to|so thua
        |so tien|tong tien|thanh tien|tien hang|tong cong|tong gia tri|gia tri|don gia|chi phi|doanh thu|doanh so|loi nhuan|thu nhap|muc luong|tien luong|thuc linh|thuc nhan|phu cap|tien thuong
        |phu cap dien thoai|tien dien thoai|tam ung|du no|cong no|so du|so du tai khoan|han muc|khau tru|thue suat|tien thue|amount|total|price|revenue|salary|balance|qty|so luong|khoi luong|dien tich|ma''',
    KHAC_COT: 'tien|gia|luong|luong co ban|thuong|bill|debit|credit|phat sinh|phat sinh no|phat sinh co|ps no|ps co|ghi no|ghi co|dau ky|cuoi ky',
    NGAT: '''chu tai khoan|chu tk|ten tai khoan|ten tk|loai tai khoan|tai khoan dang nhap|noi dung chuyen khoan|noi dung ck|ngay chuyen khoan|the dien thoai|cuoc dien thoai|account name|account holder|bank name''',
    COT: '''stt|tt|no|ho ten|ho va ten|ten|ten khach hang|khach hang|ten nhan vien|nhan vien|ten nguoi mua|nguoi mua|full name|name|customer|employee|dia chi|address|ngay|ngay sinh|nam sinh|date|dob
        |gioi tinh|gender|chuc vu|chuc danh|bo phan|phong|don vi|cong ty|company|ghi chu|note|noi dung|dien giai|mo ta|description|san pham|ten hang|ten thiet bi|dvt|que quan|noi cap|ngay cap
        |chi nhanh|thang|nam|hang|ky hieu|trang thai|status|lien ket|website|nguoi lien he|nguoi nhan|nguoi dai dien|phong ban''',
}
# --- nhãn của tên người và địa chỉ, viết không dấu, đ thành d. "name?" có thể là tên người hoặc tên công ty
_PHU = r'(?: (?!la\b)[a-z]+){0,3}'
_TEN_RO = (rf'ho(?: va)? ten{_PHU}|ten (?:day du|nhan vien|nguoi|hoc sinh|hoc vien|sinh vien|ung vien|benh nhan|chu ho|chu the|chu tai khoan|chu tk|thanh vien|cong nhan|can bo|giao vien|phu huynh|toi la|toi){_PHU}'
           rf'|toi ten|toi ten la|ho ten|nguoi (?!dung\b|dan\b|viet\b|tieu dung)[a-z]+{_PHU}|chu ho|nhan vien(?: [a-z]+){{0,2}}|ung vien|hoc vien|hoc sinh|sinh vien|benh nhan'
           rf'|thu ky|chu tri|giam doc|tong giam doc|pho giam doc|ke toan truong|ke toan|thu kho|thu quy|tai xe|full ?name|employee(?: name)?|contact(?: name| person)?|first name|patient(?: name)?')
_TEN_MO = (r'ten|ten khach(?: hang)?|khach hang|khach|name|customer(?: name)?|account (?:name|holder)|chu tai khoan|chu tk|chu the|ten tai khoan|ten tk|(?:nguoi )?dai dien(?: [a-z]+){0,3}|ben [ab]|ben (?:mua|ban|thue|cho thue|vay|giao|nhan)'
           r'|nguoi thu huong|don vi thu huong|kinh gui|nguoi gui|nguoi nhan')
_DIA_CHI = (r'(?:so )?dia chi(?! (?:ip|mac|web|website|email|mail|url|truy cap|mang)\b)(?: (?!la\b)[a-z]+){0,4}|dc|d/c|noi (?:o|cu tru|thuong tru|tam tru|dang ky|giao|nhan)(?: [a-z]+){0,3}|cho o(?: [a-z]+){0,2}|ho khau(?: thuong tru)?|hktt|dkhktt|thuong tru(?: tai)?|tam tru(?: tai)?'
            r'|cu tru tai|cu ngu tai|hien o(?: tai)?|dang o tai|tru so(?: chinh)?|que quan|nguyen quan|noi sinh|address|home address|residence')
_HO_DEM = r'ho|ho (?:va )?(?:ten )?(?:dem|lot)(?: [a-z]+){0,2}|last name|surname'  # họ và tên nằm ở hai cột
_KET = r'(?:\s*\([^)]*\))?\s*(?::|=|\bla\b:?)\s*'
NHAN_TEN = re.compile(rf'(?<![a-z])({_TEN_RO}|{_TEN_MO}){_KET}')
NHAN_TEN_TRUOC = re.compile(rf'(?<![a-z])({_TEN_RO}|{_TEN_MO})(?:{_KET}|\s*-\s+|\s+)$')
NHAN_DIA_CHI = re.compile(rf'(?<![a-z])({_DIA_CHI})(?:{_KET})')
NHAN_DIA_CHI_TRUOC = re.compile(rf'(?<![a-z])({_DIA_CHI})(?:{_KET}|\s*-\s+|\s+)$')
NHAN_KE = 'sdt|so dt|dt|dien thoai|so dien thoai|tel|phone|mobile|email|mail|cccd|cmnd|so cccd|mst|ma so thue|stk|so tk|so tai khoan|sinh ngay|ngay sinh|nam sinh|dia chi|chuc vu|gioi tinh'
_LOAI_NHAN = [(loai, re.compile(rf'[\W\d_]*(?:{mau})(?:\s*\([^)]*\))?[\W_]*')) for loai, mau in (('ho', _HO_DEM), ('name?', _TEN_MO), ('address', _DIA_CHI), ('name', _TEN_RO))]


_HANG_HOA = re.compile(r'(?:ten |ma )?(?:san pham|hang hoa|hang|mat hang|thiet bi|vat tu|tai san|nhan hieu|thuong hieu|hang san xuat|nha san xuat|model|dich vu|mon|product|brand|item)(?: [a-z]+){0,2}')


_TU_DAU = re.compile(r'[\W\d_]*([a-z]+)')
_MO_NHAN = set('''ho last surname ten toi nguoi chu nhan ung hoc sinh benh thu giam tong pho ke tai full employee contact first patient khach name customer account dai ben don kinh so dia dc d noi cho hktt dkhktt
    thuong tam cu hien dang tru que nguyen address home residence san hang mat thiet vat nha hieu model dich mon product brand item ma fullname employee'''.split())


@lru_cache(4096)
def loai_nhan(kd):
    """Cả đoạn chữ là nhãn của tên người ('name', hoặc 'name?' nếu có thể là công ty) hay địa chỉ ('address'); 'ho' là cột họ đệm; 'khac' là hàng hóa."""
    if len(kd) > 60 or not (m := _TU_DAU.match(kd)) or m[1] not in _MO_NHAN:
        return None
    return next((loai for loai, mau in _LOAI_NHAN if mau.fullmatch(kd)), 'khac' if _HANG_HOA.fullmatch(kd) else None)


_NOI = re.compile(r'[ \n_./-]+')
_TU = re.compile(r'(?<![0-9a-zđ])[a-zđ]+')  # "66ac6455" không chứa từ nào; "sdt0901..." thì có
_TRA, _DAI = {}, {}  # cụm -> nhóm; từ đầu cụm -> số từ tối đa
for _nhom, _ds in _BANG.items():
    for _cum in re.split(r'\s*\|\s*', _ds.strip()):
        _lien = _cum.replace(' ', '')  # "sodienthoai" trong tiêu đề xuất từ phần mềm; bỏ qua cụm quá ngắn như "a c"
        for _k in (_cum, _lien) if len(_lien) > 3 else (_cum,):
            assert _TRA.setdefault(_k, _nhom) == _nhom, f'"{_k}" nằm ở hai nhóm'
            _dau = _k.split()[0]
            _DAI[_dau] = max(_DAI.get(_dau, 0), _k.count(' ') + 1)


def find(low):
    """[(đầu, cuối, nhóm)] các từ khóa trong chữ đã chuẩn hóa và viết thường."""
    tu = [m.span() for m in _TU.finditer(low)]
    ra, i = [], 0
    while i < len(tu):
        a = tu[i][0]
        dau = low[a:tu[i][1]]
        for n in range(min(max(_DAI.get(dau, 0), _DAI.get(dau.replace('đ', 'd'), 0)), len(tu) - i), 0, -1):
            b = tu[i + n - 1][1]
            cum = _NOI.sub(' ', low[a:b])
            nhom = _TRA.get(cum) or _TRA.get(cum.replace('đ', 'd'))
            if nhom:
                if cum == 'ma' and i + 1 < len(tu):  # "mã" + từ bất kỳ chưa có trong bảng: mã của thứ khác
                    b, n = tu[i + 1][1], 2
                ra.append((a, b, nhom))
                i += n - 1
                break
        i += 1
    return ra
