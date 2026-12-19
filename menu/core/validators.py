"""Checks for what the user types. Each one returns the clean value or raises ValueError with the message."""
import os
import re
from pathlib import Path

from menu.core import project as P
from menu.i18n import t


def clean_path(value):
    """A typed or pasted path without extra spaces or quotes (Windows adds them when copying as path)."""
    return value.strip().strip('"').strip()


def project_name(value, except_for=None):
    value = value.strip()
    if not value:
        raise ValueError(t("validate.name_empty"))
    if any(c in value for c in '\\/:*?"<>|'):
        raise ValueError(t("validate.name_symbols"))
    if any(p is not except_for and p["nombre"].casefold() == value.casefold() for p in P.projects):
        raise ValueError(t("validate.name_taken"))
    return value


def current_project_name(value):
    return project_name(value, except_for=P.current.data if P.current else None)


def simple_name(value):
    """A simple name (environment variable, editor or environment folder): not empty, without * ? " < > |."""
    value = clean_path(value)
    if not value:
        raise ValueError(t("validate.not_empty"))
    if any(c in value for c in '*?"<>|'):
        raise ValueError(t("validate.simple_symbols"))
    return value


def existing_folder(value, empty_message, missing_message):
    path = clean_path(value)
    if not path:
        raise ValueError(empty_message)
    folder = Path(path).expanduser()
    if not folder.is_dir():
        raise ValueError(missing_message)
    return os.path.abspath(folder)


def releases_folder(value):
    """A folder that already exists (the releases one). With - it stays undefined."""
    if value.strip() == "-":
        return ""
    return existing_folder(value, t("validate.folder_or_dash"), t("validate.folder_missing_or_dash"))


def required_releases_folder(value):
    """In the wizard, «Continuar» needs a folder that exists (to skip it there is «Saltar»)."""
    if not clean_path(value):
        raise ValueError(t("validate.path_or_skip"))
    return releases_folder(value)


def plain_existing_folder(value):
    return existing_folder(value, t("validate.folder_empty"), t("validate.folder_missing"))


def project_folder(value, except_for=None):
    """The project folder: it must exist and cannot belong to another project."""
    absolute = existing_folder(value, t("validate.project_folder_empty"), t("validate.folder_missing"))
    for other in P.projects:
        if other is not except_for and os.path.normcase(os.path.abspath(other["carpeta"])) == os.path.normcase(absolute):
            raise ValueError(t("validate.folder_taken", name=other["nombre"]))
    return absolute


def current_project_folder(value):
    return project_folder(value, except_for=P.current.data if P.current else None)


def inside_project(value, base):
    """(absolute path, path relative to the project) of what was typed: tools/tests, or the full path, with
    / or \\. Raises ValueError if it points outside the project."""
    base = Path(base)
    path = Path(clean_path(value).replace("\\", "/") or ".")
    absolute = path if path.is_absolute() else base / path
    try:
        return absolute, absolute.resolve().relative_to(base.resolve())
    except ValueError:
        raise ValueError("outside") from None


def tests_folder(value, base=None):
    """The tests folder: inside the project (it may not exist yet; the menu shows it in red)."""
    try:
        _, relative = inside_project(value, base if base is not None else P.folder())
    except ValueError:
        raise ValueError(t("validate.tests_inside")) from None
    if str(relative) == ".":
        raise ValueError(t("validate.tests_not_root"))
    return relative.as_posix()


def project_file(value, base=None):
    """A file inside the project (it may not exist yet). With - it stays undefined."""
    if value.strip() == "-":
        return ""
    try:
        absolute, relative = inside_project(value, base if base is not None else P.folder())
    except ValueError:
        raise ValueError(t("validate.file_inside")) from None
    if str(relative) == "." or absolute.is_dir():
        raise ValueError(t("validate.file_not_folder"))
    return relative.as_posix()


def identifier(value):
    value = value.strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(t("validate.identifier"))
    return value


def python_version(value):
    value = value.strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+", value):
        raise ValueError(t("validate.python_version"))
    return value


def environment_folder_name(value, used=()):
    """The folder name of a new environment: one name, no paths, not used by another environment."""
    value = clean_path(value)
    if not value:
        raise ValueError(t("validate.env_name_empty"))
    if any(c in value for c in '\\/:*?"<>|') or value in (".", ".."):
        raise ValueError(t("validate.env_name_symbols"))
    if value.casefold() in {u.casefold() for u in used}:
        raise ValueError(t("validate.env_name_taken"))
    return value


def version_number(value, extra=None):
    """A version like 0.2.1-dev. `extra` may return one more problem text."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(-dev)?", value):
        raise ValueError(t("validate.version_format"))
    problem = extra(value) if extra else None
    if problem:
        raise ValueError(t("validate.version_other", problem=problem))
    return value
