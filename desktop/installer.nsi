; Windows installer and uninstaller for the current user only (no administrator prompt).
; Build after `cargo build --release`:  makensis installer.nsi
Unicode true
!include MUI2.nsh
!define NAME "Monkey Cursor"
!define VERSION "1.2.2"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${NAME}"
!define RUNKEY "Software\Microsoft\Windows\CurrentVersion\Run"

Name "${NAME}"
OutFile "target\release\Monkey-Cursor-Setup-${VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\${NAME}"
RequestExecutionLevel user
!define MUI_ICON "app\icons\icon.ico"
!define MUI_UNICON "app\icons\icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\monkey-cursor.exe"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; Ask the app to quit (it restores the pointer itself), force it only if it will not,
; then reload the normal pointers in case it was killed.
!macro CloseApp un
Function ${un}CloseApp
  StrCpy $1 0
  ask:
    nsExec::Exec '"$SYSDIR\taskkill.exe" /IM monkey-cursor.exe'
    Pop $0
    StrCmp $0 128 closed   ; 128 = not running
    Sleep 250
    IntOp $1 $1 + 1
    IntCmp $1 20 0 ask
    nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM monkey-cursor.exe'
    Pop $0
  closed:
    Sleep 1000             ; the watcher restores the pointer and exits by itself
    nsExec::Exec '"$SYSDIR\taskkill.exe" /F /IM mc-watch.exe'
    Pop $0
    System::Call 'user32::SystemParametersInfoW(i 0x57, i 0, p 0, i 0)' ; SPI_SETCURSORS
    Sleep 500
FunctionEnd
!macroend
!insertmacro CloseApp ""
!insertmacro CloseApp "un."

Section
  Call CloseApp
  SetOutPath "$INSTDIR"
  File "target\release\monkey-cursor.exe"
  File "target\release\mc-watch.exe"
  File "..\LICENSE"
  File "..\docs\LICENCES.md"
  File "..\docs\THIRD-PARTY-LICENCES.txt"
  File "..\docs\RUST-STD-COPYRIGHT.html"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$INSTDIR\monkey-cursor.exe"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "${NAME}"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\monkey-cursor.exe"
  WriteRegStr HKCU "${UNKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNKEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Call un.CloseApp
  DeleteRegValue HKCU "${RUNKEY}" "${NAME}"
  Delete "$SMPROGRAMS\${NAME}.lnk"
  Delete "$INSTDIR\monkey-cursor.exe"
  Delete "$INSTDIR\mc-watch.exe"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\LICENCES.md"
  Delete "$INSTDIR\THIRD-PARTY-LICENCES.txt"
  Delete "$INSTDIR\RUST-STD-COPYRIGHT.html"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  RMDir /r "$LOCALAPPDATA\com.monkeycursor.app" ; WebView2 cache; saved settings are kept
  DeleteRegKey HKCU "${UNKEY}"
SectionEnd
