import os
import tempfile
import unittest
from pathlib import Path

from vlsitools import log_analyzer, sta_parser, tb_gen

ROOT = Path(__file__).resolve().parent.parent
EX = ROOT / "examples"


class TestStaParser(unittest.TestCase):
    def setUp(self):
        self.paths = sta_parser.parse_report((EX / "timing.rpt").read_text())

    def test_all_paths_found(self):
        self.assertEqual(len(self.paths), 8)

    def test_fields(self):
        p = self.paths[0]
        self.assertEqual(p.startpoint, "u_core/pc_reg[3]/CK")
        self.assertEqual(p.endpoint, "u_core/idex_imm_reg[12]/D")
        self.assertEqual(p.group, "core_clk")
        self.assertAlmostEqual(p.slack, -0.214)
        self.assertAlmostEqual(p.required - p.arrival, p.slack, places=3)

    def test_summary(self):
        s = sta_parser.summarize(self.paths)
        self.assertEqual(s["violating"], 4)
        self.assertAlmostEqual(s["wns"], -0.214)
        self.assertAlmostEqual(s["tns"], -0.482)
        self.assertEqual(s["worst"][0].slack, -0.214)
        self.assertEqual(s["by_group"]["core_clk"], 4)

    def test_cli_exit_code_and_csv(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "p.csv")
            rc = sta_parser.main([str(EX / "timing.rpt"), "--csv", out])
            self.assertEqual(rc, 1)                       # violations -> non-zero
            self.assertEqual(len(Path(out).read_text().splitlines()), 9)

    def test_clean_report_passes(self):
        txt = "Startpoint: a\nEndpoint: b\nPath Group: clk\n  1.0 data arrival time\n" \
              "  2.0 data required time\n  1.000   slack (MET)\n"
        s = sta_parser.summarize(sta_parser.parse_report(txt))
        self.assertEqual((s["paths"], s["violating"], s["tns"]), (1, 0, 0))


class TestLogAnalyzer(unittest.TestCase):
    def test_pass_log(self):
        r = log_analyzer.analyze("fifo", (EX / "logs" / "fifo_random.log").read_text())
        self.assertEqual(r.status, "PASS")
        self.assertEqual(r.errors, 0)                     # summary lines are not errors
        self.assertEqual(r.finish_time, "70060")

    def test_fail_log_and_signatures(self):
        r = log_analyzer.analyze("uart", (EX / "logs" / "uart_loopback.log").read_text())
        self.assertEqual(r.status, "FAIL")
        self.assertEqual(r.uvm["UVM_ERROR"], 3)
        self.assertEqual(r.uvm["UVM_FATAL"], 1)
        self.assertEqual(r.warnings, 1)
        self.assertIn("data mismatch", r.first_error)
        # three mismatches with different values collapse into one signature
        self.assertEqual(max(r.signatures.values()), 3)

    def test_plain_verilog_log(self):
        r = log_analyzer.analyze("x", "ERROR @100: bad\nFAIL: 1 errors\n")
        self.assertEqual(r.status, "FAIL")
        r = log_analyzer.analyze("y", "DONE\nPASS  hazards\n")
        self.assertEqual(r.status, "PASS")
        r = log_analyzer.analyze("z", "nothing useful\n")
        self.assertEqual(r.status, "UNKNOWN")


class TestTbGen(unittest.TestCase):
    def setUp(self):
        self.mod = tb_gen.parse_module((EX / "rtl" / "alu.v").read_text())

    def test_parse(self):
        self.assertEqual(self.mod.name, "alu")
        self.assertEqual(self.mod.params, [("WIDTH", "32"), ("OPS", "10")])
        names = [p.name for p in self.mod.ports]
        self.assertEqual(names, ["clk", "rst_n", "valid_in", "op", "a", "b", "y", "valid_out", "zero"])
        b = self.mod.ports[5]
        self.assertEqual((b.direction, b.width), ("input", "[WIDTH-1:0]"))  # comma continuation
        self.assertEqual(self.mod.ports[6].direction, "output")

    def test_generate(self):
        tb = tb_gen.generate(self.mod)
        self.assertIn("module tb_alu;", tb)
        self.assertIn("always #5 clk = ~clk;", tb)
        self.assertIn("rst_n = 1;", tb)                   # active-low reset released
        self.assertIn(".WIDTH(WIDTH)", tb)
        for p in self.mod.ports:
            self.assertIn(f".{p.name}({p.name})", tb)

    def test_active_high_reset_and_no_params(self):
        m = tb_gen.parse_module("module d(input clk, input reset, output [3:0] q); endmodule")
        tb = tb_gen.generate(m, period=20, dump=False)
        self.assertIn("reg  reset = 1'b1;", tb)
        self.assertIn("reset = 0;", tb)
        self.assertIn("always #10 clk", tb)
        self.assertNotIn("$dumpfile", tb)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            tb_gen.parse_module("not verilog")


if __name__ == "__main__":
    unittest.main()
