Unicode true
RequestExecutionLevel user
ManifestDPIAware true
!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "WordFunc.nsh"
!include "FileFunc.nsh"
!define NAME "Calico Active Conversations"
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
!define MUI_WELCOMEPAGE_TEXT "Keep your local Codex conversations on one task board. Close a task for now and it returns when new work starts.$\r$\n$\r$\nSetup installs version ${VER} for your Windows account. Chats stay on this PC. The board checks GitHub daily and installs verified updates while running. You can turn this off in Help."
!define MUI_WELCOMEPAGE_BUTTON "Install"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Your task board is ready"
!define MUI_FINISHPAGE_TEXT "Open Calico Active Conversations from Windows Start any time. Your board runs in your browser and reads local Codex chat metadata."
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
FunctionEnd

Function DesktopLink
  SetOutPath "$AppDir"
  CreateShortcut "$DESKTOP\${NAME}.lnk" "$AppDir\pythonw.exe" '-I -B "$AppDir\board.py"' "$AppDir\board.ico" 0 SW_SHOWNORMAL "" "View active Codex conversations"
FunctionEnd

Function Launch
  SetOutPath "$AppDir"
  Exec '"$AppDir\pythonw.exe" -I -B "$AppDir\board.py"'
FunctionEnd

Section "Board"
  SetOutPath "$AppDir"
  SetOverwrite ifdiff
  File "${OUT}\payload\*.*"
  File "${OUT}\board.ico"
  File "${OUT}\VerifyRelease.exe"
  File "board.py"
  File "updates.py"
  File "board.js"
  File "index.html"
  File "style.css"
  File "mark.svg"
  File "VERSION"
  File "README.md"
  File "NOTICE.txt"
  ClearErrors
  ExecWait '"$AppDir\pythonw.exe" -I -B "$AppDir\board.py" --self-test' $0
  IfErrors failed
  StrCmp $0 0 passed
  failed:
    MessageBox MB_ICONSTOP|MB_OK "The new files did not pass the startup test. Setup could not finish." /SD IDOK
    SetErrorLevel 1
    Abort
  passed:
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  ClearErrors
  CreateShortcut "$SMPROGRAMS\${NAME}.lnk" "$AppDir\pythonw.exe" '-I -B "$AppDir\board.py"' "$AppDir\board.ico" 0 SW_SHOWNORMAL "" "View active Codex conversations"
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
  FileOpen $0 "$INSTDIR\current.txt" w
  FileWrite $0 "${VER}"
  FileClose $0
  IfErrors failed
  SetErrorLevel 0
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  StrCpy $INSTDIR "${ROOT}"
  FileOpen $0 "$INSTDIR\current.txt" w
  FileWrite $0 "remove"
  FileClose $0
  Sleep 1700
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

