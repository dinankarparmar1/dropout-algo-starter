#!/usr/bin/env bash
# Mac / Linux / VPS:  bash start.sh
cd "$(dirname "$0")"
command -v python3 >/dev/null || { echo "python3 install karo"; exit 1; }
[ -d venv ] || { echo "Pehli baar setup ho raha hai..."; python3 -m venv venv; }
source venv/bin/activate
pip install -q --disable-pip-version-check -r requirements.txt
[ -f .env ] || python setup_wizard.py
python kite_login.py --if-needed
python main.py
