"""Chuẩn hóa chữ để có dấu, không dấu, dựng sẵn và tổ hợp đều khớp cùng một bảng từ khóa."""
import re
import unicodedata

_DAU = re.compile('[\u0300-\u036f]+')
_THAY = dict.fromkeys(map(ord, '\u2010\u2011\u2012\u2013\u2014\u2015\u2212'), '-')
_THAY |= dict.fromkeys(map(ord, '\u00ad\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2060\u2066\u2067\u2068\u2069\ufeff'))


def khong_d(s):
    """đ thành d, không đổi độ dài."""
    return s.replace('đ', 'd').replace('Đ', 'D')


def khong_dau(s):
    """Dạng gọn nhất để tra bảng: không dấu, không đ, chữ thường."""
    return khong_d(plain(s)).lower()


def co_dau(s, tron):
    """Chữ có dấu, dài đúng bằng tron = plain(s) để dùng chung vị trí. Không làm được thì trả về tron."""
    s = unicodedata.normalize('NFC', s.replace('\t', ' ')).translate(_THAY)
    return s if len(s) == len(tron) else tron


def plain(s):
    """Bỏ dấu, bỏ ký tự ẩn, thống nhất dấu cách và gạch ngang. Giữ hoa/thường.

    Giữ chữ đ vì "ĐT" (điện thoại) khác "DT" (doanh thu, diện tích). Gọi lại trên kết quả
    không làm đổi độ dài, nên tọa độ từng ký tự của PDF vẫn khớp.
    """
    s = s.replace('\t', ' ')
    return s if s.isascii() else _DAU.sub('', unicodedata.normalize('NFKD', s)).translate(_THAY)
