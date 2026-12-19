# MyTonCtrl with a separate TON image

The root `Dockerfile` packages this checkout's MyTonCtrl Python utility. It does
not contain TON binaries, a compiler, or TON/MyTonCtrl source repositories. TON executables
run in the controller container; the separate official image supplies their
artifacts. Only the global network configuration is downloaded during normal
first initialization. Optional dump/archive downloads remain explicit settings.

The [official TON image](https://github.com/ton-blockchain/ton/blob/master/Dockerfile)
contains executables in `/usr/local/bin`, Fift libraries in `/usr/lib/fift`, and
wallet/contract scripts in `/usr/share/ton/smartcont`. All three are required.
The controller image packages `export-ton.sh`. Compose first runs `ton-exporter`
using that same image to copy the script into a shared `ton-scripts` volume.
`ton-binaries` mounts the script volume read-only and runs the script in the
unchanged official image with `init.sh` bypassed. It publishes immutable binaries
to a shared artifact volume and atomically selects `current`. The exporter
helper exits after copying the script. MyTonCtrl mounts the artifact volume
read-only, copies the selected release to a private snapshot, and verifies the
snapshot against the independently configured `TON_ARTIFACTS_SHA256` before
starting. The digest covers paths, file types, permissions and contents.
The `status` command shows each image reference instead of a source commit and
branch. TON's reference comes from the pinned deployment setting and is stored
in the verified snapshot. Native mounts without a configured image reference
show an unknown TON image reference.
The controller checks ELF architecture and dependency metadata without executing
the mounted binaries. The image uses Ubuntu 22.04, matching the current official
TON runtime, with runtime libraries and diagnostic tools only.

## Obtain the TON artifact digest

`TON_IMAGE` takes the verified registry image reference for your architecture,
including its `@sha256:…` suffix. `TON_ARTIFACTS_SHA256` takes the 64 lowercase
hex characters that MyTonCtrl's exporter computes from the files it will use.
The registry image digest cannot be used as the artifact digest.

To look up the registry digest anonymously from the
[official TON package](https://github.com/ton-blockchain/ton/pkgs/container/ton),
replace the example tag and run this with `curl` and `jq`:

```sh
tag=v2026.11-amd64; token=$(curl --noproxy ghcr.io -fsS 'https://ghcr.io/token?service=ghcr.io&scope=repository:ton-blockchain/ton:pull' | jq -er .token) && curl --noproxy ghcr.io -fsSI -H "Authorization: Bearer $token" -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.docker.distribution.manifest.v2+json' "https://ghcr.io/v2/ton-blockchain/ton/manifests/$tag" | awk 'tolower($1) == "docker-content-digest:" {sub(/\r$/, "", $2); print $2; found=1} END {exit !found}'
```

Append the result after `@` in `TON_IMAGE=ghcr.io/ton-blockchain/ton@sha256:…`.
The lookup connects directly to GHCR and requests an anonymous pull token.
The isolated export below uses two locally available images and works from any
directory.

Get the artifact digest from a trusted operator who measured the same pinned
TON image, architecture, and archive configuration, or generate it yourself.
Set `TON_IMAGE` and `MYTONCTRL_IMAGE` in your shell and make those images
available locally. On a trusted host, run the exporter from the MyTonCtrl
image against the verified TON image with a disposable mount:

```sh
(
  set -eu
  exporter=$(mktemp)
  trap 'rm -f "$exporter"' EXIT
  docker run --rm --pull never --network none --entrypoint /bin/cat \
    "$MYTONCTRL_IMAGE" /usr/local/lib/mytonctrl/export-ton.sh > "$exporter"
  chmod 444 "$exporter"
  docker run --rm --pull never --network none --read-only --entrypoint /bin/sh \
    --tmpfs /ton-artifacts --env "TON_IMAGE_REF=$TON_IMAGE" \
    --mount "type=bind,src=$exporter,dst=/export-ton.sh,readonly" \
    "$TON_IMAGE" /export-ton.sh
)
```

Copy the value after `Published TON artifacts:` into
`TON_ARTIFACTS_SHA256` in `.env`, without a `sha256:` prefix. For an archive node,
verify the separate downloader and add the same read-only
`/usr/local/bin/tonutils-storage` bind mount to the second `docker run`.
Repeat the measurement when you change the TON image, architecture, or archive
downloader. Keep the trusted value in deployment configuration outside the
shared artifact volume.

## Start with Compose

Use [docker/install.sh](install.sh) as described in
[quick setup](../README.docker.md#quick-setup), running it in an empty deployment
directory. It creates `.env` and `compose.yml` for published images. Leave
`TON_WORK_HOST_DIR` blank for the standard `TON_WORK_VOLUME` Docker volume, or
set it to an absolute directory on your mounted data disk;
see [storage setup and migration](../README.docker.md#store-ton-data-on-a-separate-disk).
The standalone migration wizard is [docker/migrate.sh](migrate.sh).
For a new archive liteserver, use `install.sh --archive` to prepare the required
tool and Compose override automatically;
see [archive node setup](../README.docker.md#set-up-an-archive-node).
After editing `.env`, start the setup:

```sh
# Edit .env: choose installation options in MYTONCTRL_ARGS.
# PUBLIC_IP is optional: leave blank to autodetect, or set the advertised IPv4.
# Set the verified TON_IMAGE and approved TON_ARTIFACTS_SHA256 in .env.
docker compose pull
docker compose up -d --no-build --pull never
docker compose logs -f mytonctrl
docker compose exec mytonctrl mytonctrl
```

Use the [approved artifact digest](#obtain-the-ton-artifact-digest) in `.env`.
The selected controller image tag must have been published by GitHub Actions
before it can be pulled. For a local build, use the checkout root's `compose.yaml`
as described in [development setup](../README.docker.md#build-from-a-local-checkout-optional).
For build metadata, set `MYTONCTRL_BUILD_COMMIT` and `MYTONCTRL_BUILD_VERSION` in
the checkout's `.env`, or pass `--build-arg MYTONCTRL_COMMIT=...`
and `--build-arg MYTONCTRL_VERSION=...` to `docker build`. Custom builds can also
pass `--build-arg MYTONCTRL_IMAGE_REF=repository/image:tag` for the status display.
Published images include their complete reference, and local Compose builds use
`MYTONCTRL_IMAGE`. This build identity takes precedence over runtime `.env` values.
No controller code or
Python environment is stored in a data volume.

Compose uses host networking, intended for Linux TON nodes. Allow the selected
validator UDP port, QUIC UDP port and liteserver TCP port through the host firewall.
Keep the validator console port private. Installation defaults in `.env.example`
select fixed ports, while empty values let the original installer choose them.
Startup defaults retain the original CPU/memory requirement check;
add `-i` to `MYTONCTRL_ARGS` to bypass it for testing.

`ton-work-init` is a one-shot root service that sets ownership of the work
storage for UID and GID `1000`. After it exits, the entrypoint, Supervisor and
both supervised services run under that account. Compose drops all capabilities
for `mytonctrl` and sets `no-new-privileges`. All node state, keys, wallets,
controller databases, network configurations and service settings live in the
selected Docker volume or host directory mounted at `/var/ton-work`. The
entrypoint locks that storage to prevent two controllers from opening the same
node state.

## Start without Compose

Follow the [standalone Docker setup](../README.docker.md#use-docker-without-compose)
to pull both images, export TON artifacts, prepare work storage and start the
controller.

Check mounts and binary dependencies without initializing the node state:

```sh
docker run --rm \
  --env "TON_ARTIFACTS_SHA256=$TON_ARTIFACTS_SHA256" \
  --mount "type=volume,src=$TON_ARTIFACTS_VOLUME,dst=/ton-artifacts,readonly" \
  "$MYTONCTRL_IMAGE" check
```

## Use an existing TON container's volumes

The controller also accepts the official image's native directories with
read-only mounts and the approved artifact digest for their exact paths,
modes and contents. Set `TON_WORK_SOURCE` and `TON_WORK_PATH` and
prepare the work storage with the ownership helper from the
[standalone Docker setup](../README.docker.md#set-up-and-open-the-console).
UID `1000` needs read access to files and traversal access to directories in
all three TON mounts, as well as execute access to binaries. Some official
images contain root-only smart contracts. Use the exporter for those images
or grant the required access on the volumes before starting MyTonCtrl.

Start a binary-provider container and mount its volumes into MyTonCtrl.

```sh
docker run -d --name ton-provider --entrypoint /bin/sleep \
  -v ton-native-bin:/usr/local/bin \
  -v ton-native-fift:/usr/lib/fift \
  -v ton-native-smartcont:/usr/share/ton/smartcont \
  "$TON_IMAGE" infinity
docker run -d --name mytonctrl --network host --stop-timeout 75 --env-file .env \
  --cap-drop ALL --security-opt no-new-privileges \
  -v ton-native-bin:/ton-source/bin:ro \
  -v ton-native-fift:/ton-source/fift:ro \
  -v ton-native-smartcont:/ton-source/smartcont:ro \
  --mount "$TON_WORK_SOURCE,dst=$TON_WORK_PATH" \
  "$MYTONCTRL_IMAGE"
```

Docker populates new empty named volumes from the official image directories.
Reuse the existing provider's actual volume names if it is already running.
Bind mounts containing exported files also work. Override `TON_BINARIES_DIR`,
`FIFT_LIB_DIR` and `TON_SMARTCONT_DIR` when mounting at other paths. Docker
requires shared volumes or bind mounts to expose another container's files.

Reusing populated native volumes with a newer TON image does **not** refresh
their contents. Use fresh volume names for each TON release, or use the exporter
above, which handles this explicitly. Do not modify native files while a new
controller is taking its startup snapshot.

## Update independently

To select a newer TON image, update both the verified `TON_IMAGE` and the
approved `TON_ARTIFACTS_SHA256` in `.env`, then:

```sh
docker compose pull ton-binaries
docker compose run --rm ton-binaries
```

The running controller keeps its private binaries and Fift resources. Its node
process and later console commands continue using the old release. To adopt the
new TON binaries and digest, recreate it:

```sh
docker compose up -d --no-deps --no-build --pull never --force-recreate mytonctrl
```

Follow the [MyTonCtrl image upgrade](../README.docker.md#upgrade-the-mytonctrl-image)
for published and local controller images. The update reuses the work storage
and refreshes the selected TON image's artifacts so the controller can read
them as UID `1000`. Old exported TON releases are retained.

Git is available for MyTonCtrl's existing optional contract downloads (legacy
nominator pools and liquid staking). It is never used to install or upgrade
TON or MyTonCtrl in this image.

## Published controller images

GitHub Actions builds and publishes `ghcr.io/ton-blockchain/mytonctrl` for
both `linux/amd64` and `linux/arm64`:

| Trigger | Image tag |
| --- | --- |
| A commit pushed to `dev` | `dev` |
| A commit pushed to `master` | `latest` |
| Manually run **Publish tagged Docker image** | The required `tag` input |

The automatic workflow is [Publish Docker image](../.github/workflows/docker-publish.yml).
For a release, open Actions, select
[Publish tagged Docker image](../.github/workflows/docker-publish-tag.yml),
choose the branch or tag to build, and supply the image tag (for example,
`v1.0.0`). These workflows build the selected checkout and publish using the
repository's `GITHUB_TOKEN`.

Image tags become available after the publishing workflow completes successfully.

Set `MYTONCTRL_IMAGE=ghcr.io/ton-blockchain/mytonctrl:<tag>` in
`.env` and follow the [controller upgrade](../README.docker.md#upgrade-the-mytonctrl-image)
to use a published image.

## Environment options

Compose reads `.env` and passes it to the controller. Standalone Docker uses
`--env-file .env`. Values are parsed as data; the entrypoint never sources or
evaluates the file. Put the original installation flags in `MYTONCTRL_ARGS`,
with shell-style quoting for values containing spaces. See the
[host installation option table](../README.md#installation-options) for the
original flags and [Docker arguments](../README.docker.md#installation-arguments-in-env)
for their container behavior.

`TON_WORK_HOST_DIR` is an optional absolute host storage path, independent of
the installer work path (`-W`). Empty or unset selects the original named Docker
volume, `TON_WORK_VOLUME` (default `mytonctrl-ton-work`). A nonempty path selects
a bind mount at `/var/ton-work`. Mount your data disk and prepare its directory
before startup; Compose's short mount syntax can create a missing directory.
Image upgrades reuse the selected storage. `docker compose down -v` deletes
named-volume node data, while host directory contents remain intact.
See [storage setup and migration](../README.docker.md#store-ton-data-on-a-separate-disk)
to move an existing named-volume installation without losing data.

The default installs a mainnet validator using a prepared dump:

```dotenv
MYTONCTRL_ARGS=-m validator -n mainnet -d
PUBLIC_IP=
```

Blank or omitted `PUBLIC_IP` autodetects the public IPv4 address, matching the
original installer's default behavior. Set it explicitly when the node should
advertise a different address, such as behind NAT. The entrypoint validates the
address before installation starts; autodetection failures produce an error
asking you to set `PUBLIC_IP`.

For a custom network, use `-n custom -c https://example.com/global.config.json`
or `-n custom -c /config/global.config.json` in `MYTONCTRL_ARGS`. Mount a local
configuration file at the supplied absolute path. Add `-t` to disable telemetry,
`-i` to skip the installer CPU/RAM check, or `-s` to disable console startup
checks. The last option is a Docker extension; `-i` retains its original
installation meaning.

To load additional native installation parameters from a mounted file, add
`-e /config/installer.env` to `MYTONCTRL_ARGS`. The container reads `KEY=value`
data without executing shell code. `MYTONCTRL_ARGS=--help` and
`MYTONCTRL_ARGS=--print-env` print help or parsed installation settings and exit
without requiring TON binary mounts.

Repository-selection variables (`AUTHOR`, `REPO`, `BRANCH`, `NODE_REPO`,
`NODE_VERSION`, `MYTONCTRL_VERSION`) are rejected at runtime: select images
instead. `MYTONCTRL_BUILD_VERSION` supplies build metadata without changing code.

The original native settings pass through unchanged: `VALIDATOR_PORT`,
`VALIDATOR_CONSOLE_PORT`, `LITESERVER_PORT`, `QUIC_PORT`, `PUBLIC_IP`, `ARCHIVE_TTL`,
`STATE_TTL`, `ADD_SHARD`, `ARCHIVE_BLOCKS`, `DUMP_CACHE_DIR`, `DUMP_EXTRACT_THREADS`,
and `DUMP_VALIDATE_BEFORE_EXTRACT`. `VERBOSITY` and `CUSTOM_PARAMETERS` append
node arguments on first initialization. Custom parameters cannot replace the
controller-managed binary, state/config paths, log output, or foreground service
behavior.

Installation flags apply once. Subsequent starts keep the persisted service
configuration and wallet settings. Use normal console commands to change mode,
telemetry and node arguments after installation. Keep the `-u`, `-B`, `-S` and
`-W` values fixed for a data volume. New installations default to `validator`,
`/usr/bin`, `/usr/src` and `/var/ton-work`, respectively. Existing installations
can retain their saved username, including `root`, and run as UID and GID
`1000`. Custom `-B` and `-S` paths must allow that user to update the TON
layout. Mount persistent storage directly at a custom `-W` path or place the
alias under a writable parent such as `/home/validator`.
Interrupted initialization resumes automatically using persisted settings and
checkpoints. Cached dumps, node keys and existing configuration are preserved;
background tasks start after the controller's client settings are ready. See
[recovery instructions](../README.docker.md#recover-interrupted-initialization).

All original console arguments work with `docker exec ... mytonctrl`. They can
also be supplied through `.env`:

| Console argument | Environment setting |
| --- | --- |
| `-c`, `--config` | `MYTONCTRL_CONFIG` |
| `-w`, `--wallets` | `MYTONCTRL_WALLETS` |
| `-s`, `--no-startup-checks` | Add `-s` to `MYTONCTRL_ARGS` |
| `--cmd` | `MYTONCTRL_CMD` |

For example, set `MYTONCTRL_CMD=status` to make the console run `status` by
default. Explicit CLI arguments follow these defaults and take precedence for
options with a value. `MYTONCTRL_ARGS` configures installation and the optional
`-s` console default; installation flags are never forwarded to the console.
Installer `-c` selects global network configuration; console `-c` selects the
controller database. The default container command runs services;
`image console --cmd ...` initializes them and runs a foreground console command.

`--archive` in `MYTONCTRL_ARGS` and `ARCHIVE_BLOCKS` use MyTonCtrl's existing
archive downloader, which requires **tonutils-storage**, a different program/API
from the official TON `storage-daemon`. For a new archive node,
[`install.sh --archive`](../README.docker.md#set-up-an-archive-node) downloads a
prebuilt executable from the latest GitHub release and installs
[the Compose override](compose.archive.yml)
to include it in the exported artifacts. For custom native mounts, supply it as
`tonutils-storage` in the mounted flat binaries directory. Startup fails early
with an actionable message when it is absent. The image never compiles this
optional tool. `enable TS` uses the same executable. Optional `enable THA` and
`enable LSP` install other projects on a host; in container deployments run those
tools in separate images instead.

## Troubleshooting

Inspect installation progress with `docker compose logs mytonctrl` and
`docker compose exec mytonctrl mytonctrl --cmd status`. The console shows
initialization and dump stages, service state and local resources even before
ValidatorConsole is configured. Full tracebacks remain in the persistent
`/var/ton-work/controller/mytoncore/mytoncore.log`; stdout shows error summaries.

Validator messages go directly to the container's stdout/stderr. Follow them with
`docker compose logs -f mytonctrl` or `docker logs -f <container>`. Existing
`/var/ton-work/log` and `log.threadN.log` files may contain historical messages
from older images.

"Previous initialization was interrupted" is an error from older images.
Select an image with the recovery fixes and use the normal
[controller upgrade commands](../README.docker.md#upgrade-the-mytonctrl-image) with the
same work volume. The empty pending marker from those images is supported and
initialization resumes without deleting the archive or node identity. Keep the
marker and data volumes. A completed cached archive is verified and reused;
an interrupted download continues the same archive, and an interrupted
extraction restarts locally. Cache metadata pins the dump across image changes.

An older image could pass `--ip :30303` to the validator when `PUBLIC_IP` was
empty, leaving a failed installation. Current images autodetect and validate
blank or missing `PUBLIC_IP` before installation begins.

For local development, rebuild the controller from the checkout using
`compose.yaml` before retrying. Invalid or ambiguous node keys/configuration
still require inspection or a valid backup; recovery does not replace them.

## Development checks

```sh
python3 -m unittest discover -s tests/docker -v
python3 -m pytest tests/unit
MYTONCTRL_ENV_FILE=.env.example docker compose --env-file .env.example config
```

Supervisor lifecycle tests run when the `supervisor` Python package is available;
pure unit tests and exporter tests run with Python's standard library.
