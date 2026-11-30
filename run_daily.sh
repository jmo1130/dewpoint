#!/usr/bin/env bash
# Dewpoint daily job (Mac/Linux/cloud). Schedule for 11:00 AM US Eastern.
cd "$(dirname "$0")"
mkdir -p logs
python3 -m dewpoint daily >> "logs/$(date +%F).log" 2>&1
