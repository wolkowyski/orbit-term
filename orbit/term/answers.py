"""Asking a terminal which colors it has, and understanding what it answers. The answers arrive among the keys."""

import re

from orbit.term.events import Colors

# Its letters, its background and its own 16. The last question is one that every terminal answers, so when that answer
# comes there are no more to wait for.
QUESTIONS = "".join(f"\033]{what};?\033\\" for what in (10, 11, *(f"4;{n}" for n in range(16)))) + "\033[c"
_COLOR = re.compile(
    r"\033\](\d+)(?:;(\d+))?;rgba?:([0-9a-fA-F]+)/([0-9a-fA-F]+)/([0-9a-fA-F]+)[^\007\033]*(?:\007|\033\\)"
)
_ANY = re.compile(r"\033\][^\007\033]*(?:\007|\033\\)")
_LAST = re.compile(r"\033\[\?[0-9;]*c")
LONGEST = 64


class Answers:
    def __init__(self):
        self.said = {}  # {"10": color, "4;3": color}

    def read(self, data):
        """What `data` starts with: (letters it takes, Colors or None). 0 letters: an answer that has not arrived whole;
        None: it is not one."""
        if data.startswith("\033]"):
            match = _COLOR.match(data)
            if match:
                self._keep(*match.groups())
                return match.end(), None
            other = _ANY.match(data)
            return other.end() if other else 0 if len(data) < LONGEST else len(data), None
        if data.startswith("\033[?"):
            match = _LAST.match(data)
            if match:
                return match.end(), self._all()
            return 0 if re.fullmatch(r"\033\[\?[0-9;]*", data) and len(data) < LONGEST else None, None
        return None, None

    def _keep(self, what, number, *parts):
        """«rgb:1212/1010/0e0e»: each part has from one to four digits."""
        values = (round(int(part, 16) / (16 ** len(part) - 1) * 255) for part in parts)
        self.said[f"{what};{number}" if number else what] = "#" + "".join(f"{value:02X}" for value in values)

    def _all(self):
        said, self.said = self.said, {}
        if "10" not in said or "11" not in said:
            return None
        return Colors(said["10"], said["11"], {n: said[f"4;{n}"] for n in range(16) if f"4;{n}" in said})
