@echo off
rem File nay chi dung chu khong dau vi cmd doc file .bat UTF-8 khong on dinh.
setlocal
chcp 65001 >nul
cd /d "%~dp0" 2>nul || goto thu_muc_mang
title VN Data Guard
set "PY=.venv\Scripts\python.exe"

"%PY%" -c "" >nul 2>nul
if not errorlevel 1 goto thu_vien

set "GOC="
for %%P in ("py -3.12" "py -3" "python") do if not defined GOC %%~P -c "import sys; sys.exit(not (sys.version_info >= (3, 12) and sys.maxsize > 2**32))" >nul 2>nul && set "GOC=%%~P"
if not defined GOC goto thieu_python
echo Lan dau chay, dang tao moi truong Python...
%GOC% -m venv --clear .venv
if errorlevel 1 goto loi

:thu_vien
fc /b requirements.txt .venv\da-cai.txt >nul 2>nul
if not errorlevel 1 goto chay
set "NGUON="
if exist wheels\ set "NGUON=--no-index --find-links wheels"
if defined NGUON (echo Dang cai thu vien tu thu muc wheels...) else echo Dang tai thu vien tu pypi.org, khoang 40 MB, chi can lam mot lan...
"%PY%" -m pip install --quiet --disable-pip-version-check --only-binary :all: --require-hashes %NGUON% -r requirements.txt
if errorlevel 1 goto loi
copy /y requirements.txt .venv\da-cai.txt >nul

:chay
"%PY%" -m vndataguard %*
if errorlevel 1 pause
exit /b

:thu_muc_mang
echo Khong chay duoc tu thu muc mang. Chep thu muc nay vao o cung cua may roi chay lai.
pause
exit /b 1

:thieu_python
echo.
echo Khong tim thay Python 3.12 tro len, ban 64-bit.
echo Tai tai https://www.python.org/downloads/windows/ va cai dat,
echo nho danh dau "Add python.exe to PATH", roi chay lai file nay.
pause
exit /b 1

:loi
echo.
echo Cai dat chua xong. Doc dong bao loi o tren.
echo Neu may khong co Internet, xem muc "Cai tren may khong co Internet" trong README.md.
pause
exit /b 1
