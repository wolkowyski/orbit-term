"""The programs started from Orbit that are open in a terminal of their own, whatever screen one is in. One that ends or
is closed is forgotten; one that fails stays, as a warning, until it is taken out."""

from orbit.i18n import t
from orbit.project.own_terminal import Launched

_programs = []


class Program:
    """One of them. key: the folder of its project.  The rest is what is needed to start it again."""

    def __init__(self, key, name, shown, command, folder, variables):
        self.key, self.name, self.shown = key, name, shown
        self.how = command, folder, variables
        self.launched = Launched(shown, command, folder, variables)
        _programs.append(self)

    def again(self):
        """Raises OSError if it cannot be started."""
        forget(self)
        return Program(self.key, self.name, self.shown, *self.how)

    def state(self):
        return self.launched.state()

    def seconds(self):
        return self.launched.elapsed()


def every():
    """The ones that are running, and the ones that failed. The rest are forgotten here."""
    for program in list(_programs):
        if program.state() not in ("running", "badly"):
            forget(program)
    return list(_programs)


def of(key):
    """The ones of a project that are running."""
    return [program for program in every() if program.key == key and program.state() == "running"]


def forget(program):
    if program in _programs:
        _programs.remove(program)
    program.launched.forget()


def forget_everything():
    """Orbit closes: they go on without it."""
    for program in list(_programs):
        forget(program)


def clock(seconds):
    """«0:42», «1:05:09»."""
    minutes, seconds = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


class Source:
    """What the panel at the side of every screen shows (ui/dock.py), and what its buttons do."""

    def items(self):
        found = []
        for program in every():
            running = program.state() == "running"
            same = [other for other in _programs if other.key == program.key]
            name = f"{program.name} ({same.index(program) + 1})" if len(same) > 1 else program.name
            ending = running and program.launched.asked is not None
            actions = [] if ending else [("stop", t("run.stop"))]
            if not running:
                actions = [("again", t("run.again")), ("clear", t("run.clear"))]
            said = t("run.is_ending") if ending else "" if running else t("run.is_badly")
            found.append((program, name, said or program.shown, clock(program.seconds()), running, actions))
        return found

    def act(self, program, action):
        from orbit.project import launch_screen

        if action == "stop":
            program.launched.stop()
        elif action == "clear":
            forget(program)
        elif action == "again":
            launch_screen.start_again(program)
        else:
            launch_screen.look(program)
