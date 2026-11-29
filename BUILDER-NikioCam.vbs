Option Explicit
Dim shell, fso, repo, ps, command, code, retry
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
repo = fso.GetParentFolderName(WScript.ScriptFullName)
ps = shell.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\WindowsPowerShell\v1.0\powershell.exe"
shell.CurrentDirectory = repo
retry = ""
If WScript.Arguments.Count > 0 Then
    If LCase(WScript.Arguments(0)) = "-retry" Then retry = " -Retry"
End If
Do
    command = Chr(34) & ps & Chr(34) & " -NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File " & Chr(34) & repo & "\packaging\builder_gui.ps1" & Chr(34) & retry
    code = shell.Run(command, 0, True)
    retry = ""
Loop While code = 76
If code <> 0 And code <> 2 Then
    MsgBox "Builder NikioCam nie uruchomil sie. Kod: " & code, vbExclamation, "NikioCam"
End If
