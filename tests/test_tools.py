"""The tools: ports, all the projects at once, the version, telling a problem. And two Orbits open at the same time."""

import os
import unittest
from unittest import mock

from support import GIT, ProgramTestCase, TempRepo, assert_on_screen, enter, esc, key, on_text, wait_for

from orbit import __version__, all_projects, report, tools_menu
from orbit.core import instances, ports, preferences, store
from orbit.core import project as P


class PortTests(unittest.TestCase):
    """What each system says, copied from real ones."""

    def test_windows(self):
        connections = """
  Proto  Dirección local        Dirección remota       Estado           PID
  TCP    0.0.0.0:135            0.0.0.0:0              ESCUCHANDO       1708
  TCP    [::1]:5173             [::]:0                 LISTENING        4242
  TCP    127.0.0.1:5173         127.0.0.1:60123        ESTABLISHED      4242
  UDP    0.0.0.0:500            *:*                                     99
"""
        programs = '"svchost.exe","1708","Services","0","9 K"\n"node.exe","4242","Console","1","60 K"\n'
        found = ports.of_netstat(connections, programs)
        self.assertEqual(sorted(found), [(135, "svchost", 1708, True), (5173, "node", 4242, False)])

    def test_linux(self):
        text = (
            'LISTEN 0 511        *:5173       *:*    users:(("node",pid=4242,fd=20))\n'
            "LISTEN 0 4096 127.0.0.53%lo:53  0.0.0.0:*\n"
        )
        self.assertEqual(sorted(ports.of_ss(text)), [(53, "", 0, False), (5173, "node", 4242, False)])

    def test_macos(self):
        self.assertEqual(
            sorted(ports.of_lsof("p12\ncnode\nf20\nn*:3000\nn[::1]:3001\n")),
            [(3000, "node", 12, False), (3001, "node", 12, False)],
        )

    def test_neither_the_system_nor_orbit_can_be_ended(self):
        for port in (ports.Port(80, "", 0), ports.Port(445, "lsass", 1352, True), ports.Port(1, "orbit", os.getpid())):
            self.assertFalse(ports.can_be_ended(port))


class ToolsTests(ProgramTestCase):
    def act(self, function, *script):
        session = self.install(*script)
        function()
        self.assertEqual(self.terminal.script, [])
        return session

    def test_a_program_in_the_way_is_ended(self):
        there = [ports.Port(135, "System", 4), ports.Port(5173, "node", 4242)]
        with (
            mock.patch.object(ports, "in_use", side_effect=lambda: list(there)),
            mock.patch.object(ports, "end", return_value=True) as ended,
        ):
            self.act(
                tools_menu.show_ports,
                on_text("135"),  # it does nothing
                on_text("5173"),
                assert_on_screen("End node, that has the port 5173?"),
                on_text("Yes"),
                assert_on_screen("node ended"),
                esc(),
            )
        ended.assert_called_once_with(there[1])

    @unittest.skipIf(GIT is None, "Git is not installed")
    def test_what_is_new_in_every_project(self):
        server = TempRepo(commits=[("a.txt", "one", "first")])
        self.addCleanup(server.cleanup)
        here = TempRepo(init=False)
        self.addCleanup(here.cleanup)
        here.git("clone", "-q", str(server.path), "copy")
        server.commit("b.txt", "two", "second")
        alone = TempRepo(commits=[("a.txt", "one", "first")])
        self.addCleanup(alone.cleanup)
        self.add_project("Shared", here.path / "copy")
        self.add_project("Alone", alone.path)
        self.add_project("No Git")
        self.act(
            all_projects.news,
            assert_on_screen("Shared"),
            assert_on_screen("↓1"),
            assert_on_screen("its branch is not on GitHub"),
            esc(),
        )

    def test_the_space_of_every_project(self):
        cache = self.folder / "__pycache__"
        cache.mkdir()
        (cache / "a.pyc").write_bytes(b"0" * 5000)
        self.add_project("Big")
        self.act(
            all_projects.space,
            assert_on_screen("5.0 KB"),
            on_text("Big"),
            assert_on_screen("__pycache__"),
            enter(),
            wait_for("you freed 5.0 KB"),
            enter(),
        )
        self.assertFalse(cache.exists())
        self.assertIsNone(P.current)

    def test_whether_there_is_a_newer_version(self):
        for last, said in (("99.0.0", "99.0.0 is out"), (__version__, "You have the last version"), ("", "could not")):
            with mock.patch.object(report, "newest", return_value=last):
                session = self.install(assert_on_screen(said), esc())
                report.look_for_version()
                self.assertIn(said, session.take_notice() or self.terminal.screen.text())
        lines = ["1\trefs/tags/v2.9.0", "2\trefs/tags/v2.10.0", "3\trefs/tags/other"]
        with mock.patch.object(report, "run", return_value=mock.Mock(lines=lines)):
            self.assertEqual(report.newest(), "2.10.0")

    def test_what_is_copied_to_tell_a_problem_does_not_say_who_one_is(self):
        home = os.path.expanduser("~")
        path = store.data_folder() / "last_error.txt"
        path.write_text(f'Orbit {__version__}\nFile "{os.path.join(home, "x.py")}"\nValueError: bad', encoding="utf-8")
        self.act(
            report.tell_a_problem, assert_on_screen("ValueError: bad"), on_text("Copy"), on_text("Delete the"), esc()
        )
        self.assertIn("ValueError: bad", self.clipboard.content)
        self.assertNotIn(home, self.clipboard.content)
        self.assertFalse(path.exists())

    def test_the_error_of_another_version_is_forgotten(self):
        path = store.data_folder() / "last_error.txt"
        for version, stays in ((__version__, True), ("1.0.0", False)):
            path.write_text(f"Orbit {version}\nwhat happened", encoding="utf-8")
            report.forget_old_error()
            self.assertEqual(path.exists(), stays)


class TwoTests(ProgramTestCase):
    """Two Orbits with the same data."""

    def another(self):
        """One that is open in another terminal."""
        with mock.patch.object(instances.os, "getpid", return_value=1234567):
            other = instances.Instance()
        self.addCleanup(other.leave)
        return other

    def test_it_says_that_there_is_another_one_and_can_close_it(self):
        other = self.another()
        self.run_program(assert_on_screen("Orbit is already open"), on_text("Use both"), on_text("Exit"))
        self.assertFalse(other.was_asked_to_close())
        other.asked_at = 0.0
        self.run_program(on_text("Close the other one"), on_text("Exit"))
        self.assertTrue(other.was_asked_to_close())

    def test_one_that_was_closed_badly_is_not_open(self):
        folder = store.data_folder() / "open"
        folder.mkdir()
        (folder / "42.lock").touch()
        self.run_program(assert_on_screen("Welcome"), on_text("Exit"))
        self.assertEqual(list(folder.iterdir()), [])

    def test_the_one_that_is_asked_to_closes_as_with_exit(self):
        with mock.patch.object(instances.Instance, "was_asked_to_close", side_effect=[False, True]):
            self.run_program(key("down"))
        self.assertEqual(self.terminal.log, ["start", "stop"])

    def test_the_settings_of_the_other_one_are_not_undone(self):
        preferences.set("theme", "ocean")
        path = preferences.path()
        path.write_text(path.read_text(encoding="utf-8").replace("ocean", "ember"), encoding="utf-8")
        preferences.set("hints", False)
        self.assertIn("ember", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
