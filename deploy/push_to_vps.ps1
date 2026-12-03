param(
    [string]$ServerIp = "45.117.177.96",
    [string]$Domain = "migcool.duckdns.org",
    [string]$Email = "nguyenthenhathuy267@gmail.com",
    [switch]$Init,
    [switch]$RunCleanup
)

$ErrorActionPreference = "Stop"

$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$BundlePath = Join-Path $env:TEMP "migcool_bundle.tar.gz"

if (Test-Path $BundlePath) {
    Remove-Item $BundlePath -Force
}

Write-Host "============================================================" -ForegroundColor Cyan
if ($Init) {
    Write-Host "📦 Đang đóng gói toàn bộ dự án (kèm .env & db.sqlite3) để cài lần đầu..." -ForegroundColor Cyan
} else {
    Write-Host "📦 Đang đóng gói code mới (giữ nguyên database trên VPS)..." -ForegroundColor Cyan
}

$TarArgs = @(
    "-czf", $BundlePath,
    "-C", $ProjectDir,
    "--exclude=node_modules",
    "--exclude=.venv",
    "--exclude=__pycache__",
    "--exclude=*.pyc",
    "--exclude=.git",
    "--exclude=migcool-frontend/dist",
    "--exclude=staticfiles",
    "--exclude=.pytest_cache"
)

if (-not $Init) {
    $TarArgs += "--exclude=db.sqlite3"
    $TarArgs += "--exclude=db.sqlite3-journal"
    $TarArgs += "--exclude=db.sqlite3-wal"
    $TarArgs += "--exclude=db.sqlite3-shm"
    $TarArgs += "--exclude=.env"
}

$TarArgs += "."

& tar.exe @TarArgs
if ($LASTEXITCODE -ne 0) {
    throw "Đóng gói tar thất bại!"
}

$SizeKB = [math]::Round((Get-Item $BundlePath).Length / 1KB, 1)
Write-Host "✅ Đóng gói xong ($SizeKB KB). Đang tải lên VPS $ServerIp..." -ForegroundColor Green
Write-Host "👉 Nhập/dán mật khẩu root của VPS (khi gõ sẽ không hiện dấu sao, dán xong bấm Enter):" -ForegroundColor Yellow

& scp.exe $BundlePath "root@${ServerIp}:/tmp/migcool_bundle.tar.gz"
if ($LASTEXITCODE -ne 0) {
    throw "Tải file lên VPS thất bại! Kiểm tra lại IP/mật khẩu root."
}

Write-Host "`n🚀 Đang giải nén và chạy cài đặt trên VPS $ServerIp..." -ForegroundColor Cyan
Write-Host "👉 Nhập/dán lại mật khẩu root 1 lần nữa:" -ForegroundColor Yellow

if ($Init) {
    $RemoteCmd = "mkdir -p /var/www/migcool && tar -xzf /tmp/migcool_bundle.tar.gz -C /var/www/migcool && rm -f /tmp/migcool_bundle.tar.gz && sed -i 's/\r$//' /var/www/migcool/deploy/*.sh && bash /var/www/migcool/deploy/setup_vps.sh '$Domain' '$Email'"
} else {
    $CleanupStep = if ($RunCleanup) { " && ./.venv/bin/python manage.py cleanup_test_data" } else { "" }
    $RemoteCmd = "tar -xzf /tmp/migcool_bundle.tar.gz -C /var/www/migcool && rm -f /tmp/migcool_bundle.tar.gz && cd /var/www/migcool && ./.venv/bin/pip install -r requirements.txt && ./.venv/bin/python manage.py migrate --noinput${CleanupStep} && ./.venv/bin/python manage.py collectstatic --noinput && cd /var/www/migcool/migcool-frontend && npm install && npm run build && sed -i 's/helpdesk_api\.wsgi/migcool_api.wsgi/g' /etc/systemd/system/migcool-web.service && sed -i 's/helpdesk-frontend\/dist/migcool-frontend\/dist/g' /etc/nginx/sites-available/migcool && systemctl daemon-reload && nginx -t && systemctl reload nginx && systemctl restart migcool-web migcool-telegram migcool-shopee && rm -rf /var/www/migcool/helpdesk_api /var/www/migcool/helpdesk-frontend && echo '✅ CẬP NHẬT VPS THÀNH CÔNG!'"
}

& ssh.exe -t "root@${ServerIp}" $RemoteCmd

Remove-Item $BundlePath -Force -ErrorAction SilentlyContinue
