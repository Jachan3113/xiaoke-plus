# 在開始功能表（和桌面，加 -Desktop）放「小克工作室」捷徑。
#   powershell -ExecutionPolicy Bypass -File tools\install-studio-shortcut.ps1 [-Desktop] [-Remove]
param([switch]$Desktop, [switch]$Remove)

$tools = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = (Get-Content (Join-Path $tools '..\plugin\xiaoke-plus\python.txt') -ErrorAction SilentlyContinue | Select-Object -First 1)
if (-not $py) { $py = (Get-Command python -ErrorAction Stop).Source }
$pyw = Join-Path (Split-Path -Parent $py) 'pythonw.exe'
if (-not (Test-Path $pyw)) { $pyw = $py }

$places = @([Environment]::GetFolderPath('Programs'))
if ($Desktop) { $places += [Environment]::GetFolderPath('Desktop') }

$shell = New-Object -ComObject WScript.Shell
foreach ($dir in $places) {
    $lnk = Join-Path $dir '小克工作室.lnk'
    if ($Remove) {
        if (Test-Path $lnk) { Remove-Item $lnk -Confirm:$false; "removed $lnk" }
        continue
    }
    $s = $shell.CreateShortcut($lnk)
    $s.TargetPath = $pyw
    $s.Arguments = '"' + (Join-Path $tools 'studio_app.pyw') + '"'
    $s.WorkingDirectory = $tools
    $s.IconLocation = (Join-Path $tools 'studio_icon.ico') + ',0'
    $s.Description = 'Claude 背景 mod（xiaoke-plus）的工作室：加圖、裁圖、點臉、轉換、套用'
    $s.Save()
    "created $lnk"
}
