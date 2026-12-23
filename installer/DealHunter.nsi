; Deal Hunter Windows installer (built with NSIS on any computer by build_installer.sh)
; Installs for the current user only: no administrator rights needed.

Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"

!ifndef VERSION
  !define VERSION "0.0.0"
!endif
!define APPNAME "Deal Hunter"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\DealHunter"

Name "${APPNAME}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\Deal Hunter"
InstallDirRegKey HKCU "Software\DealHunter" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
BrandingText "${APPNAME} ${VERSION}"

!define MUI_ICON "dealhunter.ico"
!define MUI_UNICON "dealhunter.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TEXT "This will install ${APPNAME} ${VERSION} on your computer.$\r$\n$\r$\nEverything the app needs is included. Nothing else will be downloaded, and no administrator rights are needed.$\r$\n$\r$\nYour saved deals and settings are kept in your own user folder, so they are safe when you update or reinstall.$\r$\n$\r$\nClick Next to continue."
!define MUI_FINISHPAGE_RUN "$INSTDIR\Deal Hunter.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Start Deal Hunter now"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "${APPNAME}"
VIAddVersionKey "FileDescription" "${APPNAME} installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Free software"

Var Attempts

Section "Install"
  ; Close the starter program of a running copy
  nsExec::Exec 'taskkill /f /im "Deal Hunter.exe"'

  ; Wait (up to 60 seconds) until the old app has fully closed: a folder can
  ; only be renamed when no program is using files inside it.
  StrCpy $Attempts 0
  IfFileExists "$INSTDIR\python\*.*" 0 old_files_free
  wait_for_close:
    ClearErrors
    Rename "$INSTDIR\python" "$INSTDIR\python.old"
    IfErrors 0 old_files_free
    IntOp $Attempts $Attempts + 1
    IntCmp $Attempts 60 0 0 close_failed
    Sleep 1000
    Goto wait_for_close
  close_failed:
    IfSilent +2
    MessageBox MB_OK|MB_ICONEXCLAMATION "Please close Deal Hunter and run the installer again."
    Abort "Deal Hunter is still running."
  old_files_free:

  ; Remove the old program files (never your data, which lives elsewhere)
  RMDir /r "$INSTDIR\python.old"
  RMDir /r "$INSTDIR\app"

  SetOutPath "$INSTDIR"
  File "/oname=Deal Hunter.exe" "build\Deal Hunter.exe"
  File "dealhunter.ico"
  File /r "build\python"
  File /r "build\app"

  CreateDirectory "$SMPROGRAMS\Deal Hunter"
  CreateShortcut "$SMPROGRAMS\Deal Hunter\Deal Hunter.lnk" "$INSTDIR\Deal Hunter.exe" "" "$INSTDIR\dealhunter.ico"
  CreateShortcut "$SMPROGRAMS\Deal Hunter\Uninstall Deal Hunter.lnk" "$INSTDIR\Uninstall.exe"
  CreateShortcut "$DESKTOP\Deal Hunter.lnk" "$INSTDIR\Deal Hunter.exe" "" "$INSTDIR\dealhunter.ico"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\DealHunter" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTKEY}" "Publisher" "Deal Hunter project"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\dealhunter.ico"
  WriteRegStr HKCU "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${UNINSTKEY}" "EstimatedSize" "$0"

  ; Automatic update: start the new version again if the app asked for it
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/RELAUNCH" $R1
  IfErrors +2
  Exec '"$INSTDIR\Deal Hunter.exe"'
SectionEnd

Section "Uninstall"
  nsExec::Exec 'taskkill /f /im "Deal Hunter.exe"'
  Sleep 500
  Delete "$DESKTOP\Deal Hunter.lnk"
  RMDir /r "$SMPROGRAMS\Deal Hunter"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\python.old"
  Delete "$INSTDIR\Deal Hunter.exe"
  Delete "$INSTDIR\dealhunter.ico"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTKEY}"
  DeleteRegKey HKCU "Software\DealHunter"
  MessageBox MB_OK "Deal Hunter was removed.$\r$\n$\r$\nYour saved deals and settings were kept in:$\r$\n$LOCALAPPDATA\DealHunter$\r$\nDelete that folder too if you don't need them any more."
SectionEnd
