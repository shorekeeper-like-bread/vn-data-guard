# Đóng gói thành dist\VN Data Guard\VN Data Guard.exe:
#   .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean dong-goi.spec
import sys
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata
from PyInstaller.utils.win32.versioninfo import FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo

TEN = 'VN Data Guard'
SO = (2, 0, 0, 0)

datas = [(f'vndataguard/{d}', f'vndataguard/{d}') for d in ('templates', 'static', 'fonts', 'ocr')]
datas += [('THIRD_PARTY_LICENSES.md', '.'), (str(Path(sys.base_prefix, 'LICENSE.txt')), 'python')]
for goi in [*Path(SPECPATH, 'requirements.in').read_text().split(), 'pywebview']:
    datas += copy_metadata(goi, recursive=True)  # mang theo văn bản license của từng thư viện

# thư viện khác tự dùng các gói này nếu thấy, mà .venv có sẵn chúng để chạy test
a = Analysis(['khoi_dong.py'], datas=datas, excludes=['lxml', 'cryptography', 'setuptools', '_pytest', 'olefile'])
exe = EXE(
    PYZ(a.pure), a.scripts, exclude_binaries=True, name=TEN, icon='vndataguard/static/icon.ico', console=False, upx=False,
    version=VSVersionInfo(
        ffi=FixedFileInfo(filevers=SO, prodvers=SO),
        kids=[
            StringFileInfo([StringTable('042A04B0', [StringStruct('FileDescription', TEN), StringStruct('ProductName', TEN), StringStruct('FileVersion', '2.0'), StringStruct('ProductVersion', '2.0')])]),
            VarFileInfo([VarStruct('Translation', [0x042A, 1200])]),
        ],
    ),
)
COLLECT(exe, a.binaries, a.datas, name=TEN, upx=False)
