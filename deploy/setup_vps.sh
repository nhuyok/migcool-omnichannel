#!/usr/bin/env bash
set -euo pipefail

# Script cài đặt tự động Migcool Omnichannel lên Ubuntu 24.04 / 22.04 VPS
# Cách chạy:
#   sudo bash /var/www/migcool/deploy/setup_vps.sh migcool.duckdns.org your-email@gmail.com

DOMAIN="${1:-migcool.duckdns.org}"
EMAIL="${2:-nguyenthenhathuy267@gmail.com}"
APP_DIR="/var/www/migcool"

echo "============================================================"
echo "🚀 Đang cài đặt Migcool Omnichannel cho tên miền: $DOMAIN"
echo "============================================================"

# 1. Tạo 2GB Swap (giúp VPS 1GB RAM build Vite/React mượt không bị hết RAM)
if [ ! -f /swapfile ]; then
  echo "[1/7] Đang tạo 2GB Swap RAM ảo..."
  fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
else
  echo "[1/7] Đã có Swap, bỏ qua."
fi

# 2. Cài đặt gói hệ thống (Python, Node.js 20, Nginx, Certbot SSL)
echo "[2/7] Đang cài Python, Node.js 20, Nginx và Certbot SSL..."
apt-get update -y
apt-get install -y curl git nginx certbot python3-certbot-nginx python3-venv python3-pip build-essential

if ! command -v node >/dev/null 2>&1 || [ "$(node -v | cut -d. -f1 | tr -d v)" -lt 22 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  apt-get install -y nodejs
fi

# 3. Đảm bảo .env có cấu hình domain production
echo "[3/7] Kiểm tra tệp môi trường .env..."
cd "$APP_DIR"
if [ ! -f "$APP_DIR/.env" ]; then
  echo "⚠️  Chưa tìm thấy $APP_DIR/.env! Hãy copy file .env từ máy bạn lên trước rồi chạy lại script."
  exit 1
fi

sed -i 's/\r$//' "$APP_DIR/.env"
grep -q "^DJANGO_ALLOWED_HOSTS=" "$APP_DIR/.env" || echo "DJANGO_ALLOWED_HOSTS=$DOMAIN" >> "$APP_DIR/.env"
grep -q "^CSRF_TRUSTED_ORIGINS=" "$APP_DIR/.env" || echo "CSRF_TRUSTED_ORIGINS=https://$DOMAIN" >> "$APP_DIR/.env"
grep -q "^CORS_ALLOWED_ORIGINS=" "$APP_DIR/.env" || echo "CORS_ALLOWED_ORIGINS=https://$DOMAIN,http://localhost:5173" >> "$APP_DIR/.env"

# 4. Cài đặt môi trường Python & chạy migrate
echo "[4/7] Cài đặt Python virtualenv và thư viện Backend..."
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"
"$APP_DIR/.venv/bin/python" "$APP_DIR/manage.py" migrate --noinput
"$APP_DIR/.venv/bin/python" "$APP_DIR/manage.py" collectstatic --noinput

# 5. Build Frontend React (Vite)
echo "[5/7] Đang build giao diện Frontend (React/Vite)..."
cd "$APP_DIR/migcool-frontend"
npm install
npm run build

# 6. Tạo 3 dịch vụ systemd chạy ngầm 24/7 (Backend Web + Telegram Bot + Shopee Pancake Sync)
echo "[6/7] Tạo 3 dịch vụ chạy nền 24/7 (systemd)..."

cat > /etc/systemd/system/migcool-web.service <<EOF
[Unit]
Description=Migcool Omnichannel Django API (Gunicorn)
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$APP_DIR/.venv/bin/gunicorn migcool_api.wsgi:application --bind 127.0.0.1:8000 --workers 2 --threads 4 --timeout 120
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/migcool-telegram.service <<EOF
[Unit]
Description=Migcool Telegram Bot Poller
After=network.target migcool-web.service

[Service]
Type=simple
User=root
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$APP_DIR/.venv/bin/python $APP_DIR/manage.py run_telegram_bot
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/migcool-shopee.service <<EOF
[Unit]
Description=Migcool Shopee Pancake Sync
After=network.target migcool-web.service

[Service]
Type=simple
User=root
WorkingDirectory=$APP_DIR
EnvironmentFile=$APP_DIR/.env
ExecStart=$APP_DIR/.venv/bin/python $APP_DIR/manage.py run_pancake_sync
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable --now migcool-web migcool-telegram migcool-shopee

# 7. Cấu hình Nginx + Cấp chứng chỉ SSL HTTPS miễn phí (Let's Encrypt)
echo "[7/7] Cấu hình Nginx & cài khóa xanh HTTPS cho $DOMAIN..."

cat > /etc/nginx/sites-available/migcool <<EOF
server {
    listen 80;
    server_name $DOMAIN;

    client_max_body_size 20M;

    # Backend API & Webhooks & Admin & Privacy Policy
    location ~ ^/(api|admin|privacy-policy) {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 120s;
    }

    # Django Static Files (Admin CSS/JS)
    location /static/ {
        alias $APP_DIR/staticfiles/;
    }

    # Frontend React SPA
    location / {
        root $APP_DIR/migcool-frontend/dist;
        index index.html;
        try_files \$uri \$uri/ /index.html;
    }
}
EOF

ln -sf /etc/nginx/sites-available/migcool /etc/nginx/sites-enabled/migcool
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

# Mở cổng firewall nếu ufw đang bật
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  ufw allow 'Nginx Full' || true
fi

# Cấp HTTPS SSL tự động
certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos -m "$EMAIL" --redirect

chmod +x "$APP_DIR/deploy/update_vps.sh"

echo "============================================================"
echo "✅ TRIỂN KHAI HOÀN TẤT 100%!"
echo "🌐 Website của bạn: https://$DOMAIN"
echo "📘 Facebook Webhook: https://$DOMAIN/api/webhooks/facebook/"
echo "📸 Instagram Webhook: https://$DOMAIN/api/webhooks/instagram/"
echo "============================================================"
