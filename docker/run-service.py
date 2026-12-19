#!/usr/bin/python3
"""Run an installer service without a shell, then replace this process with it."""

import json
import os
import pwd
import resource
import subprocess
import sys


def main():
    with open(sys.argv[1]) as source:
        spec = json.load(source)
    # Persisted units can name users from older images. All services inherit
    # the supervisor's identity and share the persistent controller state.
    if os.geteuid() == 0:
        raise PermissionError("The service runner requires an unprivileged supervisor")
    account = pwd.getpwuid(os.geteuid())
    os.environ.update(spec.get("environment", {}))
    os.environ.update(HOME=account.pw_dir, USER=account.pw_name, LOGNAME=account.pw_name)
    work = os.environ.get("TON_WORK_DIR", "/var/ton-work")
    os.environ["XDG_DATA_HOME"] = os.path.join(work, "controller")
    if spec.get("nofile"):
        # systemd's infinity means the available kernel/container ceiling.
        # Supervisor can lower its soft limit; restore the unit's requested
        # limit before launching a large node database.
        current_hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
        values = str(spec["nofile"]).split(":")
        if len(values) > 2:
            raise ValueError("Invalid LimitNOFILE")
        requested = [current_hard if value == "infinity" else int(value) for value in values]
        soft, hard = requested if len(requested) == 2 else (requested[0], requested[0])
        if current_hard != resource.RLIM_INFINITY:
            hard = min(hard, current_hard)
            soft = min(soft, hard)
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))
    if spec.get("directory"):
        os.chdir(spec["directory"])
    for command in spec.get("pre", []):
        process = subprocess.run(command["argv"], check=False)
        if process.returncode and not command["ignore_failure"]:
            return process.returncode if process.returncode > 0 else 1
    os.execvpe(spec["argv"][0], spec["argv"], os.environ)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, ValueError) as error:
        print(f"run-service: {error}", file=sys.stderr)
        sys.exit(1)
