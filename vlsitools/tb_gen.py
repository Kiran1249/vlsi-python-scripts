#!/usr/bin/env python3
"""Verilog testbench generator.

Parses an ANSI-style Verilog/SystemVerilog module header (parameters and
ports) and writes a ready-to-edit testbench: declarations, DUT instance with
named connections, clock generation and reset sequence for ports it
recognises as clock/reset, and optional VCD dumping.

    python3 -m vlsitools.tb_gen examples/rtl/alu.v -o out/tb_alu.v
"""
import argparse
import re
import sys
from dataclasses import dataclass

CLOCK_NAMES = re.compile(r"^(clk|clock|i_clk|clk_i|[a-z]*_?clk)$", re.I)
RESET_NAMES = re.compile(r"^(rst|reset|rst_n|reset_n|rstn|resetn|i_rst|rst_ni|[a-z]*_?rst_?n?)$", re.I)


@dataclass
class Port:
    direction: str      # input / output / inout
    width: str          # "" or "[7:0]"
    name: str


@dataclass
class Module:
    name: str
    params: list        # (name, default)
    ports: list


def _strip_comments(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def parse_module(src: str) -> Module:
    src = _strip_comments(src)
    m = re.search(r"\bmodule\s+(\w+)\s*(#\s*\((.*?)\))?\s*\((.*?)\)\s*;", src, re.S)
    if not m:
        raise ValueError("no ANSI module header found")
    name, param_txt, port_txt = m.group(1), m.group(3) or "", m.group(4)

    params = re.findall(r"parameter\s+(?:\w+\s+)?(\w+)\s*=\s*([^,]+)", param_txt)
    params = [(n, v.strip()) for n, v in params]

    ports, direction, width = [], None, ""
    for item in port_txt.split(","):
        item = item.strip()
        if not item:
            continue
        d = re.match(r"(input|output|inout)\b\s*(.*)", item)
        if d:
            direction, rest = d.group(1), d.group(2)
            rest = re.sub(r"\b(wire|reg|logic|signed|unsigned|var)\b", "", rest)
            w = re.search(r"\[[^\]]+\]", rest)
            width = re.sub(r"\s+", "", w.group(0)) if w else ""
            rest = rest.replace(w.group(0), "") if w else rest
        else:
            rest = item          # continuation: `input [7:0] a, b`
        pname = rest.strip().split()[-1] if rest.strip() else None
        if direction is None or not pname or not re.fullmatch(r"\w+", pname):
            raise ValueError(f"cannot parse port '{item}'")
        ports.append(Port(direction, width, pname))
    return Module(name, params, ports)


def generate(mod: Module, period: int = 10, dump: bool = True) -> str:
    clocks = [p for p in mod.ports if p.direction == "input" and CLOCK_NAMES.match(p.name)]
    resets = [p for p in mod.ports if p.direction == "input" and RESET_NAMES.match(p.name)]
    clk = clocks[0].name if clocks else None
    rst = resets[0].name if resets else None
    active_low = bool(rst and re.search(r"n$|_n|ni$", rst, re.I))

    L = ["`timescale 1ns/1ps", "", f"module tb_{mod.name};", ""]
    for n, v in mod.params:
        L.append(f"    localparam {n} = {v};")
    if mod.params:
        L.append("")
    for p in mod.ports:
        kind = "reg " if p.direction == "input" else "wire"
        w = f"{p.width} " if p.width else ""
        init = ""
        if p.direction == "input":
            init = " = 1'b0" if not p.width else " = '0"
            if p.name == rst:
                init = " = 1'b0" if active_low else " = 1'b1"
        L.append(f"    {kind} {w}{p.name}{init};")
    L.append("")

    inst_params = ""
    if mod.params:
        inst_params = " #(\n" + ",\n".join(f"        .{n}({n})" for n, _ in mod.params) + "\n    )"
    L.append(f"    {mod.name}{inst_params} dut (")
    L.append(",\n".join(f"        .{p.name}({p.name})" for p in mod.ports))
    L += ["    );", ""]

    if clk:
        L += [f"    always #{period // 2} {clk} = ~{clk};", ""]
    if dump:
        L += ["    initial begin", f'        $dumpfile("tb_{mod.name}.vcd");',
              f"        $dumpvars(0, tb_{mod.name});", "    end", ""]

    L.append("    initial begin")
    if rst:
        L.append(f"        // reset ({'active low' if active_low else 'active high'})")
        wait = f"repeat (5) @(posedge {clk});" if clk else "#50;"
        L.append(f"        {wait}")
        L.append(f"        {rst} = {'1' if active_low else '0'};")
    L.append("")
    L.append("        // TODO: drive stimulus and check outputs")
    for p in mod.ports:
        if p.direction == "input" and p.name not in (clk, rst):
            L.append(f"        // {p.name} = ...;")
    L += ["", f"        #{period * 100};", '        $display("tb finished");', "        $finish;",
          "    end", "endmodule", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("-o", "--output")
    ap.add_argument("--period", type=int, default=10, help="clock period in ns")
    ap.add_argument("--no-dump", action="store_true")
    args = ap.parse_args(argv)
    with open(args.source) as f:
        mod = parse_module(f.read())
    tb = generate(mod, args.period, not args.no_dump)
    if args.output:
        with open(args.output, "w") as f:
            f.write(tb)
        print(f"testbench for '{mod.name}' ({len(mod.ports)} ports) -> {args.output}")
    else:
        print(tb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
