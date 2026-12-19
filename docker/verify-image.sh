#!/usr/bin/env bash
# Verify a locally loaded release candidate with a synthetic TON artifact mount.
set -euo pipefail

image=${1:?usage: verify-image.sh IMAGE ARCHITECTURE}
arch=${2:?usage: verify-image.sh IMAGE ARCHITECTURE}
case "$arch" in
    amd64|arm64) ;;
    *) printf 'Unsupported architecture: %s\n' "$arch" >&2; exit 1 ;;
esac
platform="linux/$arch"

test "$(docker image inspect --platform "$platform" --format '{{.Os}}/{{.Architecture}} {{.Config.User}}' "$image")" = "$platform 1000:1000"
run=(docker run --rm --pull never --platform "$platform" --network none --read-only
     --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,noexec,nosuid,nodev,mode=1777)

"${run[@]}" -i --entrypoint /opt/mytonctrl/benchmark/venv/bin/python "$image" - <<'PY'
from importlib.util import find_spec
import os
import shutil
import sys

import certifi
from contract import WalletV1
from tontester.network import Network
from tontester.zerostate import SimplexConsensusConfig

assert (os.getuid(), os.getgid()) == (1000, 1000)
assert sys.version_info[:3] >= (3, 14, 10), sys.version
assert tuple(map(int, certifi.__version__.split("."))) >= (2026, 10, 18)
assert find_spec("pip") is None
assert shutil.which("uv") is None and shutil.which("uvx") is None
PY

fixture=$(mktemp -d)
trap 'rm -rf -- "$fixture"' EXIT
umask 022
mkdir -p "$fixture/source"/{bin,fift,smartcont} "$fixture/artifacts"

# The ELF binary exits nonzero if invoked, so check can pass only when the
# controller inspects its metadata without executing it.
"${run[@]}" --entrypoint /bin/cat "$image" /usr/bin/false > "$fixture/source/bin/validator-engine"
for command in validator-engine-console lite-client generate-random-id fift func; do
    cp -- "$fixture/source/bin/validator-engine" "$fixture/source/bin/$command"
done
chmod 755 "$fixture/source/bin/"*
for resource in fift/{Fift.fif,TonUtil.fif,Asm.fif} smartcont/{wallet-v3.fif,validator-elect-signed.fif}; do
    printf 'fixture\n' > "$fixture/source/$resource"
done

digest=$(
    cd "$fixture/source"
    {
        find bin fift smartcont -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum --zero --
        find bin fift smartcont -printf '%y %m %p\0' | LC_ALL=C sort -z
    } | sha256sum
)
digest=${digest%% *}
writable_mount="type=bind,src=$fixture/artifacts,dst=/ton-artifacts"
mount=(--mount "$writable_mount,readonly")

# Run the exporter as the fixture owner so cleanup works on runners whose UID differs.
"${run[@]}" --user "$(id -u):$(id -g)" \
    --mount "$writable_mount" --mount "type=bind,src=$fixture/source,dst=/ton-source,readonly" \
    --env "TON_ARTIFACTS_SHA256=$digest" --env TON_EXPORT_BIN_DIR=/ton-source/bin \
    --env TON_EXPORT_FIFT_DIR=/ton-source/fift --env TON_EXPORT_SMARTCONT_DIR=/ton-source/smartcont \
    --entrypoint /bin/sh "$image" /usr/local/lib/mytonctrl/export-ton.sh

"${run[@]}" "${mount[@]}" --env "TON_ARTIFACTS_SHA256=$digest" "$image" check
if "${run[@]}" "${mount[@]}" "$image" check; then
    echo 'The controller accepted artifacts without a trusted digest.' >&2
    exit 1
fi
printf 'changed\n' > "$fixture/artifacts/current/fift/Fift.fif"
if "${run[@]}" "${mount[@]}" --env "TON_ARTIFACTS_SHA256=$digest" "$image" check; then
    echo 'The controller accepted modified artifacts.' >&2
    exit 1
fi
printf 'Verified %s (%s)\n' "$image" "$platform"
