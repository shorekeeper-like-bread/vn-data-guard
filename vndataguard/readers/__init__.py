"""Mỗi reader biến một file thành dãy Row. Vị trí ghi trong Row là chữ người dùng sẽ thấy."""
import io
import zipfile
from typing import Any, Callable, NamedTuple

from ..config import MAX_ENTRIES, MAX_UNZIP


class Cell(NamedTuple):
    text: str
    x0: float = 0   # bảng: số thứ tự cột; PDF và txt canh cột: tọa độ ngang
    x1: float = 1
    xs: list | None = None  # PDF: (trái, phải) của từng ký tự trong text


class Row(NamedTuple):
    mode: str       # 'text' dòng chữ; 'grid' hàng của bảng thật; 'layout' chữ xếp theo tọa độ
    group: Any      # đổi nhóm (bảng khác, sheet khác) thì quên tiêu đề cột
    i: int          # số thứ tự hàng trong nhóm, để biết hai hàng có liền nhau không
    cells: list     # chỉ gồm ô có chữ
    place: Callable[[int], str]  # thứ tự ô trong cells -> vị trí


class Skip(Exception):
    """File không đọc được. Chỉ mang mã lý do, không bao giờ mang nội dung file."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


OLE = bytes.fromhex('d0cf11e0a1b11ae1')


def open_zip(data):
    """Mở .docx/.xlsx, chặn file hỏng, có mật khẩu và bom nén."""
    if data.startswith(OLE):  # đặt mật khẩu thì Office bọc file trong định dạng OLE cũ
        raise Skip('password' if 'EncryptedPackage'.encode('utf-16-le') in data else 'corrupt')
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise Skip('corrupt') from None
    infos = z.infolist()
    # zipfile không giải nén quá file_size đã khai, nên cộng số khai báo là đủ chặn
    if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNZIP:
        raise Skip('unzip_limit')
    if any(i.flag_bits & 1 for i in infos):
        raise Skip('password')
    return z


def name(tag):
    """Tên thẻ XML bỏ namespace: file "Strict" của Office dùng namespace khác bản thường."""
    return tag.rpartition('}')[2]
