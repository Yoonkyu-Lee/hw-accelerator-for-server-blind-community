"""합성: 한 분기의 rtl/*.sv(시험대 제외)를 Yosys로 맨 위 모듈까지 합성해 면적, 셀 수, 가장 긴 길을 보고서 원문으로 남긴다.

쓰는 법(Yosys가 있는 Linux에서): python3 tools/synth.py <분기> <맨 위 모듈> [--lib <liberty>] [--timeout <초>]
결과: 이 checkout의 work/측정/<분기>/<날짜>-합성-<모듈>/ 에 yosys.ys(쓴 명령), yosys.log(원문), stat.txt, meta.txt.
가장 긴 길은 ABC의 stime이 낸 값이다. 레지스터 사이와 입출력의 조합 논리만 보고, 배선과 입출력 지연은 없다.
"""
import argparse
import datetime
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LIB = ROOT / "work" / "pdk" / "nangate45" / "NangateOpenCellLibrary_typical.lib"
# ABC 스크립트: liberty 셀로 사상하고(&nf) stime으로 가장 긴 길을 찍는다. 셀 크기 고르기(upsize/dnsize)는 뺐다:
# 나비 하나에서 10분을 넘겨 끝나지 않았다(측정). 그래서 지연은 셀 크기를 다듬기 전의 값이다.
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
    rtl = ROOT / "ideas" / args.idea / "rtl"
    files = sorted(p for p in rtl.glob("*.sv") if not p.stem.endswith("_tb"))
    if not files:
        sys.exit(f"{rtl}에 합성할 .sv가 없다")
    out = ROOT / "work" / "측정" / args.idea / f"{datetime.date.today()}-합성-{args.top}"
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
        sys.exit(f"{args.timeout}초 안에 끝나지 않았다. {out}/yosys.log에 거기까지의 원문이 있다")
    if r.returncode:
        sys.exit(f"Yosys 실패. {out}/yosys.log를 본다")
    log = (out / "yosys.log").read_text(encoding="utf-8", errors="replace")
    delays = [line.strip() for line in log.splitlines() if "Delay =" in line]
    print(out)
    print((out / "stat.txt").read_text(encoding="utf-8", errors="replace").strip().splitlines()[-1])
    print("\n".join(delays) or "ABC가 지연을 찍지 않았다")


if __name__ == "__main__":
    main()
