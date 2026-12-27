"""Mỗi loại dữ liệu một file, cùng khuôn: KIND, NAME, SHORT (tên viết tắt), WEIGHT, find(text), mask(value).

Thêm loại mới: viết một file như vậy, thêm vào ALL, thêm nhóm từ khóa nếu cần.
Thứ tự trong ALL quyết định loại nào thắng khi một con số khớp hai loại với cùng độ tin cậy.
"""
from typing import NamedTuple


class Hit(NamedTuple):
    kind: str
    value: str       # giá trị gốc đã chuẩn hóa, chỉ sống trong tiến trình con
    start: int
    end: int
    confidence: int  # từ 80 là Cao, 50-79 là Trung bình
    why: str         # câu giải thích cố định, không chứa giá trị


NGUON = {'in': 'có từ khóa ngay trước số', 'left': 'có nhãn ở ô bên trái', 'head': 'có tiêu đề cột phù hợp', 'prev': 'có từ khóa ở dòng trên'}

from . import address, bank, cccd, email, name, phone, taxcode  # noqa: E402

ALL = (cccd, taxcode, bank, phone, email, address, name)
CHU = (address, name)  # loại không có chữ số nên phải xét cả những ô chỉ có chữ
BY_KIND = {d.KIND: d for d in ALL}


def detect(text, loai=ALL):
    """Chạy mọi detector trên một Text, mỗi đoạn chữ chỉ giữ phát hiện đáng tin nhất."""
    hits = sorted((h for d in loai for h in d.find(text)), key=lambda h: -h.confidence)
    ra = []
    for h in hits:
        if all(h.end <= r.start or h.start >= r.end for r in ra):
            ra.append(h)
    return sorted(ra, key=lambda h: h.start)
