"""Color arithmetic for the themes: mixing, contrast and the 256 fixed colors of a terminal.

A color is always «#RRGGBB» here. The first 16 colors of a terminal are not used to guess anything: each person
paints them as they like, and a letter and its background can end up being the same beige."""

from functools import lru_cache

LEAST = 4.5  # contrast between letters and background that WCAG asks for
_STEPS = (0, 95, 135, 175, 215, 255)  # the levels of the 6 x 6 x 6 cube


def parts(color):
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5))


def written(red, green, blue):
    return f"#{round(red):02X}{round(green):02X}{round(blue):02X}"


def mix(color, other, part):
    """`color` with `part` (0 to 1) of `other`."""
    return written(*(a + (b - a) * part for a, b in zip(parts(color), parts(other), strict=True)))


@lru_cache(maxsize=1024)
def light(color):
    """Relative luminance (WCAG)."""
    red, green, blue = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in _unit(color))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _unit(color):
    return [value / 255 for value in parts(color)]


def contrast(a, b):
    low, high = sorted((light(a), light(b)))
    return (high + 0.05) / (low + 0.05)


def strength(color):
    """How far it is from being a gray."""
    return max(parts(color)) - min(parts(color))


@lru_cache(maxsize=1024)
def nearest(color):
    """The number of the closest of the colors 16 to 255, that are the same in every terminal."""
    wanted = parts(color)

    def far(other):
        return sum((a - b) ** 2 for a, b in zip(wanted, other, strict=True))

    cube = [min(range(6), key=lambda n: abs(_STEPS[n] - value)) for value in wanted]
    gray = max(0, min(23, round((sum(wanted) / 3 - 8) / 10)))
    if far([8 + 10 * gray] * 3) < far([_STEPS[n] for n in cube]):
        return 232 + gray
    return 16 + 36 * cube[0] + 6 * cube[1] + cube[2]


def of_number(number):
    """The color of one of the numbers 16 to 255."""
    if number >= 232:
        return written(*[8 + 10 * (number - 232)] * 3)
    number -= 16
    return written(_STEPS[number // 36], _STEPS[number // 6 % 6], _STEPS[number % 6])


def snap(color):
    return of_number(nearest(color))


def apart(color, *backs, least=2.0, only256=False):
    """`color`, or the closest one to it that is told from every one of `backs` at a glance."""
    limit = "#FFFFFF" if sum(map(light, backs)) / len(backs) < 0.18 else "#000000"
    for step in range(21):
        found = mix(color, limit, step / 20)
        found = snap(found) if only256 else found
        if all(contrast(found, back) >= least for back in backs):
            return found
    return limit


def readable(color, *backs, least=LEAST, only256=False):
    """`color`, or the closest one to it that can be read on every one of `backs`."""
    limit = "#FFFFFF" if sum(map(light, backs)) / len(backs) < 0.18 else "#000000"
    for step in range(21):
        found = mix(color, limit, step / 20)
        found = snap(found) if only256 else found
        if all(contrast(found, back) >= least for back in backs):
            return found
    return limit
