; Gói dist\VN Data Guard thành dist\VN-Data-Guard-Setup.exe (đóng gói .exe trước, xem dong-goi.spec):
;   E:\DevTools\NSIS\makensis.exe -INPUTCHARSET UTF8 bo-cai.nsi
Unicode true
!include MUI2.nsh
!include FileFunc.nsh
!include WinVer.nsh
!include x64.nsh

!define TEN "VN Data Guard"
!define EXE "${TEN}.exe"
!define KHOA "Software\Microsoft\Windows\CurrentVersion\Uninstall\${TEN}"
!getdllversion "dist\${TEN}\${EXE}" SO_ ; số phiên bản chỉ ghi một chỗ, trong dong-goi.spec
!define SO "${SO_1}.${SO_2}"

Name "${TEN}"
OutFile "dist\VN-Data-Guard-Setup.exe"
BrandingText "${TEN} ${SO}"
RequestExecutionLevel user ; cài riêng cho tài khoản đang dùng, không hỏi quyền quản trị
; Kết quả quét nằm ở $LOCALAPPDATA\VN Data Guard, tách khỏi thư mục cài nên cài đè không mất
InstallDir "$LOCALAPPDATA\Programs\${TEN}"
SetCompressor /SOLID lzma
ManifestDPIAware true
VIProductVersion "${SO_1}.${SO_2}.${SO_3}.${SO_4}"
VIAddVersionKey ProductName "${TEN}"
VIAddVersionKey FileDescription "Bộ cài ${TEN}"
VIAddVersionKey FileVersion "${SO}"
VIAddVersionKey LegalCopyright ""

!define MUI_ICON "vndataguard\static\icon.ico"
!define MUI_UNICON "vndataguard\static\icon.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "bo-cai.bmp"
!define MUI_WELCOMEPAGE_TITLE "Cài đặt ${TEN}"
!define MUI_WELCOMEPAGE_TEXT "Phần mềm tìm dữ liệu cá nhân trong tài liệu của công ty, chạy hoàn toàn trên máy này.$\r$\n$\r$\nChỉ cài cho tài khoản Windows đang dùng, không cần quyền quản trị. Nếu đã có bản cũ, kết quả quét được giữ nguyên.$\r$\n$\r$\nBấm Cài đặt để bắt đầu."
!define MUI_FINISHPAGE_TITLE "Đã cài xong"
!define MUI_FINISHPAGE_TEXT "Mở ${TEN} bằng biểu tượng ngoài Desktop hoặc trong Start Menu."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Mở ${TEN} ngay"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Vietnamese"

; File .exe đang chạy thì Windows không cho mở để ghi. Phải thử trước khi xóa bất cứ thứ gì.
!macro DOI_DONG
    ${If} ${FileExists} "$INSTDIR\${EXE}"
        ${Do}
            ClearErrors
            FileOpen $0 "$INSTDIR\${EXE}" a
            ${IfNot} ${Errors}
                FileClose $0
                ${Break}
            ${EndIf}
            ${IfNot} ${Cmd} `MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "${TEN} đang mở. Hãy đóng phần mềm rồi bấm Retry (Thử lại)." /SD IDCANCEL IDRETRY`
                SetErrorLevel 2
                Quit
            ${EndIf}
        ${Loop}
    ${EndIf}
!macroend

Function .onInit
    ${IfNot} ${RunningX64}
    ${OrIfNot} ${AtLeastWin10}
        MessageBox MB_OK|MB_ICONSTOP "${TEN} cần Windows 10 hoặc 11 bản 64-bit." /SD IDOK
        SetErrorLevel 3
        Quit
    ${EndIf}
FunctionEnd

Section
    !insertmacro DOI_DONG
    RMDir /r "$INSTDIR\_internal" ; không để thư viện của bản cũ nằm lẫn với bản mới
    SetOutPath "$INSTDIR"
    File /r "dist\${TEN}\*"
    WriteUninstaller "$INSTDIR\Go cai dat.exe"
    CreateShortcut "$DESKTOP\${TEN}.lnk" "$INSTDIR\${EXE}"
    CreateShortcut "$SMPROGRAMS\${TEN}.lnk" "$INSTDIR\${EXE}"

    WriteRegStr HKCU "${KHOA}" DisplayName "${TEN}"
    WriteRegStr HKCU "${KHOA}" DisplayVersion "${SO}"
    WriteRegStr HKCU "${KHOA}" DisplayIcon "$INSTDIR\${EXE}"
    WriteRegStr HKCU "${KHOA}" Publisher "${TEN}"
    WriteRegStr HKCU "${KHOA}" InstallLocation "$INSTDIR"
    WriteRegStr HKCU "${KHOA}" UninstallString '"$INSTDIR\Go cai dat.exe"'
    WriteRegStr HKCU "${KHOA}" QuietUninstallString '"$INSTDIR\Go cai dat.exe" /S'
    WriteRegDWORD HKCU "${KHOA}" NoModify 1
    WriteRegDWORD HKCU "${KHOA}" NoRepair 1
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    WriteRegDWORD HKCU "${KHOA}" EstimatedSize $0
SectionEnd

Section Uninstall
    !insertmacro DOI_DONG
    ; chỉ xóa đúng những thứ bộ cài đã đặt vào, thư mục còn file khác thì để lại
    RMDir /r "$INSTDIR\_internal"
    Delete "$INSTDIR\${EXE}"
    Delete "$INSTDIR\Go cai dat.exe"
    RMDir "$INSTDIR"
    Delete "$DESKTOP\${TEN}.lnk"
    Delete "$SMPROGRAMS\${TEN}.lnk"
    DeleteRegKey HKCU "${KHOA}"
    ${If} ${FileExists} "$LOCALAPPDATA\${TEN}\*"
        ${If} ${Cmd} `MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Xóa luôn kết quả quét và các dấu Nhận nhầm đã lưu trên máy này?$\r$\n$\r$\nChọn No (Không) nếu bạn sẽ cài lại." /SD IDNO IDYES`
            RMDir /r "$LOCALAPPDATA\${TEN}"
        ${EndIf}
    ${EndIf}
SectionEnd
