"""Every action the menu offers, registered once. Menus, the general search (Ctrl+K) and the recent list are
all built from here, so a new action shows up everywhere by registering it."""
from dataclasses import dataclass

from menu import ui
from menu.core import project as P
from menu.core import recents
from menu.i18n import t
from menu.ui import style


@dataclass
class Action:
    id: str
    label: str          # text key of its name
    function: object
    path: tuple = ()    # text keys of where it lives (for example the Git menu and its section)
    danger: bool = False
    keywords: str = ""  # text key with more words for the search
    remember: bool = True

    def name(self):
        return t(self.label)

    def where(self):
        return t("common.breadcrumb_separator").join(t(p) for p in self.path)

    def search_words(self):
        return f"{self.where()} {t(self.keywords) if self.keywords else ''}"


_registry = {}


def register(action_id, label, function, path=(), danger=False, keywords="", remember=True):
    _registry[action_id] = Action(action_id, label, function, tuple(path), danger, keywords, remember)
    return _registry[action_id]


def get(action_id):
    return _registry.get(action_id)


def all_actions():
    return list(_registry.values())


def run(action_id):
    """Runs an action. An unexpected error is shown and the menu stays open (Ctrl+C still leaves). Afterwards,
    if the action said something that has not been seen yet, the usual pause."""
    action = _registry[action_id]
    if P.current is not None and not P.folder().is_dir() and not action_id.startswith("settings:"):
        ui.say(style.yellow(t("main.folder_gone", path=P.folder())))
        ui.pause()
        return
    if action.remember and P.current is not None:
        recents.remember(P.current.folder_text, action_id)
    try:
        action.function()
    except (KeyboardInterrupt, EOFError):
        raise
    except Exception as error:  # noqa: BLE001 - the menu must survive any failure of an action
        ui.say("")
        ui.say(style.red(t("common.unexpected_error", error=error)))
        ui.say(style.gray(t("common.still_open")))
    ui.pause_if_unseen()
