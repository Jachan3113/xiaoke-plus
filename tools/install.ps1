# 一步安裝 xiaoke-plus（Claude 桌面版 Code 分頁的背景 mod）和小克工作室。可以重複執行。
#   直接雙擊上一層的 install.cmd，或：
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\install.ps1 [-NoLines] [-NoShortcut] [-Check]
#   -NoLines    不裝線稿層（省下模型檔，模型 86 MB）
#   -NoShortcut 不建立開始功能表的「小克工作室」捷徑
#   -Check      只檢查缺什麼，不安裝、不下載、不改任何東西
param([switch]$NoLines, [switch]$NoShortcut, [switch]$Check)

$ErrorActionPreference = "Stop"
$tools = $PSScriptRoot
$root = Split-Path -Parent $tools
$plugin = Join-Path $root "plugin"

# ---------- 找 Python ----------
$py = $null
if (Get-Command python -ErrorAction SilentlyContinue) {
    try { $py = (& python -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')") } catch { $py = $null }
}
if (-not $py) { throw "需要 Python 3.10 以上（python.org，安裝時勾 Add to PATH）。裝好後再執行一次。" }

# ---------- 找 claude 指令（PATH 上沒有就用桌面版附的） ----------
$claude = (Get-Command claude -ErrorAction SilentlyContinue).Source
if (-not $claude) {
    # 桌面版放的位置有兩種：新的在 %LOCALAPPDATA%\Claude-Data\claude_<id>\，舊的在 %APPDATA%\Claude
    $spots = @((Join-Path $env:LOCALAPPDATA "Claude-Data\*\claude-code\*\*\claude.exe"),
               (Join-Path $env:APPDATA "Claude\claude-code\*\*\claude.exe"))
    $claude = Get-ChildItem $spots -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1 -ExpandProperty FullName
}
if (-not $claude) {
    throw ("找不到 claude 指令（PATH、%LOCALAPPDATA%\Claude-Data、%APPDATA%\Claude 都沒有）。" +
           "先安裝 Claude 桌面版並開過一次 Code 分頁，再執行一次。")
}

# ---------- 缺哪些套件 ----------
$packages = [ordered]@{ "numpy" = "numpy"; "cv2" = "opencv-python-headless"; "PIL" = "pillow"; "resvg_py" = "resvg-py" }
$missing = @()
foreach ($module in $packages.Keys) {
    & $py -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('$module') else 1)"
    if ($LASTEXITCODE -ne 0) { $missing += $packages[$module] }
}

if ($Check) {
    "Python : $py"
    "claude : $claude"
    "缺的套件: " + $(if ($missing) { $missing -join ", " } else { "無" })
    "線稿模型: " + $(if (Test-Path (Join-Path $root "models\mle\mle_fp16.onnx")) { "已有" } else { "還沒下載" })
    return
}

Write-Host "1/5 影像套件"
if ($missing) {
    & $py -m pip install --user --quiet $missing
    if ($LASTEXITCODE -ne 0) { throw "套件安裝失敗：$($missing -join ', ')" }
}

Write-Host "2/5 記下這個資料夾和 Python 的位置"
Set-Content -Path (Join-Path $plugin "xiaoke-plus\folder.txt") -Value ($root -replace '\\', '/') -Encoding utf8
Set-Content -Path (Join-Path $plugin "xiaoke-plus\python.txt") -Value $py -Encoding utf8
New-Item -ItemType Directory -Force (Join-Path $root "code\done") | Out-Null

Write-Host "3/5 安裝 mod"
# 舊版用的清單名稱叫 claude-skins：先拿掉，不然會裝成兩份
cmd /c "`"$claude`" plugin uninstall xiaoke-plus@claude-skins >nul 2>&1"
cmd /c "`"$claude`" plugin marketplace remove claude-skins >nul 2>&1"
# 資料夾搬過家：清單還記著舊位置，先拿掉再重新登記（設定和圖不會動）
$old = $null
try {
    $old = (& $claude plugin marketplace list --json 2>$null | Out-String | ConvertFrom-Json) |
        Where-Object { $_.name -eq "xiaoke-plus" } | Select-Object -First 1 -ExpandProperty path
} catch { $old = $null }
if ($old -and ($old.TrimEnd('') -ne $plugin.TrimEnd(''))) {
    Write-Host "    原本裝在 $old，改登記到這裡"
    cmd /c "`"$claude`" plugin uninstall xiaoke-plus@xiaoke-plus >nul 2>&1"
    cmd /c "`"$claude`" plugin marketplace remove xiaoke-plus >nul 2>&1"
}
cmd /c "`"$claude`" plugin marketplace add `"$plugin`" >nul 2>&1"   # 已經加過會回錯誤，不用管
& $claude plugin install xiaoke-plus@xiaoke-plus
if ($LASTEXITCODE -ne 0) { throw "mod 安裝失敗。" }
foreach ($other in "xiaoke-look@xiaoke-look", "theme-examples@anthropic-plugin-directory") {
    cmd /c "`"$claude`" plugin disable $other >nul 2>&1"   # 會搶同一個背景的外掛
}

Write-Host "4/5 線稿層"
$linesNote = ""
if ($NoLines) {
    $linesNote = "沒裝線稿層；之後要裝再執行 tools\install-lines.ps1。"
} else {
    try { & (Join-Path $tools "install-lines.ps1") -Python $py }
    catch { $linesNote = "線稿層沒裝成（$($_.Exception.Message)）。其他功能可以用；之後再執行 tools\install-lines.ps1。" }
}

Write-Host "5/5 工作室捷徑"
$shortcutNote = ""
if (-not $NoShortcut) {
    # 捷徑只是方便：建不成不該讓整個安裝看起來失敗
    try { & (Join-Path $tools "install-studio-shortcut.ps1") | Out-Null }
    catch { $shortcutNote = "捷徑沒建成（$($_.Exception.Message)）。其他都裝好了；工作室可以用 /xiaoke studio 開。" }
}

if ($linesNote) { Write-Host $linesNote -ForegroundColor Yellow }
if ($shortcutNote) { Write-Host $shortcutNote -ForegroundColor Yellow }
Write-Host "完成。完全重開 Claude，開一個 Code 工作階段、送一則訊息，再打 /xiaoke。" -ForegroundColor Green
