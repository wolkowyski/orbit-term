"""Every action Orbit offers, registered once. Menus, the general search (Ctrl+K) and the recent list are all built
from here, so a new action shows up everywhere by adding a line. Actions are written as «module:function» and their
module is only read when one runs, so having many does not make Orbit slower to open."""

import traceback
from importlib import import_module

from orbit import __version__, ui
from orbit.core import project as P
from orbit.core import recents, store
from orbit.i18n import about, t
from orbit.ui import style


class Action:
    def __init__(
        self,
        action_id,
        label,
        function,
        path=(),
        danger=False,
        keywords="",
        remember=True,
        when=None,
        before=None,
        args=(),
    ):
        self.id, self.label = action_id, label  # `label`: text key of its name
        self.function, self.args = function, args  # "package.module:function", without the first «orbit.»
        self.before = before  # another one that has to say yes first
        self.path = path  # text keys of where it lives
        self.danger, self.keywords, self.remember = danger, keywords, remember
        self.when = when  # only offered if this function says so

    def name(self):
        return t(self.label)

    def about(self):
        """What it is for, in a few words, if its name does not say it."""
        return about(self.id)

    def where(self):
        return t("common.breadcrumb_separator").join(t(p) for p in self.path)

    def search_words(self):
        return f"{self.where()} {self.about()} {t(self.keywords) if self.keywords else ''}"

    def call(self):
        if self.before is None or _function(self.before)():
            _function(self.function)(*self.args)


def _function(written):
    module, _, name = written.partition(":")
    return getattr(import_module(f"orbit.{module}"), name)


_registry = {}


def register(action_id, label, function, **options):
    _registry[action_id] = Action(action_id, label, function, **options)


def get(action_id):
    return _registry.get(action_id)


def offered():
    """The actions that make sense now, in the order they were registered."""
    return [a for a in _registry.values() if a.when is None or a.when()]


def run(action_id):
    """Runs an action."""
    action = _registry[action_id]
    if P.current is not None and not P.folder().is_dir() and not action_id.startswith("settings:"):
        ui.say(style.yellow(t("main.folder_gone", path=P.folder())))
        ui.pause()
        return
    if action.remember and P.current is not None:
        recents.remember(P.current.folder_text, action_id)
    session, before = ui.current(), ui.current().place
    session.place = (*([P.current.name] if P.current else []), action.name())
    safely(action.call)
    session.place = before


def safely(function):
    """Orbit survives any failure of what it does: it says what happened, where the details are, and goes on. Then, if
    something was said that was not seen yet, the usual pause."""
    result = None
    try:
        result = function()
    except (KeyboardInterrupt, EOFError):
        raise
    except Exception as error:  # noqa: BLE001 - whatever it is
        what = f"{type(error).__name__}: {error}"
        ui.say("")
        ui.say(style.red(t("common.unexpected_error", error=what)))
        if details := _keep_details():
            ui.say(style.gray(t("common.error_details", path=details)))
    ui.pause_if_unseen()
    return result


def _keep_details():
    """Leaves the last error in the data folder, to be able to tell what happened. Returns the file, or None."""
    path = store.data_folder() / "last_error.txt"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"Orbit {__version__}\n{traceback.format_exc()}", encoding="utf-8")
    except OSError:
        return None
    return path
