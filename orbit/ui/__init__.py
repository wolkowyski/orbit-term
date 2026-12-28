"""The screen session that the whole menu uses: say(), confirm(), ask(), pause(), menu()...

Until the program starts a terminal it is a plain-text session; tests install one over a fake terminal."""

_current = None


def current():
    global _current
    if _current is None:
        from orbit.ui.session import Session

        _current = Session()
    return _current


def use(session):
    global _current
    _current = session


def _delegate(name):
    def call(*args, **kwargs):
        return getattr(current(), name)(*args, **kwargs)

    call.__name__ = name
    return call


say = _delegate("say")
clear = _delegate("clear")
pause = _delegate("pause")
pause_if_unseen = _delegate("pause_if_unseen")
confirm = _delegate("confirm")
ask = _delegate("ask")
choose = _delegate("choose")
view = _delegate("view")
menu = _delegate("menu")
check = _delegate("check")
dialog = _delegate("dialog")
yes_no = _delegate("yes_no")
confirm_typing = _delegate("confirm_typing")
ask_text = _delegate("ask_text")
help = _delegate("help")
watch_process = _delegate("watch_process")
wait_process = _delegate("wait_process")
wait = _delegate("wait")
tell = _delegate("tell")


def hint(text):
    """[the gray text that explains a screen, a blank line], or nothing if the settings leave them out."""
    from orbit.core import preferences
    from orbit.ui import style

    return [style.gray(text), ""] if preferences.get("hints") else []


run = _delegate("run")
