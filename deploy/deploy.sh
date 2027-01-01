#!/usr/bin/env bash
# One-shot deploy from the main checkout: pull -> deps -> DB migrate -> restart API -> rebuild SPAs.
# Migrations run automatically here (flask db upgrade) so schema is always applied before restart.
set -euo pipefail
ROOT=/development/projects/baytara

echo "==> pull"
git -C "$ROOT" pull --ff-only origin main

echo "==> backend deps + migrations"
cd "$ROOT/backend"
.venv/bin/pip install -q -r requirements.txt
# DATABASE_URL comes from backend/.env (load_dotenv); upgrade is idempotent
FLASK_APP=wsgi.py .venv/bin/flask db upgrade

echo "==> install units, restart API"
for unit in baytara-backend.service baytara-payments.service baytara-payments.timer \
            baytara-payments-daily.service baytara-payments-daily.timer baytara-db-firewall.service \
            baytara-traffic.service baytara-traffic.timer; do
  sudo install -m 644 "$ROOT/deploy/$unit" "/etc/systemd/system/$unit"
done
sudo install -m 644 "$ROOT/deploy/baytara-logrotate.conf" /etc/logrotate.d/baytara
sudo systemctl daemon-reload
sudo systemctl restart baytara-backend
sudo systemctl enable --now baytara-db-firewall.service baytara-payments.timer baytara-payments-daily.timer \
  baytara-traffic.timer

echo "==> build + publish main site"
cd "$ROOT/frontend/web"
npm install --no-audit --no-fund --silent
npm run build
sudo rsync -a --delete --chmod=D755,F644 dist/ /var/www/baytara/
sudo chown -R www-data:www-data /var/www/baytara

echo "==> build + publish admin portal"
cd "$ROOT/frontend/admin"
npm install --no-audit --no-fund --silent
npm run build
sudo rsync -a --delete --chmod=D755,F644 dist/ /var/www/baytara-admin/
sudo chown -R www-data:www-data /var/www/baytara-admin

echo "==> build + publish instructor portal"
cd "$ROOT/frontend/instructor"
npm install --no-audit --no-fund --silent
npm run build
sudo rsync -a --delete --chmod=D755,F644 dist/ /var/www/baytara-instructor/
sudo chown -R www-data:www-data /var/www/baytara-instructor

echo "==> install + validate Nginx configuration"
sudo install -m 644 "$ROOT/deploy/nginx-rate-limits.conf" /etc/nginx/conf.d/baytara-rate-limits.conf
sudo install -m 644 "$ROOT/deploy/nginx-security-headers.conf" /etc/nginx/snippets/baytara-security.conf
sudo install -m 644 "$ROOT/deploy/nginx-cloudflare-realip.conf" /etc/nginx/snippets/baytara-cloudflare-realip.conf
sudo install -m 644 "$ROOT/deploy/nginx-baytara.conf" /etc/nginx/sites-available/baytara
sudo nginx -t
sudo systemctl reload nginx

echo "==> deploy done: $(date)"
