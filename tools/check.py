"""게이트: 아이디어 분기마다 시험을 돌리고, 배치와 격리 약속을 검사한다.

쓰는 법: python tools/check.py [아이디어 이름...] [layout|model|emu|rtl|bench...]
         인자가 없으면 모든 아이디어의 모든 부분을 돌린다.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IDEAS = ROOT / "ideas"
SIM = ROOT / "work" / "sim"

# 루트 문서는 과제문과 결정 기록을 포함해 이름으로 고정한다.
ROOT_DOCS = {"README.md", "AGENTS.md", "CLAUDE.md", "TODO.md", "TASK.md", "DECISIONS.md"}
INTENT = "INTENT.md"
# 모음 폴더와 모음 파일은 개념이 아니므로 만들지 않는다.
CATCHALL = {"common", "utils", "util", "helpers", "shared", "misc", "lib"}
CODE = {".py", ".sv", ".svh", ".v", ".rs", ".toml", ".c", ".h"}
# 경로 구분 글자. 다른 분기의 이름이 이 글자와 붙어 나오면 경로로 본다.
SEPS = ("/", chr(92))


ARCHIVE = IDEAS / "archive"


def ideas():
    """지금 보는 분기. 시험은 이것들만 돌린다."""
    return sorted(p for p in IDEAS.iterdir() if p.is_dir() and p != ARCHIVE) if IDEAS.exists() else []


def archived():
    """낡은 분기. 얼려 둔 것이라 시험은 돌리지 않고 배치와 격리만 본다."""
    return sorted(p for p in ARCHIVE.iterdir() if p.is_dir()) if ARCHIVE.exists() else []


def split_idea(parts):
    """경로를 (분기 이름, 분기 안의 나머지)로 가른다. 분기 안의 파일이 아니면 None."""
    if parts[0] != "ideas":
        return None
    rest = parts[2:] if len(parts) > 1 and parts[1] == "archive" else parts[1:]
    return (rest[0], rest[1:]) if len(rest) > 1 else None


def tracked_files():
    """저장소에 들어갈 파일. 무엇을 빼는지는 .gitignore 한 곳이 정한다."""
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
    return [ROOT / name for name in out.split(chr(0)) if name and (ROOT / name).is_file()]


def layout():
    bad = []
    every = ideas() + archived()
    names = [i.name for i in every]
    for p in tracked_files():
        rel = p.relative_to(ROOT)
        parts = rel.parts
        idea = split_idea(parts)
        presentation = parts[0] == "report" and len(parts) == 2 and p.suffix.lower() not in CODE
        if len(parts) > 1 and parts[0] != "tools" and not idea and not presentation:
            bad.append(f"{rel}: file outside an idea folder (place it under ideas/<name>/)")
        if (p.suffix == ".md" and not presentation and rel.as_posix() not in ROOT_DOCS
                and not (idea and idea[1] == (INTENT,))):
            bad.append(f"{rel}: new document (put intent in code or {INTENT}, temporary text in work/)")
        if CATCHALL & {part.lower() for part in rel.with_suffix("").parts}:
            bad.append(f"{rel}: catch-all name (use a concept name)")
        if idea and idea[1][0] == "rtl" and len(idea[1]) > 2:
            bad.append(f"{rel}: directory below rtl/ (explain in AGENTS.md and update this check)")
        # 격리: 한 아이디어의 코드가 다른 아이디어의 경로를 가리키면 안 된다. 필요하면 복사한다.
        if idea and p.suffix in CODE:
            text = p.read_text(encoding="utf-8", errors="replace")
            for other in names:
                if other != idea[0] and any(sep + other in text or other + sep in text for sep in SEPS):
                    bad.append(f"{rel}: references another idea {other} (copy the code instead)")
    for i in every:
        if not (i / INTENT).exists():
            bad.append(f"{i.relative_to(ROOT).as_posix()}: missing {INTENT}")
    return bad


def idea_env(idea):
    """아이디어 안의 모든 Python은 그 아이디어의 model/을 바로 읽는다 (import params)."""
    return {**os.environ, "PYTHONPATH": str(idea / "model"), "PYTHONUTF8": "1"}


def python_tests(idea, folder):
    if not list((idea / folder).glob("*_test.py")):
        return None
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(idea / folder),
                        "-p", "*_test.py"], cwd=idea, env=idea_env(idea))
    return [] if r.returncode == 0 else ["tests failed"]


def rtl(idea):
    """rtl/<이름>_tb.sv마다: 옆의 <이름>_vec.py로 정답 벡터를 만들고, 컴파일하고, 돌린다.

    벡터 생성기와 시뮬레이션은 work/sim/<아이디어>/에서 돌므로 둘 다 파일 이름만 쓴다.
    """
    benches = sorted((idea / "rtl").glob("*_tb.sv"))
    if not benches:
        return None
    cwd = SIM / idea.name
    cwd.mkdir(parents=True, exist_ok=True)
    design = [str(p) for p in sorted((idea / "rtl").glob("*.sv")) if not p.stem.endswith("_tb")]
    bad = []
    for tb in benches:
        name = tb.stem[:-3]
        vec = tb.with_name(f"{name}_vec.py")
        if vec.exists() and subprocess.run([sys.executable, str(vec)], cwd=cwd, env=idea_env(idea)).returncode:
            bad.append(f"{name}: vector generation failed")
            continue
        # 합성할 모듈에는 시간 단위를 적지 않으므로 그 경고만 끈다. 나머지 경고는 failed다.
        c = subprocess.run(["iverilog", "-g2012", "-Wall", "-Wno-timescale", "-s", tb.stem,
                            "-o", f"{name}.vvp", *design, str(tb)], cwd=cwd, capture_output=True, text=True)
        if c.returncode or c.stdout.strip() or c.stderr.strip():
            bad.append(f"{name}: compilation error or warning\n{c.stdout}{c.stderr}")
            continue
        s = subprocess.run(["vvp", "-N", f"{name}.vvp"], cwd=cwd, capture_output=True, text=True)
        # 시뮬레이션 중의 경고(예: $readmemh의 크기 불일치)도 failed다.
        if s.returncode or "PASS" not in s.stdout or "FAIL" in s.stdout or "warning" in (s.stdout + s.stderr).lower():
            bad.append(f"{name}: simulation mismatch\n{s.stdout[-2000:]}{s.stderr[-2000:]}")
    return bad


def bench(idea):
    if not (idea / "bench" / "Cargo.toml").exists():
        return None
    r = subprocess.run(["cargo", "test", "--quiet"], cwd=idea / "bench")
    return [] if r.returncode == 0 else ["tests failed"]


PARTS = {"model": lambda i: python_tests(i, "model"), "emu": lambda i: python_tests(i, "emu"),
         "rtl": rtl, "bench": bench}


def report(label, bad):
    print(f"{label}: " + ("nothing to run" if bad is None else "passed" if not bad else "failed"))
    for line in bad or []:
        print("  " + line)
    return bool(bad)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    by_name = {i.name: i for i in ideas()}
    args = sys.argv[1:]
    unknown = [a for a in args if a not in by_name and a not in PARTS and a != "layout"]
    if unknown:
        sys.exit(f"unknown arguments: {unknown}. ideas: {list(by_name)}. parts: layout {list(PARTS)}")
    chosen_ideas = [by_name[a] for a in args if a in by_name] or list(by_name.values())
    chosen_parts = [a for a in args if a in PARTS] or list(PARTS)
    only_layout = "layout" in args and not any(a in PARTS for a in args)

    failed = report("layout", layout()) if "layout" in args or not any(a in PARTS for a in args) else False
    if not only_layout:
        for idea in chosen_ideas:
            for part in chosen_parts:
                failed |= report(f"{idea.name}/{part}", PARTS[part](idea))
    sys.exit(1 if failed else 0)
