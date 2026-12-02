#!/bin/bash
cd "$(dirname "$0")"
if [ ! -x venv/bin/python ]; then
  echo "First run: setting up beysim (a few minutes)..."
  python3 -m venv venv || { echo "Install Python 3.11 or newer from python.org, then run this again."; read -r; exit 1; }
  venv/bin/pip install --upgrade pip >/dev/null
  venv/bin/pip install -r requirements.txt pywebview || { echo "Setup failed. See the messages above."; read -r; exit 1; }
fi
exec venv/bin/python beysim.py gui
