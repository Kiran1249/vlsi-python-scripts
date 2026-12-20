#!/usr/bin/env python3
"""Static-timing-analysis report parser.

Reads `report_checks` / `report_timing` style text (OpenSTA, PrimeTime-like)
and produces a timing summary: WNS, TNS, number of violating paths, the
worst paths, and the endpoints / path groups that fail most often.

    python3 -m vlsitools.sta_parser examples/timing.rpt
    python3 -m vlsitools.sta_parser examples/timing.rpt --csv out/paths.csv
"""
import argparse
import csv
import re
import sys
from collections import Counter
from dataclasses import dataclass, asdict

_START = re.compile(r"^\s*Startpoint:\s*(\S+)")
_END = re.compile(r"^\s*Endpoint:\s*(\S+)")
_GROUP = re.compile(r"^\s*Path Group:\s*(\S+)")
_TYPE = re.compile(r"^\s*Path Type:\s*(\S+)")
_SLACK = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s+slack\s+\((VIOLATED|MET)\)")
_ARRIVAL = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s+data arrival time")
_REQUIRED = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s+data required time")


@dataclass
class TimingPath:
    startpoint: str
    endpoint: str
    group: str = "default"
    path_type: str = "max"
    arrival: float = 0.0
    required: float = 0.0
    slack: float = 0.0

    @property
    def violated(self) -> bool:
        return self.slack < 0


def parse_report(text: str) -> list:
    """Return a list of TimingPath, one per Startpoint...slack block."""
    paths, cur, seen = [], None, set()
    for line in text.splitlines():
        if m := _START.match(line):
            cur = TimingPath(startpoint=m.group(1), endpoint="?")
            seen = set()
        elif cur is None:
            continue
        elif m := _END.match(line):
            cur.endpoint = m.group(1)
        elif m := _GROUP.match(line):
            cur.group = m.group(1)
        elif m := _TYPE.match(line):
            cur.path_type = m.group(1)
        # the slack summary repeats these lines (arrival negated): keep the first
        elif (m := _ARRIVAL.match(line)) and "arrival" not in seen:
            cur.arrival = float(m.group(1))
            seen.add("arrival")
        elif (m := _REQUIRED.match(line)) and "required" not in seen:
            cur.required = float(m.group(1))
            seen.add("required")
        elif m := _SLACK.match(line):
            cur.slack = float(m.group(1))
            paths.append(cur)
            cur = None
    return paths


def summarize(paths: list) -> dict:
    viol = [p for p in paths if p.violated]
    return {
        "paths": len(paths),
        "violating": len(viol),
        "wns": min((p.slack for p in paths), default=0.0),
        "tns": round(sum(p.slack for p in viol), 4),
        "worst": sorted(paths, key=lambda p: p.slack)[:5],
        "by_group": Counter(p.group for p in viol),
        "by_endpoint": Counter(p.endpoint for p in viol),
    }


def format_summary(s: dict) -> str:
    status = "FAIL" if s["violating"] else "PASS"
    out = [
        f"Timing summary: {status}",
        f"  paths analysed : {s['paths']}",
        f"  violating      : {s['violating']}",
        f"  WNS            : {s['wns']:.3f} ns",
        f"  TNS            : {s['tns']:.3f} ns",
        "",
        "  Worst paths:",
        f"    {'slack':>8}  {'group':<10} startpoint -> endpoint",
    ]
    for p in s["worst"]:
        out.append(f"    {p.slack:8.3f}  {p.group:<10} {p.startpoint} -> {p.endpoint}")
    if s["by_group"]:
        out += ["", "  Violations per path group:"]
        out += [f"    {g:<12} {n}" for g, n in s["by_group"].most_common()]
    return "\n".join(out)


def write_csv(paths: list, filename: str) -> None:
    with open(filename, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(asdict(paths[0]).keys()) if paths else ["slack"])
        w.writeheader()
        for p in paths:
            w.writerow(asdict(p))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("report")
    ap.add_argument("--csv", help="write every path to a CSV file")
    args = ap.parse_args(argv)
    with open(args.report) as f:
        paths = parse_report(f.read())
    if not paths:
        print("no timing paths found", file=sys.stderr)
        return 2
    s = summarize(paths)
    print(format_summary(s))
    if args.csv:
        write_csv(paths, args.csv)
        print(f"\n  {len(paths)} paths written to {args.csv}")
    return 1 if s["violating"] else 0


if __name__ == "__main__":
    sys.exit(main())
