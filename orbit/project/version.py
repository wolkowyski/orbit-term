"""The project's version: finding where it is written (each technology has its place) and changing it."""

import re
from pathlib import Path

_QUOTED = r'^(\s*(?:export\s+)?{name}\s*(?::\s*\w+\s*)?=\s*["\'])([^"\']+)(["\'])'
# file, and how its version line looks: (what goes before)(the version)(what goes after)
_PLACES = (
    ("pyproject.toml", r'^(version\s*=\s*")([^"]+)(")'),
    ("Cargo.toml", r'^(version\s*=\s*")([^"]+)(")'),
    ("package.json", r'("version"\s*:\s*")([^"]+)(")'),
    ("composer.json", r'("version"\s*:\s*")([^"]+)(")'),
    ("deno.json", r'("version"\s*:\s*")([^"]+)(")'),
    ("pubspec.yaml", r"^(version:\s*)([^\s#]+)()"),
    ("mix.exs", r'^(\s*(?:@version|version:)\s*")([^"]+)(")'),
    ("gradle.properties", r"^(version\s*=\s*)(\S+)()"),
    ("build.gradle", r'^(version\s*=?\s*["\'])([^"\']+)(["\'])'),
    ("build.gradle.kts", r'^(version\s*=\s*")([^"]+)(")'),
    ("Directory.Build.props", r"(<Version>)([^<]+)(</Version>)"),
    ("VERSION", r"^()(\d\S*)()"),
)


def find(data):
    """(file, version, pattern) of where the version is, or None. What the settings say goes first."""
    folder = Path(data["carpeta"])
    if data["version_archivo"]:
        pattern = _QUOTED.format(name=re.escape(data["version_variable"] or "__version__"))
        return _match(folder / data["version_archivo"], pattern)
    for name, pattern in _PLACES:
        found = _match(folder / name, pattern)
        if found:
            return found
    for path in sorted(folder.glob("*/__init__.py")) + sorted(folder.glob("src/*/__init__.py")):
        found = _match(path, _QUOTED.format(name="__version__"))
        if found:
            return found
    return None


def _match(path, pattern):
    try:
        found = re.search(pattern, path.read_text(encoding="utf-8", errors="replace"), re.M)
    except OSError:
        return None
    return (path, found.group(2).strip(), pattern) if found else None


def read(data):
    found = find(data)
    return found[1] if found else None


def write(place, new):
    """Changes the version in its file, and nothing else of it. Raises OSError if it cannot be written."""
    path, _, pattern = place
    text = path.read_bytes().decode("utf-8")
    path.write_bytes(
        re.sub(pattern, lambda m: m.group(1) + new + m.group(3), text, count=1, flags=re.M).encode("utf-8")
    )


def next_versions(current):
    """[(kind, version)] for a version like 1.4.2 (what goes after a dash, like -dev, is dropped)."""
    found = re.match(r"v?(\d+)\.(\d+)(?:\.(\d+))?", current or "")
    if not found:
        return [("first", "0.1.0"), ("first_final", "1.0.0")]
    major, minor, patch = (int(part or 0) for part in found.groups())
    return [
        ("patch", f"{major}.{minor}.{patch + 1}"),
        ("minor", f"{major}.{minor + 1}.0"),
        ("major", f"{major + 1}.0.0"),
    ]
