"""Which programs of this computer are waiting for connections, and in which port. Each system says it in its way."""

import csv
import os
import re
import shutil
import signal
import subprocess
from collections import namedtuple

Port = namedtuple("Port", "number name pid")


def _said(*command):
    if shutil.which(command[0]) is None:
        return None
    try:
        done = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.decode("utf-8", "replace")


def of_netstat(connections, programs):
    """Windows: `netstat -ano` says the numbers, and `tasklist` whose they are. The one that waits has nobody at the
    other side, whatever the language of the system."""
    names = {row[1]: row[0].removesuffix(".exe") for row in csv.reader(programs.splitlines()) if len(row) > 1}
    found = set()
    for line in connections.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0] == "TCP" and parts[2] in ("0.0.0.0:0", "[::]:0") and parts[-1].isdigit():
            found.add(Port(int(parts[1].rpartition(":")[2]), names.get(parts[-1], ""), int(parts[-1])))
    return found


def of_ss(text):
    """Linux: «LISTEN 0 511 *:5173 *:* users:(("node",pid=4242,fd=20))». The ones of other users have no name."""
    found = set()
    for line in text.splitlines():
        parts = line.split()
        number = parts[3].rpartition(":")[2] if len(parts) > 3 else ""
        if number.isdigit():
            who = re.search(r'\("([^"]+)",pid=(\d+)', line)
            found.add(Port(int(number), who.group(1) if who else "", int(who.group(2)) if who else 0))
    return found


def of_lsof(text):
    """macOS, with a letter that says what each line is: p (its number), c (its name) and n (where it waits)."""
    found, pid, name = set(), 0, ""
    for line in text.splitlines():
        kind, value = line[:1], line[1:]
        if kind == "p":
            pid = int(value)
        elif kind == "c":
            name = value
        elif kind == "n" and value.rpartition(":")[2].isdigit():
            found.add(Port(int(value.rpartition(":")[2]), name, pid))
    return found


def in_use():
    """[Port] in order, or None if this system does not say it."""
    if os.name == "nt":
        connections = _said("netstat", "-ano")
        found = None if connections is None else of_netstat(connections, _said("tasklist", "/FO", "CSV", "/NH") or "")
    elif (text := _said("ss", "-ltnpH")) is not None:
        found = of_ss(text)
    else:
        text = _said("lsof", "-nP", "-iTCP", "-sTCP:LISTEN", "-Fpcn")
        found = None if text is None else of_lsof(text)
    return None if found is None else sorted(found)


def can_be_ended(port):
    """Not the ones of the system, and not Orbit itself."""
    return port.pid > 4 and bool(port.name) and port.pid not in (os.getpid(), os.getppid())


def end(port):
    """Asks a program to end. False if it could not be done."""
    if os.name == "nt":
        return subprocess.run(["taskkill", "/T", "/F", "/PID", str(port.pid)], capture_output=True).returncode == 0
    try:
        os.kill(port.pid, signal.SIGTERM)
        return True
    except OSError:
        return False
