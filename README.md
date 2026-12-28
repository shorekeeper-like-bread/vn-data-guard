# VN Data Guard

[![CI](https://github.com/shorekeeper-like-bread/vn-data-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/shorekeeper-like-bread/vn-data-guard/actions/workflows/ci.yml)

Full instructions: [USER_GUIDE.md](USER_GUIDE.md)

A Windows tool that finds Vietnamese personal data in a company's documents and databases, ranks the files by risk and
writes a PDF report. It runs on the computer it scans: during a scan nothing is sent to the Internet.

![Scan result on generated sample files: findings by risk level, data type and file](docs/images/ket-qua.webp)

*The interface is in Vietnamese. All names and numbers in the picture come from the sample generator.*

## What it does

- **Seven kinds of data:** citizen ID (CCCD), phone number, email, bank account, tax code, personal name, address.
- **Seven file types:** .docx, .xlsx, .pdf, .txt, .csv, .jpg and .png, including scanned PDFs and pictures inside Word and Excel files.
- **Databases:** SQL Server, MySQL, MariaDB, PostgreSQL and SQLite. It only sends `SELECT`.
- **Stores masked values only,** such as `079*******56`. Duplicates are matched with an HMAC whose key Windows encrypts for the current user.
- **Many computers:** each one scans on a schedule and writes masked results to a shared folder; one person merges them. No server, no open port.
- **Masks text before you ask an AI,** and puts the original values back into the answer.

## Results

Measured once on a generated test set (seed 917) that was not used while writing the detection rules.

| Data | Precision | Recall |
|---|---|---|
| Citizen ID, email, bank account, tax code, address | 100% | 100% |
| Personal name with a label or column title | 100% | 99.5% |
| Personal name without a label | 100% | 96.7% |
| Phone number | 100% | 98.9% |

These are **synthetic documents made by this project**, not real company files, so expect lower numbers in practice.
Blurred scans are much harder: only 58.6% of the emails in them were found.

## Run it from source

Needs 64-bit Windows 10 or 11 and Python 3.12 or newer. Double-click `start.bat`. The first start downloads about 40 MB of
libraries, then the browser opens the local page.

## Development

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.txt -r requirements-dev.txt -r requirements-app.txt
.\.venv\Scripts\python.exe testdata\generate.py --seed 2026 --out testdata\out\dev
.\.venv\Scripts\python.exe testdata\evaluate.py testdata\out\dev
.\.venv\Scripts\python.exe -m pytest -q
```

| Folder | Content |
|---|---|
| `vndataguard/detectors` | detection rules |
| `vndataguard/readers` | readers for documents, pictures and databases |
| `vndataguard/templates`, `static` | the local web interface |
| `testdata` | generator of fake documents with known answers, and the scorer |
| `tests` | automated tests |

## Limits

- It supports a review. It can miss data or report too much, and it does not prove legal compliance.
- It does not read .doc, .xls, archives or handwriting. Files it could not read completely are listed separately.
- It does not look for passports, 9-digit ID cards, social insurance numbers or dates of birth.

## License

[Apache License 2.0](LICENSE). Bundled components keep their own licenses: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
