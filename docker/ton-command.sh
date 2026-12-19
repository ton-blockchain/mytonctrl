#!/bin/sh
set -eu

active=/run/mytonctrl/ton-active
work=/run/mytonctrl/work
case "${0##*/}" in
    fift)
        export FIFTPATH="${FIFTPATH:-$active/fift:$active/smartcont}"
        exec "$active/bin/fift" "$@"
        ;;
    lite-client)
        exec "$active/bin/lite-client" -C "$work/controller/global.config.json" "$@"
        ;;
    validator-console)
        port=$(jq -er '.control[0].port' "$work/db/config.json")
        exec "$active/bin/validator-engine-console" -k "$work/keys/client" \
            -p "$work/keys/server.pub" -a "127.0.0.1:$port" "$@"
        ;;
esac
