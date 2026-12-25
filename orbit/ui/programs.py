"""The programs Orbit starts: launching them, reading what they write while they run, and stopping them."""

import os
import queue
import subprocess
import threading

QUEUE_LIMIT = 20_000  # lines waiting to be drawn
LONGEST_LINE = 100_000  # bytes without a line break that are taken as a line anyway
CREATE_NO_WINDOW = 0x08000000


def start(command, cwd, env=None):
    """Starts a program whose output is shown on Orbit's screen. It gets no keyboard, and a console (or session)
    of its own, so it can neither change Orbit's screen nor leave children behind when it is stopped. A command
    given as text goes through the shell."""
    own = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    return subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        shell=isinstance(command, str),
        **own,
    )


def stop(process):
    """Closes a program and everything it started («npm run dev» is three programs, one inside the other)."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        _signal_group(process, 15)
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            _signal_group(process, 9)
        process.kill()
        process.wait()


def _signal_group(process, number):
    """The whole group when the program leads one (`start` makes it so), or only the program."""
    try:
        if os.getpgid(process.pid) == process.pid:
            os.killpg(process.pid, number)
        else:
            process.send_signal(number)
    except ProcessLookupError:
        pass


class OutputQueue(queue.Queue):
    """What a program writes, as (text, complete), ending with None. A program that writes faster than the screen
    draws has to wait, as in any terminal, instead of filling the memory."""

    def __init__(self):
        super().__init__(QUEUE_LIMIT)
        self.closed = False  # nobody is looking any more: the reader stops

    def send(self, item):
        while not self.closed:
            try:
                self.put(item, timeout=0.2)
                return
            except queue.Full:
                pass


def read_output(process):
    """Starts reading a program's output in the background. Returns its OutputQueue."""
    target = OutputQueue()
    threading.Thread(target=_read, args=(process.stdout, target), daemon=True).start()
    return target


def _read(stream, target):
    pending = b""
    try:
        while chunk := stream.read1(65536):
            *complete, pending = (pending + chunk).split(b"\n")
            if len(pending) > LONGEST_LINE:
                complete, pending = [*complete, pending], b""
            for line in complete:
                target.send((decode(line), True))
            if pending:  # progress dots, a question: shown before their line ends
                target.send((decode(pending), False))
        if pending:
            target.send((decode(pending), True))
    except (OSError, ValueError):
        pass  # the pipe was closed under the reader: the program was stopped
    finally:
        stream.close()
        target.send(None)


def decode(raw):
    """Programs write in UTF-8 or, some on Windows, in the console's old alphabet."""
    raw = raw.rstrip(b"\r")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("oem" if os.name == "nt" else "utf-8", "replace")
