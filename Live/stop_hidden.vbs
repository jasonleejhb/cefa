' Silent Background Stopper for CEFA Live Services
Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Apps\CEFA\Live"
WshShell.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""C:\Apps\CEFA\Live\service_control.ps1"" -Action stop", 0, False
