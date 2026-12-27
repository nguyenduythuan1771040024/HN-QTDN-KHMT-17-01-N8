#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

exec 9>>.odoo-wsl.lock
if ! flock -n 9 || python3 scripts/odoo_process.py status --quiet; then
    printf '%s\n' 'Odoo đã chạy hoặc đang khởi tạo. Dùng ./status.sh để kiểm tra.' >&2
    exit 1
fi

packages=(curl ca-certificates postgresql postgresql-client build-essential
          libldap2-dev libsasl2-dev libpq-dev libxml2-dev libxslt1-dev libffi-dev)
missing=()
for package in "${packages[@]}"; do
    if [[ $(dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null) != installed ]]; then
        missing+=("$package")
    fi
done
if ((${#missing[@]})); then
    sudo apt-get update
    sudo apt-get install -y "${missing[@]}"
fi

if ! pg_isready -q; then
    sudo systemctl start postgresql
    pg_isready
fi
db_user=$(id -un)
if ! psql -d postgres -Atqc 'SELECT 1' >/dev/null 2>&1; then
    sudo -u postgres createuser --createdb "$db_user"
fi

uv_bin=$(command -v uv || true)
if [[ -z $uv_bin ]]; then
    uv_bin="$HOME/.local/bin/uv"
fi
if [[ ! -x $uv_bin ]]; then
    curl -fsSL https://astral.sh/uv/install.sh |
        env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh
    uv_bin="$HOME/.local/bin/uv"
fi

if [[ ! -x venv/bin/python ]]; then
    "$uv_bin" venv --python 3.12 venv
fi
requirements_hash=$(sha256sum requirements.txt | cut -d ' ' -f 1)
stamp=venv/.ttdn-requirements
if [[ ! -f $stamp || $(cat "$stamp") != "$requirements_hash" ]]; then
    "$uv_bin" pip install --python venv/bin/python -r requirements.txt
    printf '%s\n' "$requirements_hash" > "$stamp"
fi

config=odoo-wsl.conf
default_database=${ODOO_DATABASE:-erp_nhom8}
port=${ODOO_HTTP_PORT:-8069}
if [[ ! $default_database =~ ^[a-z_][a-z0-9_]{0,62}$ || ! $port =~ ^[0-9]{1,5}$ ]] ||
   ((10#$port < 1024 || 10#$port > 65535)); then
    printf 'Set a valid ODOO_DATABASE name and ODOO_HTTP_PORT (1024-65535).\n' >&2
    exit 2
fi

if [[ ! -e $config ]]; then
    (umask 077; cat > "$config" <<EOF
[options]
addons_path = addons
db_user = $db_user
db_name = $default_database
list_db = False
http_interface = 127.0.0.1
http_port = $port
EOF
    )
elif [[ -z ${ODOO_DATABASE:-} ]]; then
    # Tự động chuyển cấu hình mặc định cũ (ttdn_odoo20) sang erp_nhom8 khi git pull,
    # không xóa DB cũ trên máy người dùng để đảm bảo an toàn dữ liệu.
    venv/bin/python -c '
import configparser, sys
path = sys.argv[1]
c = configparser.ConfigParser()
c.read(path)
if c.has_section("options") and c.get("options", "db_name", fallback="").strip() == "ttdn_odoo20":
    c.set("options", "db_name", "erp_nhom8")
    with open(path, "w", encoding="utf-8") as f:
        c.write(f)
    print("Đã tự động chuyển odoo-wsl.conf từ db mặc định cũ (ttdn_odoo20) sang erp_nhom8.")
' "$config"
fi

database=$(venv/bin/python -c 'import configparser, sys; c = configparser.ConfigParser(); c.read(sys.argv[1]); print(c.get("options", "db_name"))' "$config")
required_modules="nhan_su,quan_ly_van_ban,customer_management,task_management,ai_governance,ai_assistant,erp_dashboard,chatbot_support,auto_backup,muk_web_theme,unified_marketing_hub"
upgrade_modules="nhan_su,quan_ly_van_ban,customer_management,task_management,ai_governance,ai_assistant,erp_dashboard,chatbot_support,auto_backup,unified_marketing_hub"
installed=$(psql -d "$database" -Atqc "SELECT count(*) FROM ir_module_module
    WHERE state = 'installed' AND name IN (
        'nhan_su', 'quan_ly_van_ban', 'customer_management', 'task_management',
        'ai_governance', 'ai_assistant', 'erp_dashboard', 'chatbot_support',
        'auto_backup', 'muk_web_theme', 'unified_marketing_hub'
    )" 2>/dev/null || true)
addons_stamp=venv/.ttdn-addons-stamp
addons_hash=$(find addons/nhan_su addons/quan_ly_van_ban addons/customer_management addons/task_management addons/ai_governance addons/ai_assistant addons/erp_dashboard addons/chatbot_support addons/auto_backup addons/unified_marketing_hub -type f \( -name '*.py' -o -name '*.xml' -o -name '*.csv' -o -name '*.js' -o -name '*.scss' \) 2>/dev/null | sort | xargs -r sha256sum | sha256sum | cut -d ' ' -f 1)
if [[ $installed != 11 ]]; then
    venv/bin/python odoo-bin.py -c "$config" -d "$database" \
        -i "$required_modules" -u "$upgrade_modules" \
        --without-demo --stop-after-init
    printf '%s\n' "$addons_hash" > "$addons_stamp"
elif [[ ! -f $addons_stamp || $(cat "$addons_stamp") != "$addons_hash" ]]; then
    # Tránh lỗi NOT NULL trên ir_ui_view.visibility khi module không phụ thuộc website nâng cấp trước website
    psql -d "$database" -Atqc "DO \$\$ BEGIN IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='ir_ui_view' AND column_name='visibility' AND column_default IS NULL) THEN EXECUTE 'ALTER TABLE ir_ui_view ALTER COLUMN visibility SET DEFAULT ''public'''; END IF; END \$\$;" >/dev/null 2>&1 || true
    venv/bin/python odoo-bin.py -c "$config" -d "$database" \
        -u "$upgrade_modules" \
        --without-demo --stop-after-init
    printf '%s\n' "$addons_hash" > "$addons_stamp"
fi

# Tự động bật Web Portal Khách hàng (:3000) & Facebook Giả lập (:3002) nếu chưa chạy
if ! ss -tln 2>/dev/null | grep -q ':3000 '; then
    nohup python3 customer-management-web/py_proxy.py >/tmp/dainam_portal_3000.log 2>&1 &
    printf 'Đã khởi động Web Khách hàng: http://localhost:3000\n'
fi
if ! ss -tln 2>/dev/null | grep -q ':3002 '; then
    nohup python3 facebook-simulator-web/fb_sim_server.py >/tmp/dainam_fb_sim_3002.log 2>&1 &
    printf 'Đã khởi động Facebook Giả lập: http://localhost:3002\n'
fi
printf 'Đang khởi động Odoo 20 ERP: http://127.0.0.1:%s\n' "$port"

exec venv/bin/python odoo-bin.py -c "$config"
