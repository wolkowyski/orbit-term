"""Every action Orbit offers, registered once. Menus, the general search (Ctrl+K) and the recent list are all built
from here, so a new action shows up everywhere by adding a line. Actions are written as «module:function» and their
module is only read when one runs, so having many does not make Orbit slower to open."""

from importlib import import_module

from orbit import ui
from orbit.core import project as P
from orbit.core import recents
from orbit.i18n import has, t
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
        """What it is for, in a few words."""
        return t(f"about.{self.id}") if has(f"about.{self.id}") else ""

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
    """Runs an action. An unexpected error is shown and Orbit stays open (Ctrl+C still leaves). Afterwards, if the
    action said something that has not been seen yet, the usual pause."""
    action = _registry[action_id]
    if P.current is not None and not P.folder().is_dir() and not action_id.startswith("settings:"):
        ui.say(style.yellow(t("main.folder_gone", path=P.folder())))
        ui.pause()
        return
    if action.remember and P.current is not None:
        recents.remember(P.current.folder_text, action_id)
    session, before = ui.current(), ui.current().place
    session.place = (*([P.current.name] if P.current else []), action.name())
    try:
        action.call()
    except (KeyboardInterrupt, EOFError):
        raise
    except Exception as error:  # noqa: BLE001 - Orbit must survive any failure of an action
        ui.say("")
        ui.say(style.red(t("common.unexpected_error", error=error)))
        ui.say(style.gray(t("common.still_open")))
    ui.pause_if_unseen()
    session.place = before
