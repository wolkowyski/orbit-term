"""GitHub: connecting, uploading, bringing and cloning. The «server» is a bare repository in a temporary folder,
so nothing here touches the network or a real repository."""

import os
import shutil
import socket
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from support import (
    GIT,
    GitTestCase,
    TempRepo,
    assert_on_screen,
    char,
    ctrl,
    enter,
    key,
    let_it_run,
    on_text,
    text,
    wait_for,
)

from orbit.core import project as P
from orbit.git import sync
from orbit.project import wizard
from orbit.ui.session import Session


def bare():
    folder = Path(tempfile.mkdtemp(prefix="servidor con espacio "))
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(folder)], check=True)
    return folder


class AddressTests(unittest.TestCase):
    def test_addresses_and_the_name_they_give(self):
        for url in (
            "https://github.com/ana/mi-app.git",
            "git@github.com:ana/mi-app.git",
            "ssh://git@github.com/ana/mi-app",
        ):
            self.assertEqual(sync.valid_url(url), url)
            self.assertEqual(sync.name_from_url(url), "mi-app")
        with self.assertRaises(ValueError):
            sync.valid_url("mi app")


@unittest.skipIf(GIT is None, "Git is not installed")
class SyncTests(GitTestCase):
    def setUp(self):
        super().setUp()
        self.server = bare()
        self.addCleanup(shutil.rmtree, self.server, True)

    def connect(self):
        self.repo.git("remote", "add", "origin", str(self.server))

    def server_log(self, branch="main"):
        return subprocess.run(
            ["git", "log", "--format=%s", branch], cwd=self.server, capture_output=True, encoding="utf-8"
        ).stdout.split("\n")[:-1]

    def other_clone(self):
        other = TempRepo(init=False)
        self.addCleanup(other.cleanup)
        shutil.rmtree(other.path)
        subprocess.run(["git", "clone", "-q", str(self.server), str(other.path)], check=True)
        return other

    def test_connect_and_upload_for_the_first_time(self):
        self.repo.git("tag", "v1.0")
        said = self.act(
            sync.connection,
            *text(str(self.server)),
            enter(),
            char("s"),
            assert_on_screen("Voy a subir 1 commit de"),
            assert_on_screen("v1.0"),
            char("s"),
        )
        self.assertIn("conectado a", said)
        self.assertIn("está al día", said)
        self.assertEqual(self.server_log(), ["primero"])
        self.assertIn("v1.0", subprocess.run(["git", "tag"], cwd=self.server, capture_output=True, text=True).stdout)
        self.assertEqual(self.repo.git("rev-parse", "--abbrev-ref", "@{u}"), "origin/main")

    def test_upload_without_a_server_offers_to_connect(self):
        said = self.act(sync.upload, char("n"))
        self.assertIn("todavía no está conectado", said)

    def test_nothing_to_upload(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.assertIn("GitHub ya tiene todos tus commits", self.act(sync.upload))

    def test_bring_new_commits_from_the_server(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        other = self.other_clone()
        other.commit("a.txt", "desde otra compu\n", "desde la otra compu")
        other.git("push", "-q")
        said = self.act(sync.download, char("s"))
        self.assertIn("trajiste 1 commit", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "desde otra compu\n")

    def test_both_sides_changed_are_joined(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        other = self.other_clone()
        other.commit("b.txt", "b\n", "de la otra")
        other.git("push", "-q")
        self.repo.commit("c.txt", "c\n", "mío")
        said = self.act(sync.download, char("s"))
        self.assertIn("Hay que juntar los dos", said)
        self.assertTrue((self.repo.path / "b.txt").exists())
        said = self.act(sync.upload, char("s"))
        self.assertIn("está al día", said)
        self.assertIn("mío", self.server_log())
        self.assertIn("de la otra", self.server_log())

    def test_after_renaming_an_uploaded_commit_it_can_upload_with_force(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.repo.git("commit", "-q", "--amend", "-m", "primero renombrado")
        self.act(sync.upload, assert_on_screen("Traer primero"), key("right"), enter(), *text("FORZAR"), enter())
        self.assertEqual(self.server_log(), ["primero renombrado"])

    def test_when_github_is_ahead_it_offers_to_bring_first(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        other = self.other_clone()
        other.commit("d.txt", "d\n", "nuevo allá")
        other.git("push", "-q")
        said = self.act(sync.upload, char("n"))
        self.assertIn("GitHub tiene 1 commit que tú no tienes", said)

    def test_a_server_that_cannot_be_reached_is_explained(self):
        self.repo.git("remote", "add", "origin", "https://127.0.0.1:9/nadie/nada.git")
        said = self.act(sync.download)
        self.assertTrue("No se pudo llegar" in said or "iniciar sesión" in said, said)

    def test_disconnect_keeps_everything(self):
        self.connect()
        self.act(sync.connection, on_text("Desconectar de GitHub"), char("s"))
        self.assertEqual(self.repo.git("remote"), "")


@unittest.skipIf(GIT is None, "Git is not installed")
class CloneTests(GitTestCase):
    def setUp(self):
        super().setUp()
        self.server = bare()
        self.addCleanup(shutil.rmtree, self.server, True)
        self.repo.git("push", "-q", str(self.server), "main")
        self.parent = TempRepo(init=False)
        self.addCleanup(self.parent.cleanup)
        self.addCleanup(os.environ.__setitem__, "ORBIT_MENU_CONFIG", os.environ["ORBIT_MENU_CONFIG"])
        os.environ["ORBIT_MENU_CONFIG"] = str(self.parent.path / "datos" / "proyectos.json")
        P.projects = []

    def test_a_project_comes_from_github_and_is_added(self):
        said = self.act(
            wizard.clone_project,
            *text(str(self.server)),
            enter(),
            ctrl("a"),
            *text(str(self.parent.path)),
            enter(),
            let_it_run,
        )
        [project] = P.projects
        self.assertEqual(Path(project["carpeta"]), self.parent.path / self.server.name)
        self.assertTrue((self.parent.path / self.server.name / "a.txt").exists())
        self.assertIn("ya está en tu lista", said)

    def test_an_address_that_does_not_exist_is_explained(self):
        said = self.act(
            wizard.clone_project,
            *text("https://127.0.0.1:9/nadie/nada.git"),
            enter(),
            ctrl("a"),
            *text(str(self.parent.path)),
            enter(),
            wait_for("No se pudo llegar"),
            enter(),
        )
        self.assertIn("No se pudo llegar", said)
        self.assertEqual(P.projects, [])


class NetworkTests(GitTestCase):
    def test_ssh_never_stops_to_ask(self):
        """Old: the first time with a server, ssh asked «Are you sure?» over Orbit's screen and everything hung."""
        self.assertIn("BatchMode=yes", sync._network_env()["GIT_SSH_COMMAND"])
        self.repo.git("config", "core.sshCommand", "ssh -i mi_clave")
        self.assertNotIn("GIT_SSH_COMMAND", sync._network_env())  # the user's own command is respected

    def test_a_server_that_does_not_answer_can_be_left(self):
        """Old: without an answer the screen was frozen until the connection gave up, minutes later."""
        with socket.create_server(("127.0.0.1", 0)) as silent:
            self.repo.git("remote", "add", "origin", f"http://127.0.0.1:{silent.getsockname()[1]}/x.git")
            self.addCleanup(setattr, Session, "patience", Session.patience)
            Session.patience = 0.2
            began = time.monotonic()
            said = self.act(sync.download, wait_for("Hablando con el servidor"), on_text("Cancelar"))
        self.assertIn("Cancelado.", said)
        self.assertLess(time.monotonic() - began, 10)

    def test_versions_that_the_server_refuses_are_said(self):
        """Old: «Versiones subidas» also when the server had not taken them."""
        server = bare()
        self.addCleanup(shutil.rmtree, server, True)
        hook = server / "hooks" / "update"
        hook.write_text('#!/bin/sh\ncase "$1" in refs/tags/*) exit 1;; esac\n')
        hook.chmod(0o755)
        self.repo.git("remote", "add", "origin", str(server))
        self.repo.git("tag", "1.0.0")
        said = self.act(sync.upload, char("s"))
        self.assertIn("está al día", said)
        self.assertIn("estas versiones no: 1.0.0", said)


if __name__ == "__main__":
    unittest.main()
