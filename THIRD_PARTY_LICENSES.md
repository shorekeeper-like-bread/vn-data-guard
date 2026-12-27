# Thành phần của bên thứ ba

VN Data Guard dùng các thành phần dưới đây khi chạy. Không có thành phần nào theo AGPL hoặc GPL.
Một thành phần theo LGPL là `iconv-*.dll` (GNU libiconv), nằm riêng thành file `.dll` trong gói tesserocr; xem mục "Bộ đọc chữ trong ảnh".
Khi giao cho khách phải kèm file này và giữ nguyên các thư mục `*.dist-info`, nằm trong `_internal` của bản `.exe` hoặc
trong `.venv\Lib\site-packages` của bản chạy bằng `start.bat`. Các thư mục đó chứa văn bản license đầy đủ; riêng `pypdfium2`
có thêm license của PDFium và các thành phần bên trong.

| Gói | Phiên bản | License | Nguồn |
|---|---|---|---|
| anyio | 4.16.0 | MIT | https://github.com/agronholm/anyio |
| asn1crypto | 1.5.1 | MIT | https://github.com/wbond/asn1crypto |
| charset-normalizer | 3.5.3 | MIT |  |
| click | 8.5.1 | BSD-3-Clause | https://github.com/pallets/click/ |
| et_xmlfile | 2.0.0 | MIT License | https://foss.heptapod.net/openpyxl/et_xmlfile |
| h11 | 0.16.0 | MIT License | https://github.com/python-hyper/h11 |
| idna | 3.22 | BSD-3-Clause | https://github.com/kjd/idna |
| Jinja2 | 3.1.6 | BSD License | https://github.com/pallets/jinja/ |
| MarkupSafe | 3.0.4 | BSD-3-Clause | https://github.com/pallets/markupsafe/ |
| openpyxl | 3.1.5 | MIT License | https://foss.heptapod.net/openpyxl/openpyxl |
| pillow | 13.0.0 | MIT-CMU | https://python-pillow.org |
| pg8000 | 1.31.8 | BSD-3-Clause | https://codeberg.org/tlocke/pg8000 |
| PyMySQL | 1.2.4 | MIT | https://github.com/PyMySQL/PyMySQL |
| pyodbc | 5.5.0 | MIT-0 | https://github.com/mkleehammer/pyodbc |
| pypdfium2 | 5.16.0 | BSD-3-Clause, Apache-2.0, dependency licenses | https://github.com/pypdfium2-team/pypdfium2 |
| python-dateutil | 2.9.0.post0 | BSD-3-Clause, Apache-2.0 | https://github.com/dateutil/dateutil |
| python-multipart | 0.0.37 | Apache-2.0 | https://github.com/Kludex/python-multipart |
| reportlab | 5.2.0 | BSD License | https://www.reportlab.com/ |
| scramp | 1.5.0 | MIT-0 | https://codeberg.org/tlocke/scramp |
| six | 1.17.0 | MIT | https://github.com/benjaminp/six |
| starlette | 1.11.2 | BSD-3-Clause | https://github.com/Kludex/starlette |
| tesserocr | 2.13.0 | MIT | https://github.com/sirfz/tesserocr |
| typing_extensions | 4.16.0 | PSF-2.0 | https://github.com/python/typing_extensions |
| uvicorn | 0.58.0 | BSD-3-Clause | https://uvicorn.dev/ |

## Bộ đọc chữ trong ảnh

| Thành phần | License | Nguồn |
|---|---|---|
| Tesseract 5.5 | Apache-2.0 | https://github.com/tesseract-ocr/tesseract |
| Dữ liệu tiếng Việt `vndataguard/ocr/vie.traineddata` | Apache-2.0 | https://github.com/tesseract-ocr/tessdata_fast |
| Leptonica | BSD-2-Clause | http://www.leptonica.org |
| GNU libiconv, file `iconv-*.dll` | LGPL-2.1-or-later | https://www.gnu.org/software/libiconv/ |
| Các file `.dll` khác trong thư mục `tesserocr.libs` (ICU, OpenSSL, libcurl, libarchive, libpng, libtiff, libwebp, libxml2, zlib...) | MIT, BSD, Apache-2.0, ICU, zlib và tương tự | văn bản từng cái ở thư mục dưới |

Văn bản license của tất cả nằm trong `tesserocr-2.13.0.dist-info/licenses/.wheel-licenses`.

Bán kèm `iconv-*.dll` được, với điều kiện của LGPL: giữ file license `COPYING.LIB`, để nó là file `.dll` riêng để người dùng thay được
bằng bản khác, và cung cấp mã nguồn libiconv khi khách yêu cầu (tải từ nguồn ở trên, dự án không sửa gì). Không cần công khai mã nguồn của VN Data Guard.
libcurl đi kèm vì Tesseract được dịch cùng nó; VN Data Guard không dùng tới tính năng tải mạng này.

## Chỉ có trong bản .exe

| Thành phần | Phiên bản | License | Nguồn |
|---|---|---|---|
| Python, kèm OpenSSL, SQLite, libffi, bzip2, liblzma, Microsoft Visual C++ Runtime | 3.12.10 | PSF-2.0 và license của từng phần, xem `_internal\python\LICENSE.txt` | https://www.python.org |
| bottle | 0.13.5 | MIT | https://bottlepy.org |
| cffi | 2.1.1 | MIT-0 | https://github.com/python-cffi/cffi |
| clr_loader | 0.3.1 | MIT | https://github.com/pythonnet/clr-loader |
| proxy_tools | 0.1.0 | Metadata ghi MIT, mã nguồn ghi BSD vì trích từ Werkzeug: © 2013 Armin Ronacher, Jonathan Tushman sửa năm 2014. Văn bản BSD-3-Clause giống file license của Jinja2 | http://github.com/jtushman/proxy_tools |
| pycparser | 3.12 | BSD-3-Clause | https://github.com/eliben/pycparser |
| pythonnet | 3.2.1 | MIT | https://github.com/pythonnet/pythonnet |
| pywebview | 6.2.1 | BSD-3-Clause | https://github.com/r0x0r/pywebview |
| Microsoft WebView2 SDK (`Microsoft.Web.WebView2.*.dll`, `WebView2Loader.dll`) | 1.0.3856.49 | BSD-3-Clause, văn bản ở dưới | https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3856.49/License |

File `.exe` được tạo bằng PyInstaller 6.22.3. PyInstaller theo GPL-2.0 nhưng có điều khoản ngoại lệ (Bootloader Exception)
cho phép phân phối chương trình đóng gói bằng nó theo license bất kỳ, kể cả bán.

Khung hiển thị Microsoft Edge WebView2 Runtime là phần có sẵn trong Windows, không nằm trong bản giao cho khách.

### License của Microsoft WebView2 SDK

```
Copyright (C) Microsoft Corporation. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

   * Redistributions of source code must retain the above copyright
notice, this list of conditions and the following disclaimer.
   * Redistributions in binary form must reproduce the above
copyright notice, this list of conditions and the following disclaimer
in the documentation and/or other materials provided with the
distribution.
   * The name of Microsoft Corporation, or the names of its contributors
may not be used to endorse or promote products derived from this
software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## Font

Be Vietnam Pro (Regular, SemiBold), SIL Open Font License 1.1, xem `vndataguard/fonts/OFL.txt`.
Nguồn: https://github.com/google/fonts/tree/main/ofl/bevietnampro

## Chỉ dùng để phát triển và test (không giao cho khách)

pytest, httpx, python-docx, msoffcrypto-tool và các gói phụ thuộc: MIT, BSD, Apache-2.0; riêng certifi là MPL-2.0.
Để đóng gói: PyInstaller và các gói phụ thuộc (GPL-2.0 kèm ngoại lệ, Apache-2.0, MIT, BSD).
Để tạo bộ cài: NSIS 3.13, Copyright (C) 1999-2026 Contributors, zlib/libpng; phần giải nén LZMA là CPL-1.0 kèm ngoại lệ cho bộ cài tạo bằng NSIS.

## Tham khảo

Công thức chữ số kiểm tra của mã số thuế được đối chiếu với tài liệu của python-stdnum (LGPL-2.1+) và với
mã số thuế công khai của 5 doanh nghiệp. Code trong dự án được viết lại, không sao chép từ thư viện này.
