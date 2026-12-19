' 福商二课监控 —— 无窗口启动采集器与面板
' 放在「启动」文件夹里，登录后自动静默运行

Set sh = CreateObject("WScript.Shell")
dir = "D:\DSH1\fjbu-2class"
sh.CurrentDirectory = dir

On Error Resume Next
sh.Run "pythonw.exe monitor.py --loop", 0, False
sh.Run "pythonw.exe panel.py", 0, False