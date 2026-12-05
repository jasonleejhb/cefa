' Silent Background Launcher for CEFA Live Services
Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Apps\CEFA\Live"
WshShell.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""C:\Apps\CEFA\Live\service_control.ps1"" -Action start", 0, False
