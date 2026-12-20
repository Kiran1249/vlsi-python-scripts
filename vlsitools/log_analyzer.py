#!/usr/bin/env python3
"""Regression log analyzer.

Scans simulation logs (UVM, plain $display / $error, Verilator, Icarus) and
builds a regression summary: pass/fail per test, error and warning counts,
UVM severity breakdown, simulation time, and the first error of each failing
test so you can triage quickly. Errors are grouped by "signature" (message
with numbers and hex values masked) so 200 identical mismatches show up as
one bug, not 200.

    python3 -m vlsitools.log_analyzer examples/logs/*.log
    python3 -m vlsitools.log_analyzer examples/logs/*.log --markdown out/summary.md
"""
import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

_UVM = re.compile(r"\b(UVM_INFO|UVM_WARNING|UVM_ERROR|UVM_FATAL)\b")
_ERROR = re.compile(r"(^|\W)(ERROR|Error|%Error|\*E|FATAL|Fatal)\b")
_WARN = re.compile(r"(^|\W)(WARNING|Warning|%Warning|\*W)\b")
_PASS = re.compile(r"\b(TEST PASSED|PASS(ED)?)\b")
_FAIL = re.compile(r"\b(TEST FAILED|FAIL(ED)?)\b")
_TIME = re.compile(r"(?:\$finish|finish) (?:called )?at (?:simulation )?time\s*[:=]?\s*(\d+)", re.I)


@dataclass
class LogResult:
    name: str
    errors: int = 0
    warnings: int = 0
    uvm: Counter = field(default_factory=Counter)
    first_error: str = ""
    signatures: Counter = field(default_factory=Counter)
    saw_pass: bool = False
    saw_fail: bool = False
    finish_time: str = ""

    @property
    def status(self) -> str:
        if self.errors or self.saw_fail or self.uvm["UVM_ERROR"] or self.uvm["UVM_FATAL"]:
            return "FAIL"
        return "PASS" if self.saw_pass else "UNKNOWN"


def signature(msg: str) -> str:
    """Mask variable parts so identical bugs group together."""
    msg = re.sub(r"@\s*\d+\S*", "@<t>", msg)
    msg = re.sub(r"\b0x[0-9a-fA-F]+\b|\b[0-9a-fA-F]{4,}\b", "<hex>", msg)
    msg = re.sub(r"\b\d+\b", "<n>", msg)
    return re.sub(r"\s+", " ", msg).strip()[:120]


def analyze(name: str, text: str) -> LogResult:
    r = LogResult(name=name)
    for line in text.splitlines():
        m = _UVM.search(line)
        if m:
            sev = m.group(1)
            # UVM report summary lines ("UVM_ERROR :    0") are counts, not messages
            if re.search(rf"{sev}\s*:\s*\d+\s*$", line):
                continue
            r.uvm[sev] += 1
            if sev in ("UVM_ERROR", "UVM_FATAL"):
                r.errors += 1
                r.signatures[signature(line)] += 1
                r.first_error = r.first_error or line.strip()
            elif sev == "UVM_WARNING":
                r.warnings += 1
            continue
        if _ERROR.search(line):
            r.errors += 1
            r.signatures[signature(line)] += 1
            r.first_error = r.first_error or line.strip()
        elif _WARN.search(line):
            r.warnings += 1
        if _FAIL.search(line):
            r.saw_fail = True
        elif _PASS.search(line):
            r.saw_pass = True
        if t := _TIME.search(line):
            r.finish_time = t.group(1)
    return r


def table(results: list) -> str:
    rows = [f"| {'Test':<24} | Status  | Errors | Warnings | First error |",
            f"|{'-' * 26}|---------|-------:|---------:|-------------|"]
    for r in results:
        rows.append(f"| {r.name:<24} | {r.status:<7} | {r.errors:>6} | {r.warnings:>8} | "
                    f"{r.first_error[:60]} |")
    npass = sum(r.status == "PASS" for r in results)
    rows += ["", f"**{npass}/{len(results)} tests passed**"]
    sigs = Counter()
    for r in results:
        sigs.update(r.signatures)
    if sigs:
        rows += ["", "Unique error signatures:", ""]
        rows += [f"- `{s}` × {n}" for s, n in sigs.most_common(10)]
    return "\n".join(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("logs", nargs="+")
    ap.add_argument("--markdown", help="also write the summary to a .md file")
    args = ap.parse_args(argv)
    results = [analyze(Path(p).stem, Path(p).read_text(errors="replace")) for p in args.logs]
    report = table(results)
    print(report)
    if args.markdown:
        Path(args.markdown).parent.mkdir(parents=True, exist_ok=True)
        Path(args.markdown).write_text("# Regression summary\n\n" + report + "\n")
    return 0 if all(r.status == "PASS" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
