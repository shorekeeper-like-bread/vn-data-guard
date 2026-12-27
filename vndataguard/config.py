"""Giới hạn, đường dẫn và lời giải thích dùng chung. Chỉnh số ở đây, không rải trong code."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# Database, khóa, log. Bản .exe có thể nằm ở nơi không ghi được như Program Files.
DATA = Path(os.environ['LOCALAPPDATA'], 'VN Data Guard') if getattr(sys, 'frozen', False) else ROOT / 'data'
PORT = 8765

MAX_FILE = 100 * 2**20
MAX_UNZIP = 500 * 2**20
MAX_ENTRIES = 10_000
MAX_WORD_XML = 100 * 2**20  # một đoạn XML 11 byte thành khoảng 150 byte trong bộ nhớ
FILE_SECONDS = 180  # không tính thời gian đọc ảnh
MAX_IMAGES = 500  # số trang scan và ảnh được đọc trong một file
MAX_PLACES = 4_000  # số vị trí tối đa lưu cho mỗi loại trong một file (7 loại = 28.000)
MAX_DB_ROWS = 50_000  # số dòng đầu được đọc của mỗi bảng trong database

# Mã lý do -> (tên ngắn, người dùng nên làm gì). Mã là thứ duy nhất được ghi vào database và log.
REASONS = {
    'password': ('Có mật khẩu', 'Mở file bằng mật khẩu, lưu một bản không mật khẩu ở nơi an toàn rồi quét lại.'),
    'corrupt': ('File hỏng hoặc sai định dạng', 'Mở thử bằng Word, Excel hoặc trình đọc PDF. Không mở được thì tìm bản sao lưu.'),
    'locked': ('Đang được chương trình khác mở', 'Đóng chương trình đang mở file rồi quét lại.'),
    'denied': ('Không có quyền đọc', 'Nhờ quản trị cấp quyền đọc cho tài khoản Windows đang chạy công cụ.'),
    'scan': ('Ảnh quá mờ hoặc không có chữ', 'Máy không đọc được, hoặc chỉ đọc được vài chỗ nên có thể sót nhiều. Xem bằng mắt, hoặc scan lại rõ hơn (300 dpi) rồi quét lại.'),
    'scan_pages': ('Có trang ảnh quá mờ hoặc không có chữ', f'Các trang còn lại đã được quét. Xem bằng mắt các trang mờ, viết tay hoặc sau ảnh thứ {MAX_IMAGES}.'),
    'ocr': ('Đã đọc chữ từ ảnh', 'Máy đọc chữ trong ảnh có thể sót hoặc sai vài chữ. Nếu file quan trọng, xem lại bằng mắt.'),
    'embedded': ('Còn phần bên trong chưa đọc', 'Phần chữ và ô tính đã được quét. Tài liệu còn chứa file nhúng, file đính kèm hoặc dữ liệu chép sẵn từ file khác. Mở tài liệu và xem các phần đó bằng mắt.'),
    'garbled': ('Chữ trong PDF bị mã hóa sai', 'Mở file, thử chép một đoạn ra Notepad. Nếu ra ký tự lạ thì phải xem bằng mắt.'),
    'too_big': ('File quá lớn', f'Lớn hơn {MAX_FILE // 2**20} MB hoặc cần quá nhiều bộ nhớ. Tách nhỏ file rồi quét lại.'),
    'unzip_limit': ('Dung lượng sau giải nén quá lớn', 'File phình bất thường khi giải nén. Hỏi người gửi trước khi mở.'),
    'timeout': ('Quá thời gian đọc', f'Đọc quá {FILE_SECONDS} giây. Phần đã đọc vẫn được tính nếu có. Tách nhỏ file rồi quét lại.'),
    'crash': ('Chương trình đọc file bị dừng đột ngột', 'File có thể bị lỗi cấu trúc. Xem bằng mắt.'),
    'unsupported': ('Định dạng chưa hỗ trợ', 'Công cụ chỉ đọc .docx, .xlsx, .pdf, .txt, .csv, .jpg, .png và database SQLite (.db, .sqlite). Với file .doc và .xls, lưu lại thành .docx và .xlsx rồi quét lại.'),
    'link': ('Liên kết trỏ đi nơi khác', 'Công cụ không đi theo symlink hoặc junction. Quét trực tiếp thư mục đích nếu cần.'),
    'cloud': ('Chỉ nằm trên OneDrive hoặc đám mây', 'Bấm chuột phải, chọn "Always keep on this device" rồi quét lại.'),
    'office_temp': ('File tạm của Office', 'Office tạo ra khi có người đang mở tài liệu. Đóng Word hoặc Excel thì file tự mất.'),
    'db_limit': ('Bảng quá lớn, chỉ đọc phần đầu', f'Công cụ đọc tối đa {MAX_DB_ROWS:,} dòng đầu và {FILE_SECONDS} giây cho mỗi bảng. Các dòng sau thường cùng loại dữ liệu, nhưng chưa được kiểm tra.'.replace(',000', '.000')),
    'db_part': ('Còn dữ liệu trong bảng chưa đọc', 'Phần chữ và số đã được quét. Database còn cột chứa ảnh, file hoặc dữ liệu mã hóa, hoặc thay đổi mới chưa ghi vào file chính. Hỏi người quản trị database.'),
    'db_denied': ('Tài khoản không có quyền đọc bảng', 'Nhờ quản trị database cấp quyền SELECT trên bảng này rồi quét lại.'),
    'db_error': ('Không đọc được bảng', 'Mất kết nối hoặc máy chủ báo lỗi. Quét lại, nếu vẫn lỗi thì hỏi người quản trị database.'),
    'db_link': ('Bảng lấy dữ liệu từ máy chủ khác', 'Công cụ chỉ kết nối tới máy chủ bạn nhập. Quét trực tiếp máy chủ kia nếu cần.'),
    'gone': ('File biến mất trong lúc quét', 'File đã bị xóa, đổi tên hoặc di chuyển sau khi công cụ thấy nó. Quét lại.'),
}
