#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077

fail() { printf '%s\n' "$*" >&2; exit 1; }

chat_mode=
llm_mode=lmstudio
check_only=false
for argument in "$@"; do
    case "$argument" in
        classic|conversation) chat_mode="$argument" ;;
        --simulated) llm_mode=simulated ;;
        --check) check_only=true ;;
        *) fail "Brug: ./Installer.command [classic|conversation] [--simulated] [--check]" ;;
    esac
done

[[ "$(uname -s)" == Darwin ]] || fail "Installationsfilen kræver macOS."
if [[ "$llm_mode" == lmstudio && "$(uname -m)" != arm64 ]]; then
    fail "Qwen-installationen kræver en Mac med Apple Silicon. Brug --simulated på Intel."
fi

if [[ -z "$chat_mode" ]]; then
    printf 'Vælg chattilstand: [1] Classic  [2] Conversation (standard)\n'
    read -r choice
    case "$choice" in
        1) chat_mode=classic ;;
        2|'') chat_mode=conversation ;;
        *) fail "Vælg 1 eller 2." ;;
    esac
fi

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.lmstudio/bin:$PATH"
if ! command -v brew >/dev/null; then
    printf 'Installerer Homebrew. macOS kan bede om godkendelse.\n'
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
fi
command -v brew >/dev/null || fail "Homebrew kunne ikke startes."
for formula in python@3.14 postgresql@18 caddy; do
    if [[ -z "$(brew list --versions "$formula")" ]]; then
        brew install "$formula"
    fi
done

printf 'Klargør Python og den lokale demodatabase.\n'
if [[ ! -x .venv/bin/python ]]; then
    "$(brew --prefix python@3.14)/bin/python3.14" -m venv .venv
fi
python=.venv/bin/python
"$python" -m pip install --require-hashes -r backend/requirements.txt
"$python" - <<'PY'
import os
import secrets
from pathlib import Path

target = Path(".env")
if not target.exists():
    template = Path(".env.example").read_text(encoding="utf-8")
    config = template.replace("APP_SECRET_KEY=\n", f"APP_SECRET_KEY={secrets.token_hex(32)}\n")
    with open(target, "x", encoding="utf-8", opener=lambda path, flags: os.open(path, flags, 0o600)) as file:
        file.write(config)
PY

if [[ "$llm_mode" == lmstudio ]]; then
    app_cli='/Applications/LM Studio.app/Contents/Resources/app/.webpack/lms'
    if [[ ! -x "$app_cli" ]] && ! command -v lms >/dev/null; then
        brew install --cask lm-studio
    fi
    if [[ -x "$app_cli" ]]; then
        lms_cli="$app_cli"
    else
        lms_cli="$(command -v lms)" || fail "Kunne ikke finde LM Studios kommandoværktøj."
    fi
    models_url=http://127.0.0.1:1234/v1/models
    model=qwen3.5-9b
    model_key=lmstudio-community/Qwen3.5-9B-GGUF
    model_ready() {
        curl -fsS --max-time 2 "$models_url" 2>/dev/null |
            "$python" -c 'import json, sys; sys.exit(not any(item["id"] == sys.argv[1] for item in json.load(sys.stdin)["data"]))' "$model" 2>/dev/null
    }
    if ! model_ready; then
        open -a 'LM Studio' || true
        printf 'Klargør den lokale Qwen3.5-9B-model. Første download kan tage tid.\n'
        "$lms_cli" get "$model_key@q4_k_m" --gguf --yes
        "$lms_cli" load "$model_key" --identifier "$model" --context-length 4096 --yes
        if ! curl -fsS --max-time 2 "$models_url" >/dev/null 2>&1; then
            "$lms_cli" server start --port 1234 --bind 127.0.0.1
        fi
        model_ready || fail "Qwen3.5-9B svarer ikke på den lokale modelserver."
    fi
fi

pg_ctl="$(brew --prefix postgresql@18)/bin/pg_ctl"
db_owned=false
api_pid=
caddy_pid=
cleanup() {
    if [[ -n "$caddy_pid" ]]; then kill "$caddy_pid" 2>/dev/null || true; fi
    if [[ -n "$api_pid" ]]; then kill "$api_pid" 2>/dev/null || true; fi
    wait "$caddy_pid" "$api_pid" 2>/dev/null || true
    if "$db_owned" && "$pg_ctl" -D .local-db/demo/data status >/dev/null 2>&1; then
        scripts/local-db stop demo >/dev/null
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
if ! "$pg_ctl" -D .local-db/demo/data status >/dev/null 2>&1; then
    db_owned=true
fi
scripts/local-db start demo
"$python" -m backend.workshop_admin migrate demo
"$python" -m backend.workshop_admin seed demo

set -a
source .local-db/demo/runtime.env
set +a
export APP_CHAT_MODE="$chat_mode" APP_LLM_MODE="$llm_mode"
export XDG_DATA_HOME="${XDG_DATA_HOME:-$HOME/Library/Application Support/LLMP3}"
caddy validate --config infrastructure/Caddyfile --adapter caddyfile
"$python" backend/wsgi.py &
api_pid=$!
caddy run --config infrastructure/Caddyfile --adapter caddyfile &
caddy_pid=$!

certificate="$XDG_DATA_HOME/caddy/pki/authorities/local/root.crt"
ready=false
for ((attempt=0; attempt<30; attempt++)); do
    kill -0 "$api_pid" "$caddy_pid" 2>/dev/null || fail "Flask eller Caddy kunne ikke starte."
    if [[ -f "$certificate" ]] &&
        curl -fsS --max-time 2 --cacert "$certificate" https://localhost:8443/ >/dev/null 2>&1 &&
        curl -fsS --max-time 2 --cacert "$certificate" https://localhost:9443/api/v1/health >/dev/null 2>&1; then
        ready=true
        break
    fi
    sleep 1
done
"$ready" || fail "Hjemmesiden og API'et blev ikke klar."
printf 'LLMP3 er klar i %s-tilstand (%s).\n' "$chat_mode" "$llm_mode"
if "$check_only"; then exit 0; fi

keychain="$HOME/Library/Keychains/login.keychain-db"
if ! security verify-cert -c "$certificate" -p basic >/dev/null 2>&1; then
    printf 'macOS kan bede om godkendelse af det lokale HTTPS-certifikat.\n'
    security add-trusted-cert -r trustRoot -p ssl -k "$keychain" "$certificate"
fi
open https://localhost:8443
printf 'Demo-login: %s/.local-db/demo/demo-login.env\nTryk Ctrl+C for at stoppe.\n' "$PWD"
while kill -0 "$api_pid" "$caddy_pid" 2>/dev/null; do sleep 2; done
fail "Flask eller Caddy er stoppet."
