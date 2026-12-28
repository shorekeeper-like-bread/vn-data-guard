# VN Data Guard

[English](README.md)

Công cụ chạy trên máy Windows của công ty, quét thư mục tài liệu và database để tìm dữ liệu cá nhân Việt Nam, xếp file theo mức rủi ro và xuất báo cáo PDF.

- **Tìm 7 loại:** số CCCD, số điện thoại, email, số tài khoản ngân hàng, mã số thuế, họ tên, địa chỉ.
- **Đọc 7 định dạng:** .docx, .xlsx, .pdf, .txt, .csv, .jpg, .png, gồm cả PDF scan và ảnh chèn trong Word, Excel.
- **Đọc database:** SQL Server, MySQL, MariaDB, PostgreSQL và file SQLite.
- **Không gửi gì ra ngoài.** Khi quét, công cụ không dùng Internet, chỉ đọc và chỉ lưu giá trị đã che như `079*******56`.

Đây là công cụ **hỗ trợ rà soát**. Kết quả có thể bỏ sót hoặc nhận nhầm và không khẳng định doanh nghiệp đã tuân thủ pháp luật.

## Cách chạy

Có hai cách. Cả hai dùng chung một lõi quét, chọn một cách là đủ.

### Cách 1: phần mềm có cửa sổ riêng (nên dùng)

Cần Windows 10 hoặc 11 bản 64-bit. Không cần cài Python, không cần Internet.

1. Bấm đúp `VN-Data-Guard-Setup.exe`, bấm **Cài đặt**. Phần mềm chỉ cài cho tài khoản Windows đang dùng, không cần quyền quản trị.
2. Mở **VN Data Guard** bằng biểu tượng ngoài Desktop hoặc trong Start Menu.
3. Bấm **Chọn thư mục để quét**, chọn thư mục tài liệu.
4. Quét xong, phần mềm tự chuyển sang trang kết quả. Bấm vào mức rủi ro hoặc loại dữ liệu bên trái để lọc, bấm vào một file để xem chi tiết bên phải.
5. Bấm **Lưu báo cáo PDF** và chọn nơi lưu.

Có bản mới thì chạy `Setup.exe` của bản mới, kết quả quét cũ được giữ nguyên. Muốn gỡ thì vào **Settings > Apps > Installed apps**, tìm VN Data Guard rồi chọn **Uninstall**; phần mềm hỏi có xóa luôn kết quả quét không.

Không muốn cài thì chép cả thư mục `VN Data Guard` (có `VN Data Guard.exe` và `_internal`) vào ổ cứng rồi chạy thẳng `VN Data Guard.exe`.

File cài chưa có chữ ký số, nên Windows có thể hiện "Windows protected your PC" khi file được gửi qua mạng. Chỉ chọn **More info** rồi **Run anyway** nếu bạn nhận phần mềm từ nguồn tin cậy.

Nếu máy thiếu Microsoft Edge WebView2 (Windows 11 có sẵn), phần mềm báo và tự chạy trong trình duyệt.

### Cách 2: `start.bat`, chạy trong trình duyệt

Cần thêm [Python 3.12](https://www.python.org/downloads/windows/) trở lên. Khi cài Python, đánh dấu "Add python.exe to PATH".

1. Chép thư mục này vào ổ cứng, ví dụ `Documents`. Không đặt trong thư mục đang đồng bộ OneDrive hay Google Drive, vì kết quả quét sẽ bị đồng bộ theo.
2. Bấm đúp `start.bat`. Lần đầu mất khoảng một phút để tải thư viện (40 MB).
3. Trình duyệt tự mở. Dán đường dẫn thư mục cần quét rồi bắt đầu quét.

Giữ cửa sổ đen mở trong lúc dùng. Đóng cửa sổ đó để tắt công cụ. Trang web chỉ mở được bằng link do `start.bat` tạo; link cũ hết hạn khi công cụ tắt.

#### Cài cách 2 trên máy không có Internet

Trên một máy có Internet đã chạy được `start.bat`, mở PowerShell trong thư mục này và chạy:

```powershell
.\.venv\Scripts\python.exe -m pip download --only-binary :all: --require-hashes -d wheels -r requirements.txt
```

Chép cả thư mục (trừ `.venv` và `data`) cùng bộ cài Python sang máy kia. Hai máy phải dùng cùng phiên bản Python, ví dụ đều là 3.12. `start.bat` tự nhận ra thư mục `wheels` và không cần mạng.

## Đọc kết quả

- **Phát hiện** là một vị trí trong file. Cùng một số nằm ở ba chỗ là ba phát hiện.
- **Độ tin cậy** là mức do luật nhận diện đặt ra, từ 80 là Cao. Nó không phải xác suất đo được.
- **Điểm rủi ro** tính theo loại dữ liệu, số giá trị khác nhau và số loại trong file. Công thức hiện ngay trên trang kết quả, phép tính của từng file nằm trong trang chi tiết.
- **Nhận nhầm:** bấm để loại giá trị đó khỏi điểm và báo cáo. Chọn **Ở mọi file** cho hotline, mã số thuế, tài khoản của chính công ty. Công cụ nhớ dấu này cho các lần quét sau. Bấm nhầm thì mở lại file đó và chọn **Khôi phục**; file đã loại hết phát hiện nằm ở bộ lọc mức **Đã loại hết**.
- **File chưa đọc trọn vẹn** (có mật khẩu, hỏng, ảnh quá mờ, đang bị khóa, chưa hỗ trợ...) được liệt kê riêng. Đừng coi các file đó là sạch. File scan đọc được chữ cũng nằm ở đây với lý do **Đã đọc chữ từ ảnh**, vì máy có thể đọc sót.

Vị trí trong Word được ghi theo thứ tự đoạn hoặc theo bảng, hàng, cột, vì file .docx không lưu số trang.

## Quét database

1. Xin người quản trị database một **tài khoản chỉ có quyền đọc**, kèm tên máy chủ và tên database.
2. Bấm **Quét database** ở đầu trang, chọn loại, điền thông tin rồi bấm **Kết nối và quét**.
3. Kết quả giống như quét thư mục, chỉ khác là xếp theo bảng và chỉ rõ cột, dòng.

Phần mềm chỉ gửi lệnh đọc (`SELECT`) và chỉ nối tới đúng máy bạn nhập. Mật khẩu không được lưu, lần sau bạn nhập lại. File SQLite (`.db`, `.sqlite`, `.sqlite3`, `.db3`) thì quét như file thường, bằng mục quét thư mục.

Cần biết khi đọc kết quả:

- Mỗi bảng đọc tối đa 50.000 dòng đầu và 180 giây. Bảng dài hơn được ghi rõ là chưa đọc hết.
- Bảng mà tài khoản không được phép thấy thì có thể không hiện ra. View, cột chứa ảnh, cột chứa file và cột mã hóa không được đọc. Nhờ người quản trị xác nhận danh sách đã đủ bảng.
- Nên quét ngoài giờ cao điểm nếu database đang phục vụ công việc.
- SQL Server: phần mềm ưu tiên "ODBC Driver 17" hoặc "18" nếu máy có, khi đó đường truyền được mã hóa. Máy không có thì dùng driver cũ có sẵn trong Windows, dữ liệu đi trong mạng nội bộ **không được mã hóa** trừ khi máy chủ bắt buộc. MySQL và PostgreSQL cũng mã hóa hay không tùy máy chủ.

## Quét nhiều máy

Mỗi máy tự quét theo lịch và ghi kết quả đã che vào một thư mục chung. Máy của người phụ trách gộp các kết quả đó thành một bảng và một báo cáo. Không máy nào mở cổng mạng, không cần máy chủ riêng.

**IT cài một lần:**

1. Tạo một thư mục chung, ví dụ `\\MAYCHU\VN Data Guard`. Tài khoản chạy lịch ở các máy cần quyền ghi, chỉ người phụ trách cần quyền xem. Kết quả tuy đã che nhưng vẫn cho biết file nào, ở máy nào có dữ liệu nhạy cảm.
2. Chép thư mục `VN Data Guard` (có `VN Data Guard.exe` và `_internal`) vào từng máy, ví dụ `C:\VN Data Guard`.
3. Đặt lịch bằng Task Scheduler hoặc GPO, mục **Actions** điền:
   - Program/script: `"C:\VN Data Guard\VN Data Guard.exe"`
   - Add arguments: `--quet "D:\Tai lieu" --xuat "\\MAYCHU\VN Data Guard"`

Đừng để dấu `\` ngay trước dấu ngoặc kép đóng. Mỗi thư mục cần quét là một lịch riêng. Lần chạy sau ghi đè kết quả của lần trước.

**Người phụ trách:** bấm **Nhiều máy** ở đầu trang, chọn thư mục chung, bấm **Gộp kết quả**.

Cần biết:

- Lịch chạy bằng tài khoản nào thì chỉ đọc được file mà tài khoản đó mở được.
- Máy tắt hoặc chưa đặt lịch sẽ **không có** trong bảng gộp. Hãy so với danh sách máy của công ty và xem cột **Quét lúc**.
- Bấm "nhận nhầm" ở bảng gộp chỉ áp dụng cho các file của máy đó, vì mỗi máy có khóa riêng.
- Lịch báo lỗi thì xem mã trong Task Scheduler (0 là xong, 1 là lỗi, 2 là sai tham số) và file `%LOCALAPPDATA%\VN Data Guard\quet-ngam.log` của tài khoản chạy lịch.

## Che chữ trước khi hỏi ChatGPT, Gemini

1. Bấm **Che chữ để hỏi AI** ở đầu trang, dán đoạn chữ vào, bấm **Che thông tin**. Họ tên, số CCCD, số điện thoại... được thay bằng mã như `[TEN_1]`, `[SDT_1]`.
2. **Đọc lại đoạn đã che.** Phần mềm có thể bỏ sót. Còn chữ nào cần che thì gõ vào ô **Che thêm**. Che nhầm thì bấm **Đừng che**.
3. Chép đoạn đã che sang ChatGPT hoặc Gemini. Phần mềm không tự gửi gì cho AI.
4. Dán câu trả lời của AI vào mục 2 rồi bấm **Đổi mã về chữ gốc**.

Chữ gốc và bảng đối chiếu chỉ nằm trong bộ nhớ. Bấm **Xóa hết** hoặc đóng phần mềm là mất, và các mã cũ không đổi lại được nữa. Nếu máy bật lịch sử clipboard (Windows + V) thì những gì bạn chép vẫn nằm trong lịch sử đó. Mỗi lần dán tối đa 200.000 ký tự.

## Dữ liệu nằm ở đâu

Mọi thứ công cụ ghi ra nằm trong một thư mục: `%LOCALAPPDATA%\VN Data Guard` với bản `.exe` (dán vào thanh địa chỉ của File Explorer để mở), `data` với `start.bat`. Trong đó có database kết quả, khóa và log. Trong đó không có giá trị gốc. Để so trùng, công cụ lưu mã HMAC tạo bằng khóa riêng của máy; khóa được Windows mã hóa theo tài khoản đang dùng.

Muốn xóa hết kết quả: tắt công cụ rồi xóa thư mục đó. Các dấu "nhận nhầm" cũng mất theo.

## Giới hạn cần biết

- Chữ trong ảnh và bản scan do máy đọc nên có thể sót hoặc sai vài chữ, độ tin cậy cao nhất là Trung bình. Bản scan rõ đọc tốt; ảnh chụp mờ, nghiêng, thiếu sáng sót nhiều, nhất là email. Chữ viết tay không đọc được. Mỗi trang scan mất khoảng 1 đến 3 giây.
- Không đọc file .doc, .xls, .docm, .xlsm, file nén, file nhúng trong Word/Excel và file đính kèm trong PDF. Công cụ ghi rõ file nào còn phần chưa đọc.
- Không tìm CMND 9 số, hộ chiếu, mã BHXH, ngày sinh.
- Họ tên và địa chỉ nhận tốt nhất khi có nhãn hoặc tiêu đề cột như "Họ tên", "Khách hàng", "Địa chỉ". Tên nằm giữa câu dễ bị sót hơn, nhất là tên hai chữ. Tên một chữ như "chị Lan" không được báo.
- Số tài khoản chỉ được báo khi có chữ như "STK", "số tài khoản" hoặc tên ngân hàng đứng trước hoặc ở tiêu đề cột.
- Số điện thoại mất số 0 đầu và không có nhãn hay tiêu đề cột phù hợp sẽ bị bỏ sót. Số di động 11 chữ số trước năm 2018 không được nhận.
- Không phân biệt chắc chắn số của cá nhân với số của công ty.
- Chỉ kiểm tra trên dữ liệu giả do dự án tự tạo. Trước khi dùng thật, nên thử trên một thư mục được phép và xem lại kết quả bằng mắt.
- Mỗi file tối đa 100 MB và 180 giây.

## Sự cố thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| "Khong tim thay Python 3.12" | Cài Python 64-bit, đánh dấu "Add python.exe to PATH", chạy lại `start.bat` |
| Windows chặn hoặc hỏi lại khi mở `start.bat` | Windows cảnh báo với file tải từ Internet. Chỉ cho chạy nếu bạn nhận công cụ từ nguồn tin cậy |
| Trang web báo "Link này đã hết hạn" | Mở lại phần mềm, hoặc bấm đúp `start.bat` lần nữa |
| "Đang được chương trình khác mở" | Đóng Word hoặc Excel rồi quét lại |
| "Không có quyền đọc" | Chạy công cụ bằng tài khoản Windows đọc được thư mục đó |

## Dành cho người phát triển


```powershell
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.txt -r requirements-app.txt
.\.venv\Scripts\python.exe testdata\generate.py --seed 2026 --out testdata\out\dev
.\.venv\Scripts\python.exe testdata\evaluate.py testdata\out\dev
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm dong-goi.spec
E:\DevTools\NSIS\makensis.exe -INPUTCHARSET UTF8 bo-cai.nsi
```

Hai lệnh cuối tạo phần mềm trong `dist\VN Data Guard` rồi gói thành `dist\VN-Data-Guard-Setup.exe`. Giao file `Setup.exe` này cho khách. Lệnh cuối cần [NSIS 3.13](https://nsis.sourceforge.io/Download).
