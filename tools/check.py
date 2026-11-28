"""게이트: 저장소의 시험을 전부 돌리고 배치 약속을 검사한다.

쓰는 법: python tools/check.py [layout|model|emu|rtl|bench]   (인자가 없으면 전부)
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIM = ROOT / "work" / "sim"

# 추적하는 글은 이 넷뿐이다. 다른 글은 work/에 두고 일이 끝나면 지운다.
DOCS = {"README.md", "AGENTS.md", "CLAUDE.md", "남은일.md"}
# 모음 폴더와 모음 파일은 개념이 아니므로 만들지 않는다.
CATCHALL = {"common", "utils", "util", "helpers", "shared", "misc", "lib"}


def tracked_files():
    """work/와 빌드 산출물을 뺀, 저장소에 들어갈 파일."""
    skip = {".git", "work", "target", "__pycache__"}
    return [p for p in ROOT.rglob("*")
            if p.is_file() and not skip & set(p.relative_to(ROOT).parts)]


def layout():
    bad = []
    for p in tracked_files():
        rel = p.relative_to(ROOT)
        if p.suffix == ".md" and rel.as_posix() not in DOCS:
            bad.append(f"{rel}: 새 문서 파일 (뜻은 코드에, 임시 글은 work/에)")
        if CATCHALL & {part.lower() for part in rel.with_suffix("").parts}:
            bad.append(f"{rel}: 모음 이름 (개념 이름으로)")
        if rel.parts[0] == "rtl" and len(rel.parts) > 2:
            bad.append(f"{rel}: rtl/ 아래 폴더 (까닭을 AGENTS.md에 적고 이 검사를 고칠 것)")
    return bad


def python_tests(folder):
    if not list((ROOT / folder).glob("*_test.py")):
        return None
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", "discover",
                        "-s", folder, "-p", "*_test.py"], cwd=ROOT)
    return [] if r.returncode == 0 else [f"{folder}: 시험 실패"]


def rtl():
    """rtl/<이름>_tb.sv마다: 옆의 <이름>_vec.py로 정답 벡터를 만들고, 컴파일하고, 돌린다."""
    benches = sorted((ROOT / "rtl").glob("*_tb.sv"))
    if not benches:
        return None
    SIM.mkdir(parents=True, exist_ok=True)
    design = [str(p) for p in sorted((ROOT / "rtl").glob("*.sv")) if not p.stem.endswith("_tb")]
    bad = []
    for tb in benches:
        name = tb.stem[:-3]
        vec = tb.with_name(f"{name}_vec.py")
        if vec.exists() and subprocess.run([sys.executable, "-X", "utf8", str(vec)], cwd=ROOT).returncode:
            bad.append(f"{name}: 벡터 생성 실패")
            continue
        out = SIM / f"{name}.vvp"
        # 합성할 모듈에는 시간 단위를 적지 않으므로 그 경고만 끈다. 나머지 경고는 실패다.
        c = subprocess.run(["iverilog", "-g2012", "-Wall", "-Wno-timescale", "-s", tb.stem,
                            "-o", str(out), *design, str(tb)], cwd=ROOT, capture_output=True, text=True)
        if c.returncode or c.stdout.strip() or c.stderr.strip():
            bad.append(f"{name}: 컴파일 오류나 경고\n{c.stdout}{c.stderr}")
            continue
        s = subprocess.run(["vvp", "-N", str(out)], cwd=ROOT, capture_output=True, text=True)
        if s.returncode or "PASS" not in s.stdout or "FAIL" in s.stdout:
            bad.append(f"{name}: 시뮬레이션 불일치\n{s.stdout[-2000:]}{s.stderr[-2000:]}")
    return bad


def bench():
    if not (ROOT / "bench" / "Cargo.toml").exists():
        return None
    r = subprocess.run(["cargo", "test", "--quiet"], cwd=ROOT / "bench")
    return [] if r.returncode == 0 else ["bench: 시험 실패"]


PARTS = {"layout": layout, "model": lambda: python_tests("model"),
         "emu": lambda: python_tests("emu"), "rtl": rtl, "bench": bench}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    failed = False
    for part in sys.argv[1:] or PARTS:
        bad = PARTS[part]()
        print(f"{part}: " + ("돌릴 것 없음" if bad is None else "통과" if not bad else "실패"))
        for line in bad or []:
            print("  " + line)
        failed |= bool(bad)
    sys.exit(1 if failed else 0)
