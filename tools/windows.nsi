Unicode true
Icon "${SOURCE}\runtime\Jianwei.ico"
RequestExecutionLevel user
Name "见微"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Jianwei"
SetCompressor /SOLID lzma
ShowInstDetails show
Page directory
Page instfiles
Section "见微"
  IfFileExists "$INSTDIR\*.*" 0 clean
  MessageBox MB_OK "请选一个空目录。已有期刊请按升级指南操作，安装器不会覆盖文章和设置。"
  Abort
  clean:
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}\*"
  CreateShortcut "$SMPROGRAMS\见微.lnk" "$INSTDIR\runtime\pythonw.exe" "-B -X utf8 -m jianwei desktop" "$INSTDIR\runtime\Jianwei.ico" 0
  CreateShortcut "$DESKTOP\见微.lnk" "$INSTDIR\runtime\pythonw.exe" "-B -X utf8 -m jianwei desktop" "$INSTDIR\runtime\Jianwei.ico" 0
SectionEnd
