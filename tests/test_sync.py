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
    on_text,
    text,
    wait_for,
)

from orbit.core import project as P
from orbit.git import sync
from orbit.project import wizard
from orbit.ui.session import Session


def bare():
    folder = Path(tempfile.mkdtemp(prefix="server with space "))
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(folder)], check=True)
    return folder


class AddressTests(unittest.TestCase):
    def test_addresses_and_the_name_they_give(self):
        for url in (
            "https://github.com/ana/my-app.git",
            "git@github.com:ana/my-app.git",
            "ssh://git@github.com/ana/my-app",
        ):
            self.assertEqual(sync.valid_url(url), url)
            self.assertEqual(sync.name_from_url(url), "my-app")
        with self.assertRaises(ValueError):
            sync.valid_url("my app")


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
            char("y"),
            assert_on_screen("1 commit"),
            assert_on_screen("v1.0"),
            char("y"),
        )
        self.assertIn("onnected to", said)
        self.assertIn("is up to date", said)
        self.assertEqual(self.server_log(), ["first"])
        self.assertIn("v1.0", subprocess.run(["git", "tag"], cwd=self.server, capture_output=True, text=True).stdout)
        self.assertEqual(self.repo.git("rev-parse", "--abbrev-ref", "@{u}"), "origin/main")

    def test_upload_without_a_server_offers_to_connect(self):
        said = self.act(sync.upload, char("n"))
        self.assertIn("is not connected", said)

    def test_nothing_to_upload(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.assertIn("GitHub already has all your commits", self.act(sync.upload))

    def test_bring_new_commits_from_the_server(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        other = self.other_clone()
        other.commit("a.txt", "from another computer\n", "from the other computer")
        other.git("push", "-q")
        said = self.act(sync.download, char("y"))
        self.assertIn("1 commit", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "from another computer\n")

    def test_both_sides_changed_are_joined(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        other = self.other_clone()
        other.commit("b.txt", "b\n", "from the other")
        other.git("push", "-q")
        self.repo.commit("c.txt", "c\n", "mine")
        said = self.act(sync.download, char("y"))
        self.assertIn("have to be joined", said)
        self.assertTrue((self.repo.path / "b.txt").exists())
        said = self.act(sync.upload, char("y"))
        self.assertIn("is up to date", said)
        self.assertIn("mine", self.server_log())
        self.assertIn("from the other", self.server_log())

    def test_after_renaming_an_uploaded_commit_it_can_upload_with_force(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        self.repo.git("commit", "-q", "--amend", "-m", "first renamed")
        self.act(sync.upload, assert_on_screen("Bring first"), key("right"), enter(), *text("FORCE"), enter())
        self.assertEqual(self.server_log(), ["first renamed"])

    def test_when_github_is_ahead_it_offers_to_bring_first(self):
        self.connect()
        self.repo.git("push", "-q", "-u", "origin", "main")
        other = self.other_clone()
        other.commit("d.txt", "d\n", "new there")
        other.git("push", "-q")
        said = self.act(sync.upload, char("n"))
        self.assertIn("GitHub has 1 commit", said)

    def test_a_server_that_cannot_be_reached_is_explained(self):
        self.repo.git("remote", "add", "origin", "https://127.0.0.1:9/nobody/nothing.git")
        said = self.act(sync.download)
        self.assertTrue("could not be reached" in said or "sign in" in said, said)

    def test_disconnect_keeps_everything(self):
        self.connect()
        self.act(sync.connection, on_text("Disconnect from GitHub"), char("y"))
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
        os.environ["ORBIT_MENU_CONFIG"] = str(self.parent.path / "data" / "projects.json")
        P.projects = []

    def test_a_project_comes_from_github_and_is_added(self):
        self.act(
            wizard.clone_project,
            *text(str(self.server)),
            enter(),
            ctrl("a"),
            *text(str(self.parent.path)),
            enter(),
            wait_for("Decide step by step"),
            enter(),
        )
        [project] = P.projects
        self.assertEqual(Path(project["folder"]), self.parent.path / self.server.name)
        self.assertTrue((self.parent.path / self.server.name / "a.txt").exists())
        self.assertIn("is on your list", self.ui.notice)

    def test_an_address_that_does_not_exist_is_explained(self):
        said = self.act(
            wizard.clone_project,
            *text("https://127.0.0.1:9/nobody/nothing.git"),
            enter(),
            ctrl("a"),
            *text(str(self.parent.path)),
            enter(),
            wait_for("could not be reached"),
            enter(),
        )
        self.assertIn("could not be reached", said)
        self.assertEqual(P.projects, [])


class NetworkTests(GitTestCase):
    def test_ssh_never_stops_to_ask(self):
        """Old: the first time with a server, ssh asked «Are you sure?» over Orbit's screen and everything hung."""
        self.assertIn("BatchMode=yes", sync._network_env()["GIT_SSH_COMMAND"])
        self.repo.git("config", "core.sshCommand", "ssh -i my_key")
        self.assertNotIn("GIT_SSH_COMMAND", sync._network_env())  # the user's own command is respected

    def test_a_server_that_does_not_answer_can_be_left(self):
        """Old: without an answer the screen was frozen until the connection gave up, minutes later."""
        with socket.create_server(("127.0.0.1", 0)) as silent:
            self.repo.git("remote", "add", "origin", f"http://127.0.0.1:{silent.getsockname()[1]}/x.git")
            self.addCleanup(setattr, Session, "patience", Session.patience)
            Session.patience = 0.2
            began = time.monotonic()
            said = self.act(sync.download, wait_for("Talking to the server"), on_text("Cancel"))
        self.assertIn("Cancelled.", said)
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
        said = self.act(sync.upload, char("y"))
        self.assertIn("is up to date", said)
        self.assertIn("1.0.0", said)


if __name__ == "__main__":
    unittest.main()
