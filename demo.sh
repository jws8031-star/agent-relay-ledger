#!/bin/sh
# Reproduce every referee scene locally. All scenes: [SIMULATION].
set -e
cd "$(dirname "$0")"
python3 demo.py
