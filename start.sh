#!/bin/bash
# Startet die Minol-Montageplattform auf http://localhost:8000 (Mac/Linux)
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
pip install -q -r requirements.txt
IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}')
echo "Arbeitsplatz:   http://localhost:8000"
echo "Techniker-App:  http://${IP:-<Mac-IP>}:8000/mobil  (iPhone im selben WLAN)"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
