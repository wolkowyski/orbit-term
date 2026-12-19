"""The Git menu, on temporary repositories that are created and deleted by the tests."""
import unittest
import zipfile

from support import (GIT, TempRepo, UITestCase, char, enter, esc, text, on_text, assert_on_screen, ctrl)
from menu.core import project as P
from menu.core import store
from menu.git import branches, changes, history, rename, repo, versions
from menu.git import menu as git_menu
from menu.ui.text import strip_ansi


@unittest.skipIf(GIT is None, "Git is not installed")
class GitTestCase(UITestCase):
    def setUp(self):
        super().setUp()
        self.repo = TempRepo(commits=[("a.txt", "uno\n", "primero")])
        self.addCleanup(self.repo.cleanup)
        data = store.new_project("Prueba", self.repo.path)
        P.projects = [data]
        P.activate(data)
        self.addCleanup(P.deactivate)

    def act(self, function, *script, **size):
        """Runs a Git action with scripted keys and clicks; returns everything it said, without colors."""
        session = self.install(*script, **size)
        function()
        return "\n".join(strip_ansi(line.text) for line in session.transcript.lines)

    def log(self):
        return self.repo.git("log", "--format=%s").splitlines()


class CommitAndVersionTests(GitTestCase):
    def test_commit_with_message(self):
        self.repo.write("a.txt", "dos\n")
        said = self.act(versions.make_commit, assert_on_screen("a.txt"), *text("segundo"), enter())
        self.assertEqual(self.log()[0], "segundo")
        self.assertIn("1 archivo(s) cambiado(s)", said)

    def test_commit_without_changes(self):
        self.assertIn("No hay cambios que guardar.", self.act(versions.make_commit))

    def test_commit_cancelled(self):
        self.repo.write("a.txt", "dos\n")
        self.assertIn("Cancelado.", self.act(versions.make_commit, esc()))
        self.assertEqual(self.log(), ["primero"])

    def test_tag_version_and_duplicate(self):
        self.act(versions.tag_version, *text("1.0.0"), enter())
        self.assertEqual(self.repo.git("tag"), "1.0.0")
        said = self.act(versions.tag_version, *text("1.0.0"), enter(), assert_on_screen("Ya existe una etiqueta"),
                        enter())
        self.assertNotIn("marcada", said)

    def test_zip_contains_only_the_last_commit_and_leaves_out_excluded(self):
        releases = TempRepo(init=False)
        self.addCleanup(releases.cleanup)
        P.current.set("releases", str(releases.path))
        P.current.set("excluidos" if False else "excluded", ["secreto.txt"])
        self.repo.commit("secreto.txt", "x", "con secreto")
        self.repo.write("sin_guardar.txt", "y")
        said = self.act(versions.create_zip, char("s"), *text("0.2.1-dev"), enter(), on_text("Salir"))
        archive = releases.path / "Prueba 0.2.1-dev.zip"
        self.assertTrue(archive.exists(), said)
        names = zipfile.ZipFile(archive).namelist()
        self.assertIn("Prueba/a.txt", names)
        self.assertNotIn("Prueba/secreto.txt", names)
        self.assertNotIn("Prueba/sin_guardar.txt", names)

    def test_zip_asks_for_the_releases_folder_and_can_keep_it(self):
        releases = TempRepo(init=False)
        self.addCleanup(releases.cleanup)
        self.act(versions.create_zip, ctrl("a"), *text(str(releases.path)), on_text("Establecer como carpeta"),
                 *text("1.0.0"), enter(), on_text("Salir"))
        self.assertEqual(P.current.releases, str(releases.path))
        self.assertTrue((releases.path / "Prueba 1.0.0.zip").exists())

    def test_initialize_creates_repository_and_first_commit(self):
        fresh = TempRepo(init=False)
        self.addCleanup(fresh.cleanup)
        fresh.write("main.py", "print('hola')\n")
        P.current.data["carpeta"] = str(fresh.path)
        said = self.act(versions.initialize, char("s"), enter())
        self.assertIn("Primer commit creado: Versión inicial", said)
        self.assertEqual(fresh.git("log", "--format=%s"), "Versión inicial")
        self.assertEqual(fresh.git("branch", "--show-current"), "main")

    def test_initialize_no_does_nothing(self):
        fresh = TempRepo(init=False)
        self.addCleanup(fresh.cleanup)
        P.current.data["carpeta"] = str(fresh.path)
        self.assertIsNone(self.install(char("n")) and versions.initialize())
        self.assertFalse((fresh.path / ".git").exists())


class ChangesTests(GitTestCase):
    def test_status_and_diff_views(self):
        self.repo.write("a.txt", "cambio\n")
        self.repo.write("nuevo.txt", "n")
        said = self.act(changes.show_status, assert_on_screen("?? nuevo.txt"), esc())
        self.assertIn("M a.txt", said.replace(" M", "M"))
        said = self.act(changes.show_diff, assert_on_screen("a.txt"), esc())
        self.assertIn("nuevo.txt", said)

    def test_discard_restores_changed_and_deletes_new(self):
        self.repo.write("a.txt", "cambio\n")
        self.repo.write("nuevo.txt", "n")
        said = self.act(changes.discard_changes, *text("SI"), enter(), *text("SI"), enter())
        self.assertEqual((self.repo.path / "a.txt").read_text(), "uno\n")
        self.assertFalse((self.repo.path / "nuevo.txt").exists())
        self.assertIn("Cambios deshechos.", said)

    def test_discard_can_be_refused(self):
        self.repo.write("a.txt", "cambio\n")
        said = self.act(changes.discard_changes, esc())
        self.assertIn("No se deshizo ningún cambio.", said)
        self.assertEqual((self.repo.path / "a.txt").read_text(), "cambio\n")


class HistoryTests(GitTestCase):
    def setUp(self):
        super().setUp()
        self.second = self.repo.commit("a.txt", "dos\n", "segundo")

    def test_history_view(self):
        said = self.act(history.show_history, assert_on_screen("segundo"), esc())
        self.assertIn("primero", said)

    def test_show_commit(self):
        said = self.act(history.show_commit, assert_on_screen("(el 1 es el más reciente)"), char("2"), enter(),
                        assert_on_screen("primero"), esc())
        self.assertIn("a.txt", said)

    def test_revert_to_commit_keeps_history(self):
        said = self.act(history.revert_to_commit, char("2"), enter(), esc(), char("s"))
        self.assertEqual((self.repo.path / "a.txt").read_text(), "uno\n")
        self.assertEqual(len(self.log()), 3)
        self.assertIn("Volver al estado de", self.log()[0])
        self.assertIn("Listo. Para regresar", said)

    def test_delete_last_commits_and_recover_them(self):
        self.act(history.delete_last_commits, char("2"), enter(), esc(), *text("BORRAR"), enter())
        self.assertEqual(self.log(), ["primero"])
        said = self.act(history.recover_commits, assert_on_screen("segundo"), char("1"), enter(), char("1"), enter(),
                        *text("rescate"), enter())
        self.assertIn("Se creó la rama 'rescate'", said)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "rescate"), "segundo")


class RenameTests(GitTestCase):
    def test_rename_last_commit(self):
        self.act(rename.rename_commit, char("1"), enter(), char("1"), enter(), *text("PRIMERO"), enter(), char("s"))
        self.assertEqual(self.log(), ["PRIMERO"])

    def test_rename_old_commit_moves_tags_and_can_be_undone(self):
        first = self.repo.git("rev-parse", "HEAD")
        self.repo.git("tag", "v0.1.0")
        self.repo.commit("a.txt", "dos\n", "segundo")
        said = self.act(rename.rename_commit, char("1"), enter(), char("2"), enter(), *text("uno nuevo"), enter(),
                        *text("RENOMBRAR"), enter())
        self.assertEqual(self.log(), ["segundo", "uno nuevo"])
        self.assertIn("Etiquetas y ramas movidas: v0.1.0", said)
        self.assertEqual(self.repo.git("log", "-1", "--format=%s", "v0.1.0"), "uno nuevo")
        self.act(rename.rename_commit, char("2"), enter(), char("1"), enter(), *text("DESHACER"), enter())
        self.assertEqual(self.log(), ["segundo", "primero"])
        self.assertEqual(self.repo.git("rev-parse", "v0.1.0"), first)


class BranchTests(GitTestCase):
    def test_create_switch_merge_and_delete(self):
        self.act(branches.create_branch, *text("feature"), enter())
        self.assertEqual(repo.current_branch(), "feature")
        self.repo.commit("b.txt", "b", "rama b")
        self.act(branches.switch_branch, char("1"), enter())
        self.assertEqual(repo.current_branch(), "main")
        said = self.act(branches.merge_branch, char("1"), enter(), assert_on_screen("rama b"), char("s"))
        self.assertTrue((self.repo.path / "b.txt").exists())
        self.assertIn("ahora incluye lo de 'feature'", said)
        said = self.act(branches.delete_branch, char("1"), enter())
        self.assertNotIn("feature", repo.list_branches())
        self.assertIn("no se perdió nada", said)

    def test_invalid_branch_name(self):
        said = self.act(branches.create_branch, *text("con espacio"), enter(), assert_on_screen("Nombre no válido"),
                        enter())
        self.assertEqual(repo.current_branch(), "main")
        self.assertEqual(said.strip(), "")

    def test_merge_with_conflict_keeping_the_incoming_version(self):
        self.repo.git("switch", "-q", "-c", "otra")
        self.repo.commit("a.txt", "de otra\n", "otra cambia a")
        self.repo.git("switch", "-q", "main")
        self.repo.commit("a.txt", "de main\n", "main cambia a")
        said = self.act(branches.merge_branch, char("1"), enter(), char("s"), assert_on_screen("¿qué versión?"),
                        char("2"), enter())
        self.assertEqual((self.repo.path / "a.txt").read_text(), "de otra\n")
        self.assertIn("se queda la versión de 'otra'", said)

    def test_delete_unmerged_branch_asks_for_confirmation(self):
        self.repo.git("switch", "-q", "-c", "suelta")
        self.repo.commit("c.txt", "c", "solo en suelta")
        self.repo.git("switch", "-q", "main")
        self.act(branches.delete_branch, char("1"), enter(), assert_on_screen("solo en suelta"), *text("BORRAR"),
                 enter())
        self.assertNotIn("suelta", repo.list_branches())

    def test_delete_repository(self):
        self.act(branches.delete_repository, *text("BORRAR"), enter())
        self.assertFalse((self.repo.path / ".git").exists())
        self.assertTrue((self.repo.path / "a.txt").exists())


class GitMenuTests(GitTestCase):
    def test_menu_runs_an_option_pauses_and_goes_back(self):
        self.repo.write("a.txt", "x")
        script = [assert_on_screen("Menú de Git"), assert_on_screen("rama actual: main"), char("4"), enter(),
                  esc(), char("0"), enter()]
        self.act(git_menu.git_menu, *script)

    def test_menu_search_finds_an_option(self):
        script = [*text("historial"), enter(), assert_on_screen("primero"), esc(), esc(), esc()]
        self.act(git_menu.git_menu, *script)

    def test_option_numbers_did_not_change(self):
        numbers = {e.key: e.label for e in git_menu.entries() if e.selectable}
        self.assertEqual(numbers["1"], "Hacer commit")
        self.assertEqual(numbers["6"], "Deshacer cambios sin guardar")
        self.assertEqual(numbers["11"], "Recuperar commits borrados (plazo limitado)")
        self.assertEqual(numbers["15"], "Cambiar de rama")
        self.assertEqual(numbers["17"], "Borrar una rama")

    def test_menu_leaves_when_the_repository_is_deleted(self):
        script = [char("1"), char("8"), enter(), *text("BORRAR"), enter(), enter(), enter()]
        said = self.act(git_menu.git_menu, *script)
        self.assertIn("Ya no hay repositorio", said)

    def test_folder_with_spaces(self):
        self.assertIn(" ", str(self.repo.path))
        self.assertTrue(repo.has_commits())
