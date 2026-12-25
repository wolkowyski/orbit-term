"""Publishing a version, and what is on GitHub (with a stand-in for its program)."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from support import GIT, GitTestCase, assert_on_screen, enter, esc, on_text, text

from orbit.git import github, release


class NotesTests(GitTestCase):
    def test_what_changed_since_the_last_version_in_groups(self):
        self.repo.git("tag", "v1.0.0")
        for message in (
            "feat(web): modo oscuro",
            "fix: el botón",
            "chore: limpiar",
            "algo suelto",
            "perf: el doble de rápido",
            "refactor!: otra forma de guardar",
        ):
            self.repo.commit("a.txt", message, message)
        groups = release.changes_since("v1.0.0")
        self.assertEqual(
            groups,
            {
                "release.new": ["Modo oscuro"],
                "release.fixed": ["El botón"],
                "release.faster": ["El doble de rápido"],
                "release.other": ["Otra forma de guardar", "Algo suelto"],
            },
        )
        self.assertEqual(release.suggested("1.0.0", groups), 1)  # something new: 1.1.0
        self.assertEqual(release.suggested("1.0.0", {"release.fixed": ["x"]}), 0)


@unittest.skipIf(GIT is None, "Git is not installed")
class PublishTests(GitTestCase):
    columns, rows = 110, 40

    def setUp(self):
        super().setUp()
        self.repo.commit("package.json", '{\n  "version": "1.4.0"\n}\n', "chore: datos")
        self.repo.git("tag", "v1.4.0")
        self.repo.commit("CHANGELOG.md", "# Cambios\n\n## 1.4.0\n\n- lo de antes\n", "docs: cambios")
        self.repo.commit("a.txt", "x", "feat: exportar a PDF")

    def test_the_whole_way(self):
        said = self.act(
            release.publish,
            assert_on_screen("Versión actual: 1.4.0"),
            assert_on_screen("algo nuevo"),
            enter(),
            assert_on_screen("escribir 1.5.0 en package.json"),
            assert_on_screen("Exportar a PDF"),
            on_text("Publicar sin subir"),
        )
        self.assertIn("Versión v1.5.0 lista", said)
        self.assertEqual(json.loads((self.repo.path / "package.json").read_text())["version"], "1.5.0")
        self.assertEqual(self.log()[0], "Versión v1.5.0")
        self.assertEqual(self.repo.git("describe"), "v1.5.0")
        self.assertIn("### Nuevo", self.repo.git("tag", "-l", "--format=%(contents)", "v1.5.0"))
        changelog = (self.repo.path / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertLess(changelog.index("## 1.5.0"), changelog.index("## 1.4.0"))
        self.assertTrue(changelog.startswith("# Cambios"))
        self.assertIn("No hay commits nuevos desde v1.5.0", self.act(release.publish))

    def test_publishing_and_uploading(self):
        server = Path(tempfile.mkdtemp(prefix="servidor "))
        self.addCleanup(shutil.rmtree, server, True)
        subprocess.run(["git", "init", "-q", "--bare", str(server)], check=True)
        self.repo.git("remote", "add", "origin", str(server))
        self.act(release.publish, enter(), on_text("Publicar y subir"))
        self.assertIn("v1.5.0", subprocess.run(["git", "tag"], cwd=server, capture_output=True, text=True).stdout)

    def test_if_the_commit_fails_nothing_changes(self):
        hook = self.repo.path / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        said = self.act(release.publish, enter(), on_text("Publicar sin subir"))
        self.assertIn("no cambió nada", said)
        self.assertEqual(self.repo.git("status", "--porcelain"), "")
        self.assertEqual(self.repo.git("tag"), "v1.4.0")

    def test_leaving_half_way_changes_nothing(self):
        self.act(release.publish, enter(), esc())
        self.act(release.publish, on_text("Otro número"), *text("1.4.0"), enter())  # already there
        self.assertEqual((self.repo.git("tag"), self.log()[0]), ("v1.4.0", "feat: exportar a PDF"))


@unittest.skipIf(GIT is None, "Git is not installed")
class GitHubTests(GitTestCase):
    columns, rows = 110, 30

    def setUp(self):
        super().setUp()
        self.repo.git("remote", "add", "origin", "git@github.com:ana/app.git")
        self.folder = Path(tempfile.mkdtemp(prefix="gh falso "))
        self.addCleanup(shutil.rmtree, self.folder, True)
        self.opened = []
        patch = mock.patch.object(github.webbrowser, "open", self.opened.append)
        patch.start()
        self.addCleanup(patch.stop)

    def answer(self, data, code=0):
        """What the stand-in for gh writes."""
        script = self.folder / "gh.py"
        script.write_text(
            f"import sys; sys.stdout.write({json.dumps(data) if data is not None else ''!r}); "
            f"sys.stderr.write('not logged in' * {code}); sys.exit({code})",
            encoding="utf-8",
        )
        real = subprocess.Popen
        patch = mock.patch.object(
            github.subprocess,
            "Popen",
            lambda command, **options: real(
                [sys.executable, str(script)] if command[0] == "gh" else command, **options
            ),
        )
        patch.start()
        self.addCleanup(patch.stop)

    def test_pull_requests_open_in_the_browser(self):
        self.answer(
            [
                {
                    "number": 7,
                    "title": "Modo oscuro",
                    "author": {"login": "ana"},
                    "isDraft": False,
                    "reviewDecision": "APPROVED",
                    "url": "https://x/7",
                    "updatedAt": "2026-12-24T10:00:00Z",
                }
            ]
        )
        self.act(github.pulls, assert_on_screen("#7  Modo oscuro"), assert_on_screen("aprobado · ana"), enter(), esc())
        self.assertEqual(self.opened, ["https://x/7"])

    def test_checks_and_nothing_pending(self):
        self.answer(
            [
                {
                    "displayTitle": "fix",
                    "workflowName": "CI",
                    "headBranch": "main",
                    "status": "completed",
                    "conclusion": "failure",
                    "url": "https://x/1",
                    "updatedAt": "raro",
                }
            ]
        )
        self.act(github.checks, assert_on_screen("✘  fix"), esc())
        self.answer([])
        self.assertIn("No hay nada pendiente", self.act(github.issues))

    def test_without_a_session_it_says_how_to_start_it(self):
        self.answer(None, code=1)
        said = self.act(github.pulls)
        self.assertIn("gh auth login", said)
        self.assertIn("not logged in", said)

    def test_a_pull_request_of_this_branch(self):
        self.repo.git("switch", "-q", "-c", "nueva")
        self.assertIn("todavía no está en GitHub", self.act(github.new_pull))
        self.repo.git("update-ref", "refs/remotes/origin/nueva", "HEAD")
        self.act(github.new_pull)
        self.assertEqual(self.opened, ["https://github.com/ana/app/compare/nueva?expand=1"])


if __name__ == "__main__":
    unittest.main()
