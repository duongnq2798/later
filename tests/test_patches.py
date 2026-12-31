"""Which patches tools/patches takes for a release, in a repository of the test's own."""

import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent.parent


@unittest.skipIf(os.name == "nt", "tools/patches is for Linux")
class Patches(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        # With a blank, as a folder's name may have one.
        self.root = pathlib.Path(folder.name) / "la ter"
        (self.root / "tools").mkdir(parents=True)
        (self.root / "patches").mkdir()
        shutil.copy2(HERE / "tools/patches", self.root / "tools/patches")
        self.tree = self.root / "tree"
        self.tree.mkdir()
        self.git("init", "-q", "-b", "main")
        self.release("0.1.17", "one\ntwo\nthree\n")
        self.git("checkout", "-q", "-b", "ours")
        self.commit("first", "a", "a\n")
        self.commit("second", "text", "one\ntwo\nthree\nours\n")
        self.patches("0.1.17", "patches")
        self.git("checkout", "-q", "main")
        # Around the second's line all is new, and the first is as it was.
        self.release("0.1.22", "1\n2\n3\n")
        self.git("checkout", "-q", "-b", "ours-22")
        self.commit("first", "a", "a\n")
        self.commit("second", "text", "1\n2\n3\nours\n")
        self.patches("0.1.22", "patches/0.1.22")
        (self.root / "patches/0.1.22/0001-first.patch").unlink()

    def git(self, *words):
        who = ("-c", "user.name=t", "-c", "user.email=t@localhost")
        done = subprocess.run(["git", "-C", self.tree, *who, *words], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def commit(self, name, file, text):
        (self.tree / file).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", name)

    def release(self, version, text):
        self.commit(version, "text", text)
        self.git("tag", "v" + version)

    def patches(self, version, folder):
        self.git("-c", "core.abbrev=40", "format-patch", "-q", "--zero-commit", "--no-signature", "--no-stat",
                 "--full-index", "--no-renames", "-o", self.root / folder, f"v{version}..HEAD")

    def tool(self, version, *words):
        return subprocess.run(["bash", self.root / "tools/patches", *words], capture_output=True, text=True,
                              env={**os.environ, "VIRTAX_VERSION": version})

    def names(self, version):
        done = self.tool(version, "list")
        self.assertEqual(done.returncode, 0, done.stderr)
        return [str(pathlib.Path(line).relative_to(self.root / "patches")) for line in done.stdout.splitlines()]

    def test_a_release_with_a_folder_takes_what_is_in_it_and_else_the_others(self):
        self.assertEqual(self.names("0.1.17"), ["0001-first.patch", "0002-second.patch"])
        self.assertEqual(self.names("0.1.21"), ["0001-first.patch", "0002-second.patch"])
        self.assertEqual(self.names("0.1.22"), ["0001-first.patch", "0.1.22/0002-second.patch"])

    def test_a_later_release_takes_the_newest_folder_before_it(self):
        self.assertEqual(self.names("0.1.23"), ["0001-first.patch", "0.1.22/0002-second.patch"])
        self.assertEqual(self.names("0.1.3"), ["0001-first.patch", "0002-second.patch"])
        (self.root / "patches/0.1.100").mkdir()
        (self.root / "patches/0.1.100/0001-first.patch").touch()
        self.assertEqual(self.names("0.1.99"), ["0001-first.patch", "0.1.22/0002-second.patch"])
        self.assertEqual(self.names("0.1.101"), ["0.1.100/0001-first.patch", "0.1.22/0002-second.patch"])

    def test_export_writes_what_is_checked_out_and_only_for_its_own_release(self):
        self.tree.rename(self.root / ".virtax")
        self.tree = self.root / ".virtax"
        self.git("checkout", "-q", "ours")
        self.assertEqual(self.tool("0.1.22", "export").returncode, 2)
        for version, branch, folder in (("0.1.17", "ours", "patches"), ("0.1.22", "ours-22", "patches/0.1.22")):
            with self.subTest(version):
                self.git("checkout", "-q", branch)
                files = {path: path.read_text() for path in (self.root / "patches").rglob("*.patch")}
                written = self.root / folder / "0002-second.patch"
                written.write_text("")
                done = self.tool(version, "export")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual({path: path.read_text() for path in (self.root / "patches").rglob("*.patch")}, files)

    def test_export_for_a_release_that_takes_another_ones_folder_changes_nothing(self):
        """Else its patches would stand in the place of those for the first releases."""
        self.git("checkout", "-q", "v0.1.22")
        self.git("commit", "-q", "--allow-empty", "-m", "0.1.23")
        self.git("tag", "v0.1.23")
        self.commit("first", "a", "a\n")
        self.commit("second", "text", "1\n2\n3\nours\n")
        self.tree.rename(self.root / ".virtax")
        files = {path: path.read_text() for path in (self.root / "patches").rglob("*.patch")}
        done = self.tool("0.1.23", "export")
        self.assertEqual((done.returncode, done.stdout), (2, ""), done.stderr)
        self.assertIn("takes patches of an earlier release's folder", done.stderr)
        self.assertEqual({path: path.read_text() for path in (self.root / "patches").rglob("*.patch")}, files)

    def test_each_release_is_patched_and_writes_the_same_again(self):
        for version, text in (("0.1.17", "one\ntwo\nthree\nours\n"), ("0.1.22", "1\n2\n3\nours\n")):
            with self.subTest(version):
                self.git("checkout", "-q", "v" + version)
                done = self.tool(version, "apply", self.tree)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual((self.tree / "text").read_text(), text)
                self.assertEqual((self.tree / "a").read_text(), "a\n")
                done = self.tool(version, "same", self.tree)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_patch_that_was_changed_or_left_out_is_not_the_same(self):
        for version, folder in (("0.1.17", "patches"), ("0.1.22", "patches/0.1.22")):
            with self.subTest(version):
                self.git("checkout", "-q", "v" + version)
                self.assertEqual(self.tool(version, "apply", self.tree).returncode, 0)
                changed = self.root / folder / "0002-second.patch"
                kept = changed.read_text()
                changed.write_text(kept.replace("+ours", "+theirs"))
                self.assertNotEqual(self.tool(version, "same", self.tree).returncode, 0)
                changed.write_text(kept)
        (self.root / "patches/0001-first.patch").unlink()
        self.git("checkout", "-q", "ours")
        self.assertNotEqual(self.tool("0.1.17", "same", self.tree).returncode, 0)

    def test_a_release_they_do_not_fit_is_said_by_its_own_code(self):
        shutil.rmtree(self.root / "patches/0.1.22")
        self.git("checkout", "-q", "v0.1.22")
        self.assertEqual(self.tool("0.1.22", "apply", self.tree).returncode, 3)


class Doubles(unittest.TestCase):
    # What is needed otherwise from a release on, and not only among other lines.
    OTHERWISE = {
        ("0.1.22", "0005"), ("0.1.25", "0004"), ("0.1.26", "0003"), ("0.1.26", "0006"), ("0.1.27", "0001"),
    }
    # What a pause has said since 0.1.22, which may not go unheard.
    HEARD = {
        "+use crate::vm::vcpu::{Buses, Gate, Processors};": "+use crate::vm::vcpu::{Buses, Gate, Paused, Processors};",
        "+    machine.processors.pause();": "+    assert_eq!(machine.processors.pause(), Paused::Whole);",
    }

    def test_what_differs_only_in_the_lines_around_it_goes_on_doing_so(self):
        """Else a mend of one of them would be missing in the others."""
        def changes(patch):
            lines = patch.read_text(encoding="utf-8").splitlines()
            return [line for line in lines if line[:1] in ("+", "-") and line[:4] not in ("+++ ", "--- ")]
        folders = sorted((HERE / "patches").glob("[0-9]*/"), key=lambda folder: [int(part) for part in folder.name.split(".")])
        otherwise = set()
        for first in sorted((HERE / "patches").glob("0*.patch")):
            before = changes(first)
            for patch in filter(pathlib.Path.exists, (folder / first.name for folder in folders)):
                at, now = (patch.parent.name, first.name[:4]), changes(patch)
                with self.subTest(at):
                    if at in self.OTHERWISE:
                        otherwise.add(at)
                        self.assertNotEqual(now, before)
                    else:
                        # In 0.1.27 one line of the third stands before others.
                        self.assertCountEqual(now, [self.HEARD.get(line, line) for line in before])
                before = now
        self.assertEqual(otherwise, self.OTHERWISE)


if __name__ == "__main__":
    unittest.main()
