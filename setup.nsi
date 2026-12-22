Unicode true
RequestExecutionLevel user
ManifestDPIAware true
!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "WordFunc.nsh"
!include "FileFunc.nsh"
!define NAME "Calico Active Conversations"
!define APP "CalicoActiveConversations.exe"
!define STARTUP "Software\Microsoft\Windows\CurrentVersion\Run"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\CalicoActiveConversations"
!define ROOT "$LOCALAPPDATA\Programs\Calico Active Conversations"
Name "${NAME}"
OutFile "${OUT}\CalicoActiveConversations-Setup.exe"
InstallDir "${ROOT}"
BrandingText "Calico Design Co.     /     ${VER}"
SetCompressor /SOLID lzma
SetCompressorDictSize 16
VIProductVersion "${VER}.0"
VIAddVersionKey "ProductName" "${NAME}"
VIAddVersionKey "CompanyName" "Calico Design Co."
VIAddVersionKey "FileDescription" "${NAME} Setup"
VIAddVersionKey "FileVersion" "${VER}"
VIAddVersionKey "ProductVersion" "${VER}"
VIAddVersionKey "LegalCopyright" "Copyright 2026 Calico Design Co."
!define MUI_ICON "${OUT}\board.ico"
!define MUI_UNICON "${OUT}\board.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${OUT}\welcome.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${OUT}\welcome.bmp"
!define MUI_WELCOMEPAGE_TITLE "Calico Active Conversations"
!define MUI_WELCOMEPAGE_TEXT "Keep your local Codex conversations in a desktop window. A red question mark on the tray icon tells you when to check Codex.$\r$\n$\r$\nVersion ${VER} starts in the tray at sign-in and can send Windows notifications. Change these and automatic GitHub updates in Settings. Requires Microsoft Edge WebView2 Runtime."
!define MUI_WELCOMEPAGE_BUTTON "Install"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Your task board is ready"
!define MUI_FINISHPAGE_TEXT "Open Calico Active Conversations from Windows Start. Closing or minimizing the window keeps the board running in the system tray. Right-click the tray icon to exit."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION Launch
!define MUI_FINISHPAGE_RUN_TEXT "Open Calico Active Conversations"
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Add a desktop shortcut"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION DesktopLink
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Var Prev
Var AppDir
Var Handle
Var VerifyOnly

Function .onInit
  SetShellVarContext current
  StrCpy $INSTDIR "${ROOT}"
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONSTOP "Windows 10 or 11 on a 64-bit PC is required." /SD IDOK
    Abort
  ${EndIf}
  System::Call 'kernel32::CreateMutexW(p 0,i 0,w "Local\CalicoActiveConversationsSetup")p.r0 ?e'
  Pop $1
  StrCpy $Handle $0
  StrCmp $1 183 0 +2
    Abort
  ReadRegStr $Prev HKCU "${KEY}" "DisplayVersion"
  ${GetParameters} $2
  ClearErrors
  ${GetOptions} $2 "/UPDATE" $3
  ${IfNot} ${Errors}
    StrCmp $Prev "" 0 +2
      Abort
  ${EndIf}
  ${If} $Prev != ""
    ${VersionCompare} "$Prev" "${VER}" $1
    ${If} $1 = 1
      MessageBox MB_OK|MB_ICONSTOP "A newer version is already installed." /SD IDOK
      Abort
    ${EndIf}
  ${EndIf}
  StrCpy $AppDir "$INSTDIR\app-${VER}"
  ${GetParameters} $2
  ClearErrors
  ${GetOptions} $2 "/VERIFYONLY" $3
  ${IfNot} ${Errors}
    InitPluginsDir
    StrCpy $VerifyOnly "yes"
    StrCpy $AppDir "$PLUGINSDIR\verify"
  ${EndIf}
FunctionEnd

Function DesktopLink
  SetOutPath "$AppDir"
  CreateShortcut "$DESKTOP\${NAME}.lnk" "$AppDir\${APP}" "" "$AppDir\board.ico" 0 SW_SHOWNORMAL "" "View active Codex conversations"
FunctionEnd

Function Launch
  SetOutPath "$AppDir"
  Exec '"$AppDir\${APP}"'
FunctionEnd

Section "Board"
  SetOutPath "$AppDir"
  SetOverwrite ifdiff
  File "${OUT}\payload\*.*"
  File "${OUT}\board.ico"
  File "${OUT}\${APP}"
  File "${OUT}\VerifyRelease.exe"
  File "board.py"
  File "updates.py"
  File "board.js"
  File "notepad.js"
  File "index.html"
  File "style.css"
  File "mark.svg"
  File "VERSION"
  File "README.md"
  File "NOTICE.txt"
  ClearErrors
  ExecWait '"$AppDir\pythonw.exe" -I -B "$AppDir\board.py" --self-test' $0
  IfErrors failed
  StrCmp $0 0 0 failed
  ClearErrors
  ExecWait '"$AppDir\${APP}" --self-test' $0
  IfErrors failed
  StrCmp $0 0 passed
  MessageBox MB_ICONSTOP|MB_OK "The desktop window needs Microsoft Edge WebView2 Runtime. Install or repair that runtime, then retry setup." /SD IDOK
  SetErrorLevel 2
  Abort
  failed:
    MessageBox MB_ICONSTOP|MB_OK "The new files did not pass the startup test. Setup could not finish." /SD IDOK
    SetErrorLevel 1
    Abort
  passed:
  StrCmp $VerifyOnly "yes" complete
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  ClearErrors
  CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$AppDir\${APP}" "" "$AppDir\board.ico" 0 SW_SHOWNORMAL "" "View active Codex conversations"
  IfErrors failed
  ; Preserve a disabled startup preference across subsequent updates.
  ReadRegStr $2 HKCU "${STARTUP}" "${NAME}"
  ReadRegDWORD $3 HKCU "${KEY}" "DesktopSettings"
  ${If} $3 != 1
  ${OrIf} $2 != ""
    WriteRegStr HKCU "${STARTUP}" "${NAME}" '"$AppDir\${APP}" --startup'
  ${EndIf}
  WriteRegDWORD HKCU "${KEY}" "DesktopSettings" 1
  IfFileExists "$DESKTOP\${NAME}.lnk" 0 +2
    Call DesktopLink
  WriteRegStr HKCU "${KEY}" "DisplayName" "${NAME}"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VER}"
  WriteRegStr HKCU "${KEY}" "Publisher" "Calico Design Co."
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$AppDir\board.ico"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "URLInfoAbout" "https://github.com/CalicoDesignCo/calico-active-conversations"
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  ClearErrors
  FileOpen $0 "$INSTDIR\current.txt" w
  FileWrite $0 "${VER}"
  FileClose $0
  IfErrors failed
  complete:
  SetErrorLevel 0
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  StrCpy $INSTDIR "${ROOT}"
  FileOpen $0 "$INSTDIR\current.txt" w
  FileWrite $0 "remove"
  FileClose $0
  Sleep 2600
  DeleteRegValue HKCU "${STARTUP}" "${NAME}"
  Delete "$SMPROGRAMS\${NAME}.lnk"
  Delete "$DESKTOP\${NAME}.lnk"
  DeleteRegKey HKCU "${KEY}"
  FindFirst $0 $1 "$INSTDIR\app-*"
  loop:
  StrCmp $1 "" done
  IfFileExists "$INSTDIR\$1\VERSION" 0 next
  System::Call 'kernel32::GetFileAttributesW(w "$INSTDIR\$1")i.r2'
  IntOp $2 $2 & 0x400
  IntCmp $2 0 +1 next next
  !include "${OUT}\owned-files.nsh"
  RMDir "$INSTDIR\$1"
  next:
  FindNext $0 $1
  Goto loop
  done:
  FindClose $0
  Delete "$INSTDIR\current.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
