"""Regression checks for the evidence boundary, runnable with unittest."""
import json
import tempfile
import unittest
from pathlib import Path

from evidence_table import Report, Unavailable, junit, layout, lockstep, mutations, render, reproduce


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.sha = "a" * 40
        self.run = dict(id=10, created_at="2026-12-09T00:00:00Z", html_url="https://example.org/run/10",
                        repository={"full_name": "owner/project"}, head_sha="b" * 40,
                        path=".github/workflows/evidence.yaml", event="workflow_dispatch")
        self.write("run.json", self.run)
        self.receipt = dict(sha=self.sha, run_id=10, repository="owner/project", head_sha="b" * 40,
                            speed_gold="c" * 40, stranger_fixture="d" * 40)
        self.write("evidence-target/target.json", self.receipt)

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    def test_target_independent_of_dispatch_revision_but_bound_to_run(self):
        report = render(self.root, self.sha)
        self.assertFalse(report.complete)
        self.assertIn("UNAVAILABLE", "\n".join(report.lines))
        with self.assertRaisesRegex(Unavailable, "SHA differs"):
            render(self.root, self.run["head_sha"])
        self.write("evidence-target/target.json", dict(self.receipt, run_id=11))
        with self.assertRaisesRegex(Unavailable, "different workflow run"):
            render(self.root, self.sha)

    def test_physical_results_require_matching_jobs_and_commit(self):
        gds = dict(self.run, id=20, html_url="https://example.org/run/20",
                   path=".github/workflows/gds.yaml", head_sha=self.sha)
        jobs = [dict(name=name, conclusion="success", run_id=20, head_sha=self.sha)
                for name in ("gds", "precheck", "gl_test")]
        self.write("gds.json", gds)
        self.write("gds-jobs.json", jobs)
        report = Report(self.sha)
        layout(report, self.root, self.run)
        self.assertTrue(report.complete)
        self.assertIn(gds["html_url"], report.lines[-1])

        for key, value in [("head_sha", "c" * 40), ("path", ".github/workflows/gds-quick.yaml")]:
            self.write("gds.json", dict(gds, **{key: value}))
            report = Report(self.sha)
            layout(report, self.root, self.run)
            self.assertFalse(report.complete)
            self.assertNotIn(gds["html_url"], "\n".join(report.lines))
        self.write("gds.json", gds)
        self.write("gds-jobs.json", jobs[:-1])
        report = Report(self.sha)
        layout(report, self.root, self.run)
        self.assertIn("UNAVAILABLE", report.lines[-1])

    def test_partial_lockstep_and_filtered_tests(self):
        base = self.root / f"lockstep-{self.sha}-0"
        base.mkdir()
        (base / "shard_0.txt").write_text("first=10\nseeds=2\ncycles=50\n")
        xml = base / "results_0.xml"
        xml.write_text('<testsuite><testcase name="test_lockstep_random" sim_time_ns="2020"/>'
                       '<testcase name="other"><skipped/></testcase></testsuite>')
        value, ok = lockstep(self.root, self.sha, shards=2)
        self.assertFalse(ok)
        self.assertIn("1/2 shards passed, 2 seeds, 100 random clocks, 101 clocks", value)
        xml.write_text('<testsuite><testcase name="test_lockstep_random"><skipped/></testcase></testsuite>')
        self.assertFalse(junit(xml)[1])
        self.assertIn("0/1 shards passed", lockstep(self.root, self.sha, shards=1)[0])

    def test_duplicate_mutants_cannot_complete_campaign(self):
        self.write("expected.json", {"matrix": 2})
        self.write("matrix.json", [{"id": 0}, {"id": 0}])
        with self.assertRaisesRegex(Unavailable, "duplicate IDs"):
            mutations(self.root, "matrix")

    def test_reproduce_summary_in_reproduce_py_format(self):
        """The summary.txt that tools/reproduce.py writes (its header and
        'Verification claims:' section) is read; a SKIP is not a pass."""
        text = ("Chronium reproduce (full)\n\n"
                "Check                     Result  Time    Reproduced here\n"
                "------------------------  ------  ------  ----\n"
                "Model, assembler and fw   PASS    1m 2s   900 passed\n"
                "Lockstep co-simulation    SKIP    0s      needs iverilog\n\n"
                "Verification claims:\n  REPRODUCED                      x\n\n"
                "Total time 1m 2s. No stage failed.\n")
        path = self.root / "summary.txt"
        path.write_text(text)
        value, ok = reproduce(path)
        self.assertFalse(ok)
        self.assertIn("1/2 stages passed", value)
        path.write_text(text.replace("SKIP    0s      needs iverilog", "PASS    9s      ok"))
        self.assertTrue(reproduce(path)[1])
        path.write_text(text.replace("Chronium", "PEMU"))
        with self.assertRaisesRegex(Unavailable, "summary missing"):
            reproduce(path)


if __name__ == "__main__":
    unittest.main()
