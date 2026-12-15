#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
echo "Starting customer-management-web proxy server on http://localhost:${WEB_PORT:-3000}..."
exec python3 py_proxy.py
