Unicode true
Target amd64-unicode
!include "MUI2.nsh"
Name "Prontuários (homologação)"
OutFile "Prontuarios.exe"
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
  CreateShortcut "$SMPROGRAMS\Prontuários.lnk" "$INSTDIR\app\pythonw.exe" "-B -m iniciar"
  WriteRegStr HKCU "${KEY}" "DisplayName" "Prontuários (homologação)"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\Prontuários.lnk"
  DeleteRegKey HKCU "${KEY}"
  !include "remove.nsh"
  RMDir "$INSTDIR\app"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
SectionEnd
