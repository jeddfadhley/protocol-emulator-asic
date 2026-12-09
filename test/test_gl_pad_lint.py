"""Exercise the pad reset proof through the same Yosys/CLI path as CI."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


LINT = Path(__file__).resolve().parents[1] / "tools" / "gl_pad_lint.py"
DESIGN = """
module fixture(input clk, rst_n, strap, output uio_oe, uio_out, uo_out);
    reg stale, sampled, delayed;
    always @(negedge clk) stale <= ~stale;
    always @(posedge clk) begin
        sampled <= rst_n ? stale : strap;
        delayed <= sampled;
    end
    assign uo_out = delayed;
    assign uio_out = stale & ~clk;
    assign uio_oe = rst_n;
endmodule
"""


class PadResetTest(unittest.TestCase):
    def lint(self, design):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "src").mkdir()
            (project / "src" / "fixture.v").write_text(design)
            (project / "info.yaml").write_text(
                "project:\n  top_module: fixture\n  source_files: [fixture.v]\n")
            return subprocess.run([sys.executable, LINT, "--expect-a16"], cwd=project,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def test_two_clocks_and_masked_data(self):
        result = self.lint(DESIGN)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("uio_oe[0] is 0, masking stale", result.stdout)

    def test_unreset_driven_bit(self):
        result = self.lint(DESIGN.replace("uio_oe = rst_n", "uio_oe = 1'b1"))
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("FAIL — Output reset** (1 unexpected", result.stdout)
        self.assertIn("uio[0] (OE & data)", result.stdout)
        self.assertIn("at reset clock 2 negedge", result.stdout)

    def test_unreset_enable_driving_zero(self):
        result = self.lint(DESIGN.replace("uio_oe = rst_n", "uio_oe = stale")
                           .replace("uio_out = stale & ~clk", "uio_out = 1'b0"))
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("FAIL — Output reset** (2 unexpected", result.stdout)
        self.assertIn("uio_oe[0] depends on prior state", result.stdout)


if __name__ == "__main__":
    unittest.main()
