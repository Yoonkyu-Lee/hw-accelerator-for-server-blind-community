"""Use Yosys to synthesize an attempt's rtl/*.sv up to its top module, excluding testbenches. Save raw area, cell count, and critical path reports.

Usage on Linux with Yosys: python3 tools/synth.py <attempt> <top module> [--lib <liberty>] [--timeout <seconds>]
Outputs in work/measurements/<attempt>/<date>-synthesis-<module>/: yosys.ys (commands), yosys.log (raw output), stat.txt, and meta.txt.
ABC stime reports the critical path for combinational logic between registers and at I/O, excluding routing and I/O delay.
"""
import argparse
import datetime
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LIB = ROOT / "work" / "pdk" / "nangate45" / "NangateOpenCellLibrary_typical.lib"
# ABC maps to Liberty cells with &nf and reports the critical path with stime. Omit cell sizing (upsize/dnsize):
# One butterfly still had not finished after 10 minutes (measured). Report delay before cell sizing.
ABC_SCRIPT = "+strash;dc2;&get -n;&dch -f;&nf;&put;topo;stime -p"


def script(files, top, lib):
    reads = "\n".join(f'read_verilog -sv "{f}"' for f in files)
    return f"""{reads}
hierarchy -check -top {top}
synth -flatten -top {top}
dfflibmap -liberty "{lib}"
abc -liberty "{lib}" -script "{ABC_SCRIPT}"
opt_clean
tee -o stat.txt stat -liberty "{lib}"
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("idea")
    ap.add_argument("top")
    ap.add_argument("--lib", default=str(DEFAULT_LIB))
    ap.add_argument("--timeout", type=int, default=600)
    args = ap.parse_args()
    rtl = ROOT / args.idea / "rtl"
    files = sorted(p for p in rtl.glob("*.sv") if not p.stem.endswith("_tb"))
    if not files:
        sys.exit(f"{rtl}: no .sv files to synthesize")
    out = ROOT / "work" / "measurements" / args.idea / f"{datetime.date.today()}-synthesis-{args.top}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "yosys.ys").write_text(script(files, args.top, args.lib), encoding="utf-8")

    def run(cmd):
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True).stdout.strip()

    (out / "meta.txt").write_text("\n".join([
        f"commit: {run(['git', 'rev-parse', 'HEAD'])} (dirty: {bool(run(['git', 'status', '--porcelain', '--', str(rtl)]))})",
        f"yosys: {subprocess.run(['yosys', '-V'], capture_output=True, text=True).stdout.strip()}",
        f"liberty: {args.lib}",
        f"files: {' '.join(p.name for p in files)}",
        f"top: {args.top}",
        f"abc script: {ABC_SCRIPT}",
    ]) + "\n", encoding="utf-8")
    try:
        r = subprocess.run(["yosys", "-q", "-l", "yosys.log", "-s", "yosys.ys"], cwd=out, timeout=args.timeout)
    except subprocess.TimeoutExpired:
        sys.exit(f"{args.timeout} seconds elapsed before synthesis finished. See {out}/yosys.log for the partial log.")
    if r.returncode:
        sys.exit(f"Yosys failed. See {out}/yosys.log.")
    log = (out / "yosys.log").read_text(encoding="utf-8", errors="replace")
    delays = [line.strip() for line in log.splitlines() if "Delay =" in line]
    print(out)
    print((out / "stat.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1])
    print("\n".join(delays) or "ABC reported no delay")


if __name__ == "__main__":
    main()
