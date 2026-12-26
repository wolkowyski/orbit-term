"""What versions before 2.3 left in the data folder: the same things, in files and with keys named in Spanish. The first
time Orbit opens they are copied with their names of today; the old files stay as they were, so an older version still
opens. This is the only place that knows those names."""

from orbit.core import files

PROJECT = {
    "nombre": "name",
    "carpeta": "folder",
    "favorito": "favorite",
    "inicio": "start",
    "comando": "command",
    "comando_tests": "tests_command",
    "comandos": "commands",
    "entornos": "environments",
    "version_archivo": "version_file",
    "notas_archivo": "notes_file",
    "excluidos": "excluded",
    "colores": "use_colors",
    "terminal_aparte": "separate_terminal",
    "variable_qt": "qt_variable",
}
SETTINGS = {
    "tema": "theme",
    "idioma": "language",
    "inicio_animado": "opening_animation",
    "transiciones": "transitions",
    "logo_animado": "moving_logo",
}
# «clasico» is not here: the first versions wrote it by themselves with any other setting, so it was seldom chosen.
THEMES = {
    "ambar": "amber",
    "bosque": "forest",
    "brasa": "ember",
    "claro": "light",
    "contraste": "contrast",
    "fosforo": "phosphor",
    "grafito": "graphite",
    "nocturno": "night",
    "oceano": "ocean",
    "piton": "python",
    "sakura": "sakura",
}
NOTE = {"texto": "text", "hecho": "done", "cuando": "when"}
TESTS = {"cuando": "when", "historial": "history", "fallaron": "failed"}
TRASH = {"proyecto": "project", "tipo": "kind", "cuando": "when", "archivos": "files", "rama": "branch"}
TRASH_FOLDER, TRASH_MANIFEST, TRASH_FILES = "papelera", "papelera.json", "archivos"


def renamed(data, names):
    """`data` with its keys of today, also in the dictionaries of its lists."""
    if isinstance(data, list):
        return [renamed(item, names) for item in data]
    if isinstance(data, dict):
        return {names.get(key, key): renamed(value, names) for key, value in data.items()}
    return data


def projects(data):
    """The list of projects of a file of any version, or None if it has none."""
    items = data.get("projects", data.get("proyectos")) if isinstance(data, dict) else data
    return renamed(items, PROJECT) if isinstance(items, list) else None


def _projects_file(data):
    return {"version": 2, "projects": projects(data) or []}


def _settings(data):
    found = renamed(data, SETTINGS)
    return {**found, "theme": THEMES.get(found.get("theme"), "")}


def _by_project(names):
    return lambda data: {folder: renamed(kept, names) for folder, kept in data.items()}


FILES = (
    ("proyectos.json", "projects.json", _projects_file),
    ("ajustes.json", "settings.json", _settings),
    ("recientes.json", "recent.json", dict),
    ("abiertos.json", "opened.json", dict),
    ("pendientes.json", "to_do.json", _by_project(NOTE)),
    ("pruebas.json", "test_results.json", _by_project(TESTS)),
)


def bring_up_to_date(folder):
    """Nothing is lost if it fails half way: what could not be brought is tried again the next time."""
    try:
        for old, new, today in FILES:
            if (folder / old).is_file() and not (folder / new).exists():
                data = files.read_json(folder / old)
                if data:
                    files.write_json(folder / new, today(data))
        for copy in (folder / "backups").glob("proyectos_*.json"):
            copy.rename(copy.with_name(copy.name.replace("proyectos_", "projects_", 1)))
        _bring_trash(folder)
    except OSError:
        pass


def _bring_trash(folder):
    old, new = folder / TRASH_FOLDER, folder / "trash"
    if not old.is_dir():
        return
    new.mkdir(exist_ok=True)
    for entry in old.iterdir():
        manifest = entry / TRASH_MANIFEST
        if manifest.is_file():
            data = renamed(files.read_json(manifest), TRASH)
            data["kind"] = "files" if data.get("kind") == TRASH_FILES else data.get("kind")
            if (entry / TRASH_FILES).is_dir():
                (entry / TRASH_FILES).rename(entry / "files")
            files.write_json(entry / "trash.json", data)
            manifest.unlink()
        entry.rename(new / entry.name)
    old.rmdir()
