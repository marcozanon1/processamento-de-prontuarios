Unicode true
Target amd64-unicode
!include "MUI2.nsh"
Name "SAME digital (homologação)"
OutFile "SAME-digital.exe"
!define MUI_ICON "app\same.ico"
!define MUI_UNICON "app\same.ico"
InstallDir "$LOCALAPPDATA\Programs\Prontuarios"
RequestExecutionLevel user
SetCompressor /SOLID zlib
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Prontuarios"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "PortugueseBR"

Section
  SetOutPath "$INSTDIR\app"
  File /r "app\*"
  WriteUninstaller "$INSTDIR\Desinstalar.exe"
  Delete "$SMPROGRAMS\Prontuários.lnk"
  CreateShortcut "$SMPROGRAMS\SAME digital.lnk" "$INSTDIR\app\pythonw.exe" "-B -m iniciar" "$INSTDIR\app\same.ico"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\app\same.ico"
  WriteRegStr HKCU "${KEY}" "DisplayName" "SAME digital (homologação)"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\SAME digital.lnk"
  DeleteRegKey HKCU "${KEY}"
  !include "remove.nsh"
  RMDir "$INSTDIR\app"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
SectionEnd
