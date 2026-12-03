#!/usr/bin/env bash
set -euo pipefail

APP_DIR="/var/www/migcool"

echo "🔄 Đang cập nhật phiên bản mới cho Migcool Omnichannel..."
cd "$APP_DIR"
git pull

"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"
"$APP_DIR/.venv/bin/python" "$APP_DIR/manage.py" migrate --noinput
"$APP_DIR/.venv/bin/python" "$APP_DIR/manage.py" collectstatic --noinput

cd "$APP_DIR/migcool-frontend"
npm install
npm run build

systemctl restart migcool-web migcool-telegram migcool-shopee
echo "✅ Đã cập nhật & khởi động lại toàn bộ dịch vụ thành công!"
