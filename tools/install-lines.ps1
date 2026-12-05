# 線稿層（乾淨的黑色線條）：只需要一個模型檔 models\mle\mle_fp16.onnx（86 MB，下載壓縮檔約 64 MB），
# 用 OpenCV 跑，不需要 PyTorch。沒有這個檔其他功能照常。install.ps1 會呼叫它，可以重複執行。
param([string]$Python = "python", [string]$ModelUrl = "")

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Windows PowerShell 的進度列會讓下載慢很多
# 模型檔放在另一個 repo（不讓主 repo 每次下載都背 86 MB）；.zip 或 .onnx 都可以。
if (-not $ModelUrl) { $ModelUrl = "https://github.com/Jachan3113/xiaoke-plus-model/raw/main/mle_fp16.onnx" }
$ModelSha256 = "5a357eb941d657557b66d58374177547bb7c85881177d859cf81671587797c44"   # mle_fp16.onnx

$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root "models\mle"
$model = Join-Path $dir "mle_fp16.onnx"

& $Python -c "import sys, cv2; sys.exit(0 if tuple(int(x) for x in cv2.__version__.split('.')[:2]) >= (5, 1) else 1)"
if ($LASTEXITCODE -ne 0) {
    Write-Host "  更新 OpenCV（線稿只在 5.1 以上測過）"
    & $Python -m pip install --user --quiet --upgrade "opencv-python-headless>=5.1"
    if ($LASTEXITCODE -ne 0) { throw "OpenCV 更新失敗" }
}

if (-not (Test-Path $model)) {
    if (-not $ModelUrl) { throw "缺 models\mle\mle_fp16.onnx，而且還沒設定下載網址" }
    New-Item -ItemType Directory -Force $dir | Out-Null
    Write-Host "  下載線稿模型"
    if ($ModelUrl -like "*.zip") {
        Invoke-WebRequest $ModelUrl -OutFile "$model.zip" -UseBasicParsing
        Expand-Archive "$model.zip" -DestinationPath $dir -Force
        Remove-Item "$model.zip" -Confirm:$false
        if (-not (Test-Path $model)) { throw "壓縮檔裡沒有 mle_fp16.onnx" }
    } else {
        Invoke-WebRequest $ModelUrl -OutFile "$model.part" -UseBasicParsing   # 下載完才改名，中斷不會留下壞檔
        Move-Item "$model.part" $model -Force
    }
    # 下載來的檔案要和發佈的那份逐位元組相同，不然刪掉（被換掉或下載壞掉）
    $hash = (Get-FileHash $model -Algorithm SHA256).Hash.ToLower()
    if ($hash -ne $ModelSha256) {
        Remove-Item $model -Confirm:$false
        throw "線稿模型的 SHA256 不對（拿到 $hash），已刪除；請回報"
    }
}
Write-Host "  線稿層可以用了"
