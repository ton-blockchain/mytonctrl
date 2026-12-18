from __future__ import annotations

import datetime
import os
import platform
import pwd
import shutil
import subprocess
import tempfile
import time
import typing

import psutil

from mypylib.mypylib import bcolors, color_print, parse


def timestamp2utcdatetime(timestamp, format="%d.%m.%Y %H:%M:%S"):
    if timestamp is None:
        return "n/a"
    datetime = time.gmtime(timestamp)
    result = time.strftime(format, datetime) + " UTC"
    return result


def ts_diff_to_human(diff: int | float) -> str:
    dt = datetime.timedelta(seconds=diff)
    if dt.days < 0:
        return ""
    if dt.days == 0:
        if dt.seconds < 60:
            return str(dt.seconds) + " seconds"
        if dt.seconds < 3600:
            return str(dt.seconds // 60) + " minutes"
        if dt.seconds < 86400:
            return str(dt.seconds // 3600) + " hours"
    return str(dt.days) + " days"


def is_hex(s):
    try:
        int(s, 16)
        return True
    except ValueError:
        return False


def GetColorInt(data, border, logic, ending=None):
    result = "n/a"
    if data is None:
        return result
    elif logic == "more":
        if data >= border:
            result = bcolors.green_text(data, ending)
        else:
            result = bcolors.red_text(data, ending)
    elif logic == "less":
        if data <= border:
            result = bcolors.green_text(data, ending)
        else:
            result = bcolors.red_text(data, ending)
    return result


def get_current_user():
    return pwd.getpwuid(os.getuid()).pw_name


def ensure_uv() -> bool:
    if shutil.which("uv") is not None:
        return True
    if input("uv is not installed. Install it? [y/n] ").strip().lower() != "y":
        return False
    with tempfile.NamedTemporaryFile(prefix="uv_install_", suffix=".sh") as installer:
        subprocess.run(
            [
                "curl",
                "-LsSf",
                "https://astral.sh/uv/install.sh",
                "-o",
                installer.name,
            ],
            check=True,
        )
        subprocess.run(["sh", installer.name], check=True)
    uv_local_bin = os.path.expanduser("~/.local/bin")
    if uv_local_bin not in os.environ.get("PATH", ""):
        os.environ["PATH"] = uv_local_bin + os.pathsep + os.environ.get("PATH", "")
    if shutil.which("uv") is None:
        color_print("{red}Error: uv installation failed{endc}")
        return False
    return True


def get_clang_major_version():
    try:
        process = subprocess.run(
            ["clang", "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=3,
        )
        if process.returncode != 0:
            return None

        output = process.stdout

        lines = output.strip().split("\n")
        if not lines:
            return None

        first_line = lines[0]
        if "clang version" not in first_line:
            return None

        version_part = first_line.split("clang version")[1].strip()
        major_version = version_part.split(".")[0]

        major_version = "".join(c for c in major_version if c.isdigit())

        if not major_version:
            return None

        return int(major_version)
    except Exception as e:
        print(f"Error checking clang version: {type(e)}: {e}")
        return None


def get_ton_http_api_version() -> typing.Optional[str]:
    pip_path = "/opt/virtualenv/ton_http_api/bin/pip3"
    if not os.path.exists(pip_path):
        return None
    try:
        process = subprocess.run(
            [pip_path, "show", "ton-http-api"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=3,
        )
        if process.returncode != 0:
            return None
        for line in process.stdout.splitlines():
            if line.startswith("Version:"):
                return line.split(":", 1)[1].strip()
    except Exception as e:
        print(f"Error checking ton-http-api version: {type(e)}: {e}")
    return None


def get_os_version() -> typing.Tuple[typing.Optional[str], typing.Optional[str]]:
    os_release_path = "/etc/os-release"

    if not os.path.exists(os_release_path):
        return None, None

    data: typing.Dict[str, str] = {}
    with open(os_release_path) as f:
        for line in f:
            if "=" not in line:
                continue
            key, val = line.strip().split("=", 1)
            data[key] = val.strip('"')

    distro = data.get("ID")
    version = data.get("VERSION_ID") or data.get("BUILD_ID") or data.get("VERSION")

    return distro, version


def get_service_status(name: str) -> bool:
    status = False
    psys = platform.system()
    if psys == "OpenBSD":
        result = os.system(f"rcctl check {name}")
    else:
        result = os.system(f"systemctl is-active --quiet {name}")
    if result == 0:
        status = True
    return status


def get_service_uptime(name: str) -> int | None:
    property = "ExecMainStartTimestampMonotonic"
    args = ["systemctl", "show", name, "--property=" + property]
    process = subprocess.run(
        args,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=3,
    )
    output = process.stdout.decode("utf-8")
    err = process.stderr.decode("utf-8")
    if len(err) > 0:
        return
    start_timestamp_monotonic = parse(output, f"{property}=", "\n") or 0
    start_timestamp_monotonic = int(start_timestamp_monotonic) / 10**6
    boot_timestamp = psutil.boot_time()
    time_now = time.time()
    start_timestamp = boot_timestamp + start_timestamp_monotonic
    uptime = int(time_now - start_timestamp)
    return uptime
