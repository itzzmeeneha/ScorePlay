#!/bin/bash
# Double-click this file to start Scoreplay.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then
  echo "First start: installing the parts (needs internet, a few minutes)"
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt || exit 1
fi
(sleep 2; open "http://127.0.0.1:5151") &
.venv/bin/python app.py
