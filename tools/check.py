"""Run each attempt's tests and check layout, isolation, and that tracked text is English only.

Usage: python tools/check.py [attempt names...] [layout|model|emu|rtl|bench...]
       With no attempt names, run every attempt. archive/ is a frozen record: layout only, no tests.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "archive"
SIM = ROOT / "work" / "sim"

ROOT_FILES = {"README.md", ".gitignore"}
ROOT_DIRS = {"tools", "archive"}
README = "README.md"
# Catch-all files and directories do not represent concepts.
CATCHALL = {"common", "utils", "util", "helpers", "shared", "misc", "lib"}
CODE = {".py", ".sv", ".svh", ".v", ".rs", ".toml", ".c", ".h"}
# An attempt name next to a separator counts as a path.
SEPS = ("/", chr(92))
# Hangul syllables, jamo, and compatibility jamo. Tracked text is English only.
HANGUL = re.compile("[" + chr(0xAC00) + "-" + chr(0xD7A3) + chr(0x1100) + "-" + chr(0x11FF)
                    + chr(0x3130) + "-" + chr(0x318F) + "]")
# Icarus cannot narrow an always_* sensitivity to a constant part-select, so the process wakes on every bit.
# Results do not change. The attempt 1 multiplier, kept byte-exact to its synthesized source, prints it.
SENSITIVITY_NOTE = "sorry: constant selects in always_* processes are not fully supported"


def attempts():
    """Attempt folders at the root, in name order. Only these run tests."""
    return sorted(p for p in ROOT.iterdir() if p.is_dir() and p.name.startswith("attempt"))


def tracked_files():
    """Return repository files, with exclusions defined in .gitignore."""
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8")
    return [ROOT / name for name in out.split(chr(0)) if name and (ROOT / name).is_file()]


def text_of(p):
    """File text, or None for binary files (a NUL byte or not UTF-8)."""
    data = p.read_bytes()
    if bytes(1) in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def layout():
    bad = []
    names = [a.name for a in attempts()]
    for p in tracked_files():
        rel = p.relative_to(ROOT)
        parts = rel.parts
        top = parts[0]
        if len(parts) == 1 and top not in ROOT_FILES:
            bad.append(f"{rel}: root file (only {sorted(ROOT_FILES)})")
        if len(parts) > 1 and top not in ROOT_DIRS and top not in names:
            bad.append(f"{rel}: root folder (only attempt*/, {sorted(ROOT_DIRS)})")
        if top in names and p.suffix == ".md" and parts[1:] != (README,):
            bad.append(f"{rel}: document in an attempt (only its {README})")
        if top == "tools" and p.suffix == ".md":
            bad.append(f"{rel}: document in tools/")
        if CATCHALL & {part.lower() for part in rel.with_suffix("").parts}:
            bad.append(f"{rel}: catch-all name (use a concept name)")
        if top in names and parts[1] == "rtl" and len(parts) > 3:
            bad.append(f"{rel}: directory below rtl/ (explain the reason and update this check)")
        text = text_of(p)
        if text is not None and HANGUL.search(text):
            bad.append(f"{rel}: Korean text (tracked files are English only)")
        # Attempts cannot reference other attempts' code paths. Copy code if needed.
        if top in names and p.suffix in CODE and text is not None:
            for other in names:
                if other != top and any(sep + other in text or other + sep in text for sep in SEPS):
                    bad.append(f"{rel}: references another attempt {other} (copy the code instead)")
    for a in attempts():
        if not (a / README).exists():
            bad.append(f"{a.name}: missing {README}")
    return bad


def attempt_env(attempt):
    """Python files import directly from their attempt's model/ (import params)."""
    return {**os.environ, "PYTHONPATH": str(attempt / "model"), "PYTHONUTF8": "1"}


def python_tests(attempt, folder):
    if not list((attempt / folder).glob("*_test.py")):
        return None
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(attempt / folder),
                        "-p", "*_test.py"], cwd=attempt, env=attempt_env(attempt))
    return [] if r.returncode == 0 else ["tests failed"]


def rtl(attempt):
    """For each rtl/<name>_tb.sv, generate a golden vector with <name>_vec.py, then compile and run.

    The generator and simulation run in work/sim/<attempt>/, so they use bare filenames.
    """
    benches = sorted((attempt / "rtl").glob("*_tb.sv"))
    if not benches:
        return None
    cwd = SIM / attempt.name
    cwd.mkdir(parents=True, exist_ok=True)
    design = [str(p) for p in sorted((attempt / "rtl").glob("*.sv")) if not p.stem.endswith("_tb")]
    bad = []
    for tb in benches:
        name = tb.stem[:-3]
        vec = tb.with_name(f"{name}_vec.py")
        if vec.exists() and subprocess.run([sys.executable, str(vec)], cwd=cwd, env=attempt_env(attempt)).returncode:
            bad.append(f"{name}: vector generation failed")
            continue
        # Synthesizable modules omit timescales. Suppress only that warning and fail on the rest.
        c = subprocess.run(["iverilog", "-g2012", "-Wall", "-Wno-timescale", "-s", tb.stem,
                            "-o", f"{name}.vvp", *design, str(tb)], cwd=cwd, capture_output=True, text=True)
        noise = [line for line in (c.stdout + c.stderr).splitlines() if line.strip() and SENSITIVITY_NOTE not in line]
        if c.returncode or noise:
            bad.append(f"{name}: compilation error or warning\n{c.stdout}{c.stderr}")
            continue
        s = subprocess.run(["vvp", "-N", f"{name}.vvp"], cwd=cwd, capture_output=True, text=True)
        # Simulation warnings also fail the gate (for example, a $readmemh size mismatch).
        if s.returncode or "PASS" not in s.stdout or "FAIL" in s.stdout or "warning" in (s.stdout + s.stderr).lower():
            bad.append(f"{name}: simulation mismatch\n{s.stdout[-2000:]}{s.stderr[-2000:]}")
        # Show each bench's verdict and cycle counts, the numbers a reader checks against the README.
        for line in s.stdout.splitlines():
            if "PASS" in line or "cycle" in line.lower():
                print(f"  {name}: {line.strip()}")
    return bad


def bench(attempt):
    if not (attempt / "bench" / "Cargo.toml").exists():
        return None
    r = subprocess.run(["cargo", "test", "--quiet"], cwd=attempt / "bench")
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
    by_name = {a.name: a for a in attempts()}
    args = sys.argv[1:]
    unknown = [a for a in args if a not in by_name and a not in PARTS and a != "layout"]
    if unknown:
        sys.exit(f"unknown arguments: {unknown}. attempts: {list(by_name)}. parts: layout {list(PARTS)}")
    chosen = [by_name[a] for a in args if a in by_name] or list(by_name.values())
    chosen_parts = [a for a in args if a in PARTS] or list(PARTS)
    only_layout = "layout" in args and not any(a in PARTS for a in args)

    failed = report("layout", layout()) if "layout" in args or not any(a in PARTS for a in args) else False
    if not only_layout:
        for attempt in chosen:
            for part in chosen_parts:
                failed |= report(f"{attempt.name}/{part}", PARTS[part](attempt))
    sys.exit(1 if failed else 0)
