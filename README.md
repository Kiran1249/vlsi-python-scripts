# VLSI Python Scripts

[![tests](https://github.com/Kiran1249/vlsi-python-scripts/actions/workflows/ci.yml/badge.svg)](https://github.com/Kiran1249/vlsi-python-scripts/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![deps](https://img.shields.io/badge/dependencies-none-brightgreen)

Small, dependency-free Python tools that automate the repetitive parts of a chip-design flow: **timing sign-off triage**, **regression log analysis** and **testbench generation**. Every tool has a CLI, an importable API and unit tests.

| Tool | Input | Output |
|---|---|---|
| `sta_parser` | STA `report_checks` / `report_timing` text (OpenSTA / PrimeTime style) | WNS, TNS, violating-path count, worst paths, violations per clock group, CSV of every path |
| `log_analyzer` | Simulation logs (UVM, Icarus, Verilator, plain `$display`) | Pass/fail table, error and warning counts, UVM severities, **errors grouped by signature** |
| `tb_gen` | Verilog/SV module with an ANSI header | Testbench skeleton: declarations, parameterized DUT instance, clock, reset sequence, VCD dump |

## 1. STA report parser

```console
$ python3 -m vlsitools.sta_parser examples/timing.rpt --csv out/paths.csv
Timing summary: FAIL
  paths analysed : 8
  violating      : 4
  WNS            : -0.214 ns
  TNS            : -0.482 ns

  Worst paths:
       slack  group      startpoint -> endpoint
      -0.214  core_clk   u_core/pc_reg[3]/CK -> u_core/idex_imm_reg[12]/D
      -0.162  core_clk   u_core/ifid_instr_reg[5]/CK -> u_core/exmem_alu_reg[31]/D
      -0.087  core_clk   u_core/idex_rs1_reg[2]/CK -> u_core/pc_reg[30]/D
      -0.019  core_clk   u_core/exmem_alu_reg[9]/CK -> dmem_addr[9]
       0.035  core_clk   u_core/memwb_mem_reg[0]/CK -> u_core/rf/regs_reg[17][0]/D

  Violations per path group:
    core_clk     4
```

The exit code is 1 when there are violations, so it can gate a CI or sign-off script.

## 2. Regression log analyzer

```console
$ python3 -m vlsitools.log_analyzer examples/logs/*.log
| Test           | Status  | Errors | Warnings | First error                                   |
|----------------|---------|-------:|---------:|-----------------------------------------------|
| fifo_random    | PASS    |      0 |        0 |                                               |
| riscv_hazards  | PASS    |      0 |        0 |                                               |
| uart_loopback  | FAIL    |      4 |        1 | UVM_ERROR tb/uart_scb.sv(41) @ 640200: ...    |

**2/3 tests passed**

Unique error signatures:
- `UVM_ERROR tb/uart_scb.sv(<n>) @<t> ... data mismatch: exp <hex> got <hex>` × 3
- `UVM_FATAL tb/uart_scb.sv(<n>) @<t> ... too many errors, stopping` × 1
```

Times, numbers and hex values are masked, so **three data mismatches with different values show up as one bug**. In a nightly regression with hundreds of failures, this is the step that tells you how many *distinct* bugs you have. UVM's end-of-test summary lines (`UVM_ERROR : 0`) are recognized and not counted as errors.

## 3. Testbench generator

```console
$ python3 -m vlsitools.tb_gen examples/rtl/alu.v -o out/tb_alu.v
testbench for 'alu' (9 ports) -> out/tb_alu.v
```

It handles parameters, vector widths that use parameters (`[WIDTH-1:0]`), comma-continued ports (`input [7:0] a, b`), comments, and detects clocks (`clk`, `*_clk`) and active-high or active-low resets (`rst`, `rst_n`, `reset`, ...).

## Install and test

No third-party packages are needed.

```bash
git clone https://github.com/Kiran1249/vlsi-python-scripts && cd vlsi-python-scripts
python3 -m unittest -v        # 12 tests
```

## Layout

```
vlsitools/sta_parser.py     STA report parser
vlsitools/log_analyzer.py   regression log analyzer
vlsitools/tb_gen.py         testbench generator
tests/test_tools.py         unit tests (unittest)
examples/                   sample timing report, logs and RTL
```

## Ideas for extension

- Parse hold (`Path Type: min`) and setup separately; report per-clock WNS
- HTML dashboard for regression trends across nights
- Generate a UVM agent skeleton (`tb_gen --uvm`)
- Liberty (`.lib`) parser for cell delay and area lookups

## Author

**Kiran** · M.Tech VLSI · [GitHub](https://github.com/Kiran1249)
