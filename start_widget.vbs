Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = baseDir & "\.venv\Scripts\pythonw.exe"
scriptPath = baseDir & "\run_widget.py"
shell.Run """" & pythonw & """ """ & scriptPath & """", 0, False
