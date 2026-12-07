"""Run each idea branch's tests and check layout and isolation.

Usage: python tools/check.py [idea names...] [layout|model|emu|rtl|bench...]
       With no idea names, run every active idea branch. An archived branch runs only when named.
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IDEAS = ROOT / "ideas"
SIM = ROOT / "work" / "sim"

# Root documents have fixed names, including the assignment and decision record.
ROOT_DOCS = {"README.md", "TASK.md", "DECISIONS.md"}
INTENT = "INTENT.md"
# Catch-all files and directories do not represent concepts.
CATCHALL = {"common", "utils", "util", "helpers", "shared", "misc", "lib"}
CODE = {".py", ".sv", ".svh", ".v", ".rs", ".toml", ".c", ".h"}
# Icarus cannot narrow an always_* sensitivity to a constant part-select, so the process wakes on every bit.
# Results do not change. The archived node-box multiplier, kept byte-exact to its synthesized source, prints it.
SENSITIVITY_NOTE = "sorry: constant selects in always_* processes are not fully supported"
# An idea branch name next to a separator counts as a path.
SEPS = ("/", chr(92))


ARCHIVE = IDEAS / "archive"


def ideas():
    """Active idea branches. Only these run tests."""
    return sorted(p for p in IDEAS.iterdir() if p.is_dir() and p != ARCHIVE) if IDEAS.exists() else []


def archived():
    """Frozen idea branches. Layout and isolation always; tests only when named on the command line."""
    return sorted(p for p in ARCHIVE.iterdir() if p.is_dir()) if ARCHIVE.exists() else []


def split_idea(parts):
    """Return (idea name, relative parts) for files inside an idea branch, or None."""
    if parts[0] != "ideas":
        return None
    rest = parts[2:] if len(parts) > 1 and parts[1] == "archive" else parts[1:]
    return (rest[0], rest[1:]) if len(rest) > 1 else None


def tracked_files():
    """Return repository files, with exclusions defined in .gitignore."""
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
            bad.append(f"{rel}: directory below rtl/ (explain the reason and update this check)")
        # Idea branches cannot reference other branches' code paths. Copy code if needed.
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
    """Python files import directly from their idea branch's model/ (import params)."""
    return {**os.environ, "PYTHONPATH": str(idea / "model"), "PYTHONUTF8": "1"}


def python_tests(idea, folder):
    if not list((idea / folder).glob("*_test.py")):
        return None
    r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(idea / folder),
                        "-p", "*_test.py"], cwd=idea, env=idea_env(idea))
    return [] if r.returncode == 0 else ["tests failed"]


def rtl(idea):
    """For each rtl/<name>_tb.sv, generate a golden vector with <name>_vec.py, then compile and run.

    The generator and simulation run in work/sim/<idea>/, so they use bare filenames.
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
    # Archived and active branch names do not collide, so one name lookup serves both.
    named = {**{i.name: i for i in archived()}, **by_name}
    args = sys.argv[1:]
    unknown = [a for a in args if a not in named and a not in PARTS and a != "layout"]
    if unknown:
        sys.exit(f"unknown arguments: {unknown}. ideas: {list(by_name)}. parts: layout {list(PARTS)}")
    chosen_ideas = [named[a] for a in args if a in named] or list(by_name.values())
    chosen_parts = [a for a in args if a in PARTS] or list(PARTS)
    only_layout = "layout" in args and not any(a in PARTS for a in args)

    failed = report("layout", layout()) if "layout" in args or not any(a in PARTS for a in args) else False
    if not only_layout:
        for idea in chosen_ideas:
            for part in chosen_parts:
                failed |= report(f"{idea.name}/{part}", PARTS[part](idea))
    sys.exit(1 if failed else 0)
