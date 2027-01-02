import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from keyhawk import prove as prove_mod
from keyhawk.engine import dedupe, scan_tree, sort_findings
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from temp_root import mkcase  # noqa: E402

AWS_ID = "AKIA" + "QYLPMN5HHHFPZAM2"


def git(repo, *args):
    subprocess.run(["git", "-C", repo] + list(args), check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class ProveTests(unittest.TestCase):
    """Deleting a secret and removing a secret are different operations.

    A baseline that suppresses a finding, or a commit that deletes the file,
    leaves the value in the object database. This is the check that tells the two
    apart, so it is tested on the removal methods people actually use.
    """

    def setUp(self):
        self.tmp = mkcase()
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.email", "t@example.invalid")
        git(self.repo, "config", "user.name", "t")
        with open(os.path.join(self.repo, "app.py"), "w", encoding="utf-8") as fh:
            fh.write("print(1)\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "app")
        with open(os.path.join(self.repo, ".env"), "w", encoding="utf-8") as fh:
            fh.write("AWS_ACCESS_KEY_ID=%s\n" % AWS_ID)
        git(self.repo, "add", ".env")
        git(self.repo, "commit", "-qm", "config")
        findings, _coverage = scan_tree(self.repo)
        self.report = {"findings": [f.to_dict(False) for f in sort_findings(dedupe(findings))]}

    def verdicts(self):
        result = prove_mod.prove(self.repo, self.report)
        return [r for r in result["results"] if r["rule_id"] != "env-file"]

    def test_a_report_carries_a_hash_and_not_only_a_redacted_value(self):
        self.assertTrue(all("value_hash" in f for f in self.report["findings"]))
        self.assertTrue(all("..." in f["secret"] for f in self.report["findings"] if f["line"]))

    def test_a_value_still_in_head_is_present(self):
        self.assertEqual({r["verdict"] for r in self.verdicts()}, {"present"})

    def test_deleting_the_file_leaves_it_in_history(self):
        os.unlink(os.path.join(self.repo, ".env"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "remove")
        self.assertEqual({r["verdict"] for r in self.verdicts()}, {"in history"})

    def test_amending_leaves_it_dangling(self):
        git(self.repo, "rm", "-q", ".env")
        git(self.repo, "commit", "-q", "--amend", "--no-edit", "--allow-empty")
        self.assertEqual({r["verdict"] for r in self.verdicts()}, {"dangling"})

    def test_pruning_actually_removes_it(self):
        git(self.repo, "rm", "-q", ".env")
        git(self.repo, "commit", "-q", "--amend", "--no-edit", "--allow-empty")
        git(self.repo, "reflog", "expire", "--expire=now", "--all")
        git(self.repo, "gc", "-q", "--prune=now")
        self.assertEqual({r["verdict"] for r in self.verdicts()}, {"gone"})

    def test_a_report_without_hashes_checks_nothing(self):
        result = prove_mod.prove(self.repo, {"findings": [{"rule_id": "x", "path": "a", "line": 1}]})
        self.assertEqual(result["summary"]["checked"], 0)

    def test_the_cli_exits_non_zero_while_a_credential_is_recoverable(self):
        os.unlink(os.path.join(self.repo, ".env"))
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "remove")
        report_path = os.path.join(self.tmp, "report.json")
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(self.report, fh)
        proc = subprocess.run([sys.executable, "-m", "keyhawk", "prove", "--repo", self.repo,
                               "--report", report_path], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("in reachable history", proc.stdout)

    def test_the_cli_exits_zero_once_it_is_really_gone(self):
        git(self.repo, "rm", "-q", ".env")
        git(self.repo, "commit", "-q", "--amend", "--no-edit", "--allow-empty")
        git(self.repo, "reflog", "expire", "--expire=now", "--all")
        git(self.repo, "gc", "-q", "--prune=now")
        report_path = os.path.join(self.tmp, "report.json")
        with open(report_path, "w", encoding="utf-8") as fh:
            json.dump(self.report, fh)
        proc = subprocess.run([sys.executable, "-m", "keyhawk", "prove", "--repo", self.repo,
                               "--report", report_path], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("gone", proc.stdout)


if __name__ == "__main__":
    unittest.main()
