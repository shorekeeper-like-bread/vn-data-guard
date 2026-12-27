"""Địa chỉ email."""
import re

from . import Hit

KIND, NAME, SHORT, WEIGHT = 'email', 'Email', 'Email', 2

_EMAIL = re.compile(r"(?<![a-z0-9._%+-])[a-z0-9][a-z0-9._%+'-]{0,63}@(?:[a-z0-9](?:[a-z0-9-]{0,62})\.)+([a-z]{2,24})(?![a-z0-9-])")
_DUOI_FILE = set('png jpg jpeg gif svg webp bmp ico css js json html pdf doc docx xls xlsx zip'.split())  # logo@2x.png


def find(t):
    for m in _EMAIL.finditer(t.low):
        if m[1] not in _DUOI_FILE:
            yield Hit(KIND, m[0], *m.span(), 95, 'Đúng định dạng email')


def mask(v):
    ten, _, mien = v.partition('@')
    return f'{ten[0]}***@{mien}'
