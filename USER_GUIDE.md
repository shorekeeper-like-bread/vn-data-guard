# User guide

VN Data Guard runs on a company's Windows computer. It scans document folders and databases for Vietnamese personal data, ranks files by risk and writes a PDF report. It is a **review aid**: it can miss data or report too much, and it does not prove legal compliance.

The interface is in Vietnamese. Labels are written below as they appear on screen, with the English meaning in brackets.

## Run it

There are two ways. Both use the same scanner, so one is enough.

### Option 1: the desktop app (recommended)

Needs 64-bit Windows 10 or 11. Python and an Internet connection are not needed. Build `VN-Data-Guard-Setup.exe` first with the commands at the end of this guide.

1. Double-click `VN-Data-Guard-Setup.exe` and press **Cài đặt** (Install). It installs for the current Windows account and needs no administrator rights.
2. Open **VN Data Guard** from the desktop or the Start menu.
3. Press **Chọn thư mục để quét** (Choose a folder to scan) and pick the document folder.
4. The results page opens when the scan ends. Click a risk level or data type on the left to filter, and a file to see its details on the right.
5. Press **Lưu báo cáo PDF** (Save PDF report) and choose where to save it.

To update, run the new `Setup.exe`. Earlier results are kept. To remove it, open **Settings > Apps > Installed apps**, find VN Data Guard and choose **Uninstall**. It asks whether to delete the scan results too.

To use it without installing, copy the whole `VN Data Guard` folder (with `VN Data Guard.exe` and `_internal`) to a local disk and run `VN Data Guard.exe`.

The installer is not digitally signed, so Windows may show "Windows protected your PC" when the file came over a network. Choose **More info** and **Run anyway** only if you trust the source.

If Microsoft Edge WebView2 is missing (Windows 11 includes it), the app says so and opens in the browser instead.

### Option 2: `start.bat`, in the browser

Also needs [Python 3.12](https://www.python.org/downloads/windows/) or newer. Tick "Add python.exe to PATH" when you install it.

1. Copy this folder to a local disk, for example `Documents`. Do not put it in a folder synced by OneDrive or Google Drive, because the results would be synced too.
2. Double-click `start.bat`. The first start takes about a minute to download the libraries (40 MB).
3. The browser opens by itself. Paste the path of the folder and start the scan.

Keep the black window open while you use the tool, and close it to stop. The page opens only through the link that `start.bat` creates, and old links expire when the tool stops.

#### Option 2 on a computer without Internet

On a computer with Internet where `start.bat` already works, open PowerShell in this folder and run:

```powershell
.\.venv\Scripts\python.exe -m pip download --only-binary :all: --require-hashes -d wheels -r requirements.txt
```

Copy the whole folder (without `.venv` and `data`) and the Python installer to the other computer. Both must use the same Python version, for example 3.12. `start.bat` finds the `wheels` folder and does not need a network.

## Read the results

- A **finding** (**Phát hiện**) is one position in a file. The same number in three places is three findings.
- **Confidence** (**Độ tin cậy**) is set by the detection rules, and 80 or more is High. It is not a measured probability.
- The **risk score** (**Điểm rủi ro**) depends on the kind of data, the number of different values and the number of kinds in the file. The formula is on the results page, and each file's calculation is on its details page.
- **Nhận nhầm** (Wrong match) removes a value from the score and the report. Choose **Ở mọi file** (In every file) for your company's own hotline, tax code or bank account. The mark is remembered for later scans. To undo it, open the file again and choose **Khôi phục** (Restore). Files with every finding removed are under the filter **Đã loại hết** (All removed).
- **Files that could not be read completely** (password, damaged, too blurred, locked, not supported) are listed separately. Do not treat them as clean. Scans that were read also appear here with the reason **Đã đọc chữ từ ảnh** (Text read from a picture), because the reading can miss something.

Positions in Word files are given by paragraph, or by table, row and column, because .docx files do not store page numbers.

## Scan a database

1. Ask the database administrator for a **read-only account**, the server name and the database name.
2. Press **Quét database** (Scan a database) at the top, choose the type, fill in the details and press **Kết nối và quét** (Connect and scan).
3. The results look the same as for a folder, but are listed by table with the column and row.

The tool sends only read commands (`SELECT`) and connects only to the server you enter. The password is not saved. SQLite files (`.db`, `.sqlite`, `.sqlite3`, `.db3`) are scanned like ordinary files, with the folder scan.

When you read the results:

- At most the first 50,000 rows and 180 seconds are read per table. Longer tables are marked as not fully read.
- Tables that the account may not see may be missing. Views and columns that hold pictures, files or encrypted data are not read. Ask the administrator to confirm that the list of tables is complete.
- Scan outside busy hours if people are working with the database.
- SQL Server: the tool prefers "ODBC Driver 17" or "18" when installed, and the connection is then encrypted. Otherwise it uses the old driver included in Windows, and data travels over the internal network **without encryption** unless the server requires it. For MySQL and PostgreSQL, encryption also depends on the server.

## Scan many computers

Each computer scans on a schedule and writes masked results to a shared folder. The person in charge merges them into one table and one report. No computer opens a network port, and no server is needed.

**Set up once (IT):**

1. Create a shared folder, for example `\\SERVER\VN Data Guard`. The accounts that run the schedule need write access, and only the person in charge needs read access. The results are masked, but they still show which file on which computer holds sensitive data.
2. Copy the `VN Data Guard` folder (with `VN Data Guard.exe` and `_internal`) to each computer, for example `C:\VN Data Guard`.
3. Create a schedule with Task Scheduler or GPO. Under **Actions**:
   - Program/script: `"C:\VN Data Guard\VN Data Guard.exe"`
   - Add arguments: `--quet "D:\Documents" --xuat "\\SERVER\VN Data Guard"`

Do not leave a `\` right before a closing quote. Each folder needs its own schedule. A later run overwrites the result of the earlier one.

**The person in charge:** press **Nhiều máy** (Many computers) at the top, choose the shared folder and press **Gộp kết quả** (Merge results).

Good to know:

- A schedule can read only the files that its account can open.
- Computers that were off or have no schedule **do not appear** in the merged table. Compare it with your list of computers and check the **Quét lúc** (Scanned at) column.
- Marking a wrong match in the merged table affects only that computer's files, because each computer has its own key.
- If a schedule fails, look at its code in Task Scheduler (0 finished, 1 error, 2 wrong arguments) and at `%LOCALAPPDATA%\VN Data Guard\quet-ngam.log` of the account that runs it.

## Mask text before asking ChatGPT or Gemini

1. Press **Che chữ để hỏi AI** (Mask text for AI) at the top, paste the text and press **Che thông tin** (Mask). Names, ID numbers, phone numbers and so on become codes such as `[TEN_1]` and `[SDT_1]`.
2. **Read the masked text again.** The tool can miss something. Type anything else to hide into **Che thêm** (Mask more). If something was masked by mistake, press **Đừng che** (Do not mask).
3. Copy the masked text to ChatGPT or Gemini. The tool sends nothing to an AI by itself.
4. Paste the AI's answer into section 2 and press **Đổi mã về chữ gốc** (Put the original text back).

The original text and the table of codes are kept only in memory. They are gone after you press **Xóa hết** (Clear all) or close the tool, and old codes can no longer be turned back. If Windows clipboard history (Windows + V) is on, whatever you copy stays there. The limit is 200,000 characters at a time.

## Where the data is kept

Everything the tool writes is in one folder: `%LOCALAPPDATA%\VN Data Guard` for the desktop app (paste it into the File Explorer address bar) or `data` for `start.bat`. It holds the results database, the key and the logs, but no original values. To match duplicates, the tool stores HMAC codes made with a key that belongs to this computer, and Windows encrypts that key for the current account.

To delete all results, close the tool and delete that folder. The wrong-match marks are deleted with it.

## Limits

- Text in pictures and scans is read by machine, so words can be missed or wrong, and the confidence is Medium at most. Clear scans read well. Photos that are blurred, tilted or dark lose a lot, especially emails. Handwriting is not read. A scanned page takes about 1 to 3 seconds.
- It does not read .doc, .xls, .docm, .xlsm, archives, files embedded in Word or Excel, or PDF attachments. It says which files have unread parts.
- It does not look for 9-digit ID cards, passports, social insurance numbers or dates of birth.
- Names and addresses are found best next to a label or column title such as "Họ tên", "Khách hàng" or "Địa chỉ". Names in the middle of a sentence are missed more often, especially two-word names. Single names such as "chị Lan" are not reported.
- Bank account numbers are reported only when words such as "STK", "số tài khoản" or a bank name come before them or are in the column title.
- Phone numbers that lost their leading 0 and have no suitable label or column title are missed. The 11-digit mobile numbers used before 2018 are not recognised.
- It cannot reliably tell a person's number from a company's number.
- It was tested only on fake data made by this project. Before real use, try it on a folder you are allowed to scan and check the results by eye.
- Each file is limited to 100 MB and 180 seconds.

## Troubleshooting

| Problem | What to do |
|---|---|
| "Khong tim thay Python 3.12" (Python 3.12 not found) | Install 64-bit Python, tick "Add python.exe to PATH", run `start.bat` again |
| Windows blocks `start.bat` or asks again | Windows warns about files from the Internet. Allow it only if you trust the source |
| "Link này đã hết hạn" (This link has expired) | Open the app again, or double-click `start.bat` once more |
| "Đang được chương trình khác mở" (Open in another program) | Close Word or Excel and scan again |
| "Không có quyền đọc" (No permission to read) | Run the tool with a Windows account that can read the folder |

## Build the desktop app

After the development setup in the [README](README.md#development):

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm dong-goi.spec
makensis.exe -INPUTCHARSET UTF8 bo-cai.nsi
```

The first command builds the app in `dist\VN Data Guard`, and the second packs it into `dist\VN-Data-Guard-Setup.exe`. The second one needs [NSIS 3.13](https://nsis.sourceforge.io/Download).
