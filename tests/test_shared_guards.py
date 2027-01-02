"""The shared guards catch the trap they were written for, in a temporary tree.

A guard nobody has seen fail is a number, not a guard. Each of these is shown failing on the
defect it exists for, planted outside this repository so the run cannot race the sweep that
is checking this repository at the same time.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from temp_root import mkcase  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGED = os.path.join(ROOT, "scripts", "check_staged.py")
SVG = os.path.join(ROOT, "scripts", "check_svg_claims.py")
BUILD_OUTPUT = os.path.join(ROOT, "scripts", "check_tracked_build_output.py")
PAGE_COMPLETE = os.path.join(ROOT, "scripts", "check_page_complete.py")
INDEX_VS_HEAD = os.path.join(ROOT, "scripts", "check_index_matches_head.py")
REMOTE_AHEAD = os.path.join(ROOT, "scripts", "check_remote_ahead.py")


def run(*args, cwd=None):
    return subprocess.run([sys.executable] + list(args), capture_output=True, text=True,
                          cwd=cwd or ROOT)


class TestCheckStaged(unittest.TestCase):
    def setUp(self):
        self.tmp = mkcase()
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        git = lambda *a: subprocess.run(["git", "-C", self.repo] + list(a),
                                        capture_output=True, text=True)
        git("init", "-q")
        git("config", "user.email", "test@example.invalid")
        git("config", "user.name", "test")
        self.path = os.path.join(self.repo, "note.txt")
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("aaaa\n")
        git("add", "note.txt")
        git("commit", "-qm", "first")

    def test_a_same_size_edit_that_git_add_skipped_is_caught(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("bbbb\n")
        # Make the stat cache lie the way a restored sandbox does: same size, older mtime.
        os.utime(self.path, (0, 0))
        result = run(STAGED, "--intends-all", "--root", self.repo)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("not staged", result.stdout + result.stderr)

    def test_a_staged_deletion_passes_and_is_named(self):
        os.remove(os.path.join(self.repo, "note.txt"))
        subprocess.run(["git", "-C", self.repo, "rm", "-q", "note.txt"], check=True)
        result = run(STAGED, "--intends-all", "--root", self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("1 staged deletion(s)", result.stdout)

    def test_a_content_edit_behind_a_staged_chmod_is_still_caught(self):
        # A chmod keeps the blob identical, so a path can appear in the staged diff for its mode
        # alone while its content edit is unstaged. Asking the diff would call that staged.
        subprocess.run(["git", "-C", self.repo, "config", "core.fileMode", "true"], check=True)
        os.chmod(self.path, 0o755)
        subprocess.run(["git", "-C", self.repo, "add", "note.txt"], check=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("bbbb\n")
        os.utime(self.path, (0, 0))
        result = run(STAGED, "--intends-all", "--root", self.repo)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("not staged", result.stdout + result.stderr)

    def test_a_clean_tree_with_nothing_named_passes_and_says_so(self):
        result = run(STAGED, "--intends-all", "--root", self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("nothing staged, nothing to check", result.stdout)

    def test_an_untracked_file_is_still_a_failure_when_all_is_intended(self):
        with open(os.path.join(self.repo, "newfile.py"), "w", encoding="utf-8") as fh:
            fh.write("x = 1\n")
        result = run(STAGED, "--intends-all", "--root", self.repo)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("newfile.py", result.stdout + result.stderr)

    def test_a_staged_edit_passes(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("bbbb\n")
        subprocess.run(["git", "-C", self.repo, "add", "note.txt"], check=True)
        result = run(STAGED, "--intends-all", "--root", self.repo)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class TestCheckSvgClaims(unittest.TestCase):
    def test_a_claim_the_picture_does_not_draw_is_stale(self):
        tmp = mkcase()
        os.makedirs(os.path.join(tmp, "docs", "img"))
        os.makedirs(os.path.join(tmp, "results"))
        with open(os.path.join(tmp, "results", "figures.json"), "w", encoding="utf-8") as fh:
            json.dump({"figures": [{"name": "Findings", "value": "6", "file": "x.json"}]}, fh)
        with open(os.path.join(tmp, "docs", "img", "a.svg"), "w", encoding="utf-8") as fh:
            fh.write("<svg><text>6</text></svg>")
        with open(os.path.join(tmp, "docs", "svg-claims.json"), "w", encoding="utf-8") as fh:
            json.dump({"docs/img/a.svg": ["Findings"]}, fh)
        # The guard reads the figures a repository publishes at origin/main, so the temporary
        # tree has to have one: the same tree, committed and pinned, is what a real checkout has.
        for args in (("init", "-q"), ("config", "user.email", "t@example.invalid"),
                     ("config", "user.name", "t"), ("add", "-A"), ("commit", "-qm", "one")):
            subprocess.run(["git", "-C", tmp] + list(args), check=True, capture_output=True)
        subprocess.run(["git", "-C", tmp, "update-ref", "refs/remotes/origin/main", "HEAD"],
                       check=True, capture_output=True)
        passing = run(SVG, "--repo", tmp)
        self.assertEqual(passing.returncode, 0, passing.stdout + passing.stderr)
        with open(os.path.join(tmp, "docs", "img", "a.svg"), "w", encoding="utf-8") as fh:
            fh.write("<svg><text>7</text></svg>")
        # The guard reads the picture a repository publishes, not an uncommitted edit of it.
        for args in (("add", "-A"), ("commit", "-qm", "two"),
                     ("update-ref", "refs/remotes/origin/main", "HEAD")):
            subprocess.run(["git", "-C", tmp] + list(args), check=True, capture_output=True)
        failing = run(SVG, "--repo", tmp)
        self.assertNotEqual(failing.returncode, 0, failing.stdout + failing.stderr)
        self.assertIn("STALE", failing.stdout + failing.stderr)


class TestCheckTrackedBuildOutput(unittest.TestCase):
    """The guard reads a path list, so the trap is planted in a list and not in this repository."""

    def path_list(self, lines):
        handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        handle.write("\n".join(lines) + "\n")
        handle.close()
        self.addCleanup(os.remove, handle.name)
        return handle.name

    def test_a_tracked_build_copy_is_caught(self):
        result = run(BUILD_OUTPUT, "--paths",
                     self.path_list(["keyhawk/cli.py", "build/lib/keyhawk/cli.py"]))
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("TRACKED OUTPUT build/lib/keyhawk/cli.py", result.stderr)

    def test_an_install_artefact_is_caught(self):
        result = run(BUILD_OUTPUT, "--paths", self.path_list(["keyhawk.egg-info/PKG-INFO"]))
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("TRACKED OUTPUT", result.stderr)

    def test_a_clean_list_passes_and_says_what_it_read(self):
        result = run(BUILD_OUTPUT, "--paths",
                     self.path_list(["keyhawk/cli.py", "docs/index.html"]))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("2 tracked file(s) examined", result.stdout)

    def test_an_empty_list_fails_rather_than_passing(self):
        # A guard that read nothing and passed is the failure this whole file is about.
        result = run(BUILD_OUTPUT, "--paths", self.path_list([]))
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("EXAMINED NOTHING", result.stderr)


class TestCheckPageComplete(unittest.TestCase):
    """A truncated page and a non-atomic writer, planted in a temporary tree."""

    def tree(self, page, writer):
        tmp = mkcase()
        for folder in ("docs", "scripts", "results"):
            os.makedirs(os.path.join(tmp, folder))
        with open(os.path.join(tmp, "docs", "index.html"), "w", encoding="utf-8") as fh:
            fh.write(page)
        with open(os.path.join(tmp, "README.md"), "w", encoding="utf-8") as fh:
            fh.write("# keyhawk\n" + "x" * 600 + "\n")
        with open(os.path.join(tmp, "results", "figures.json"), "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"figures": [{"name": "a"}]}))
        with open(os.path.join(tmp, "scripts", "render_figures.py"), "w", encoding="utf-8") as fh:
            fh.write(writer)
        return tmp

    def test_a_page_written_as_a_prefix_is_caught(self):
        # 600 bytes of header and no </html>: the shape that still looks like a page.
        tmp = self.tree("<html><body>" + "x" * 600, "atomic_io.write_text(p, t)\n")
        result = run(PAGE_COMPLETE, "--root", tmp)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("docs/index.html does not end with </html>", result.stderr)

    def test_a_writer_added_to_the_tree_is_caught_without_being_listed(self):
        # The scan is derived, so a file nobody added to WRITERS still has to use atomic_io.
        tmp = self.tree("<html><body>" + "x" * 600 + "</html>\n", "atomic_io.write_text(p, t)\n")
        with open(os.path.join(tmp, "scripts", "render_tomorrow.py"), "w", encoding="utf-8") as fh:
            fh.write('with open("docs/index.html", "w", encoding="utf-8") as fh:\n    fh.write("x")\n')
        result = run(PAGE_COMPLETE, "--root", tmp)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("scripts/render_tomorrow.py has 1 write-mode open(s)", result.stderr)

    def test_a_writer_that_does_not_use_atomic_io_is_caught(self):
        tmp = self.tree("<html><body>" + "x" * 600 + "</html>\n",
                        'open(p, "w", encoding="utf-8").write(t)\n')
        result = run(PAGE_COMPLETE, "--root", tmp)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("scripts/render_figures.py writes a tracked file without atomic_io.write_text",
                      result.stderr)


class TestCheckIndexMatchesHead(unittest.TestCase):
    """The third side of the triangle: a file staged and then left out of the commit."""

    def repo(self):
        tmp = mkcase()
        def git(*args):
            subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@e.invalid"]
                           + list(args), check=True, capture_output=True, text=True)
        git("init", "-q")
        for name in ("a.txt", "b.txt"):
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                fh.write(name + "\n")
        git("add", "a.txt", "b.txt")
        git("commit", "-qm", "both")
        return tmp, git

    def test_a_staged_file_left_out_of_the_commit_is_caught(self):
        tmp, git = self.repo()
        for name in ("a.txt", "b.txt"):
            with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
                fh.write(name + " changed\n")
        git("add", "a.txt", "b.txt")
        git("commit", "-q", "-o", "a.txt", "-m", "a only")
        result = run(INDEX_VS_HEAD, "--repo", tmp, "--no-canary")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("b.txt", result.stderr)

    def test_a_commit_that_carried_the_index_passes_and_counts(self):
        tmp, _git = self.repo()
        result = run(INDEX_VS_HEAD, "--repo", tmp, "--no-canary")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("2 path(s) compared", result.stdout)


class TestCheckRemoteAhead(unittest.TestCase):
    """A clone with one commit the remote does not have: named, and failed only when asserted."""

    def clone_with_an_unpushed_commit(self):
        tmp = mkcase()
        bare = os.path.join(tmp, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
        clone = os.path.join(tmp, "clone")
        # Clone rather than add a remote: the guard reads origin, and a clone has one.
        subprocess.run(["git", "clone", "-q", bare, clone], check=True)
        def git(*args):
            subprocess.run(["git", "-C", clone, "-c", "user.name=t", "-c", "user.email=t@e.invalid"]
                           + list(args), check=True, capture_output=True, text=True)
        with open(os.path.join(clone, "a.txt"), "w", encoding="utf-8") as fh:
            fh.write("a\n")
        git("add", "a.txt")
        git("commit", "-qm", "first")
        git("push", "-q", "-u", "origin", "HEAD:main")
        with open(os.path.join(clone, "a.txt"), "a", encoding="utf-8") as fh:
            fh.write("b\n")
        git("commit", "-qam", "unpushed change")
        return clone

    def test_an_unpushed_commit_is_named_and_does_not_fail_on_its_own(self):
        result = run(REMOTE_AHEAD, "--repo", self.clone_with_an_unpushed_commit())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("NOT ON THE REMOTE", result.stdout)
        self.assertIn("unpushed change", result.stdout)

    def test_a_clone_that_is_behind_prints_it_and_stays_green(self):
        # Every lane in this fleet sits behind a moving main; red for that is noise.
        tmp = mkcase()
        bare = os.path.join(tmp, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
        first = os.path.join(tmp, "first")
        subprocess.run(["git", "clone", "-q", bare, first], check=True)
        def git(repo, *args):
            subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@e.invalid"]
                           + list(args), check=True, capture_output=True, text=True)
        with open(os.path.join(first, "a.txt"), "w", encoding="utf-8") as fh:
            fh.write("a\n")
        git(first, "add", "a.txt")
        git(first, "commit", "-qm", "first")
        git(first, "push", "-q", "-u", "origin", "HEAD:main")
        # The bare repository's HEAD still names master, so a clone of it lands detached; point it
        # at the branch that was pushed, which is what a real remote does.
        subprocess.run(["git", "-C", bare, "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
        behind = os.path.join(tmp, "behind")
        subprocess.run(["git", "clone", "-q", bare, behind], check=True)
        with open(os.path.join(first, "a.txt"), "a", encoding="utf-8") as fh:
            fh.write("b\n")
        git(first, "commit", "-qam", "moved on")
        git(first, "push", "-q", "origin", "HEAD:main")
        # A clone only knows it is behind after a fetch; that is what the guard compares against.
        git(behind, "fetch", "-q", "origin")
        result = run(REMOTE_AHEAD, "--repo", behind)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("BEHIND", result.stdout)
        claimed = run(REMOTE_AHEAD, "--repo", behind, "--require-current")
        self.assertNotEqual(claimed.returncode, 0, claimed.stdout + claimed.stderr)
        self.assertIn("--require-current", claimed.stderr)

    def test_a_diverged_clone_fails(self):
        tmp = mkcase()
        bare = os.path.join(tmp, "origin.git")
        subprocess.run(["git", "init", "-q", "--bare", bare], check=True)
        a = os.path.join(tmp, "a")
        subprocess.run(["git", "clone", "-q", bare, a], check=True)
        def git(repo, *args):
            subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@e.invalid"]
                           + list(args), check=True, capture_output=True, text=True)
        with open(os.path.join(a, "a.txt"), "w", encoding="utf-8") as fh:
            fh.write("a\n")
        git(a, "add", "a.txt")
        git(a, "commit", "-qm", "first")
        git(a, "push", "-q", "-u", "origin", "HEAD:main")
        subprocess.run(["git", "-C", bare, "symbolic-ref", "HEAD", "refs/heads/main"], check=True)
        b = os.path.join(tmp, "b")
        subprocess.run(["git", "clone", "-q", bare, b], check=True)
        with open(os.path.join(a, "a.txt"), "a", encoding="utf-8") as fh:
            fh.write("theirs\n")
        git(a, "commit", "-qam", "their work")
        git(a, "push", "-q", "origin", "HEAD:main")
        with open(os.path.join(b, "b.txt"), "w", encoding="utf-8") as fh:
            fh.write("mine\n")
        git(b, "add", "b.txt")
        git(b, "commit", "-qm", "my work")
        git(b, "fetch", "-q", "origin")
        result = run(REMOTE_AHEAD, "--repo", b)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("diverged", result.stderr)

    def test_require_pushed_fails_and_says_the_claim_failed(self):
        result = run(REMOTE_AHEAD, "--repo", self.clone_with_an_unpushed_commit(), "--require-pushed")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("The claim is what failed here, not the code", result.stderr)


if __name__ == "__main__":
    unittest.main()
