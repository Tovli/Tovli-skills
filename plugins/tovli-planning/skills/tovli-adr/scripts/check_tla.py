"""Run TLC on an ADR's local TLA+ module and save a reproducible verification record."""
import argparse
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from textwrap import indent


def digest(path):
    with path.open("rb") as source:
        checksum = hashlib.sha256()
        for chunk in iter(lambda: source.read(65536), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def run_check(args, work):
    module = args.module.resolve()
    config = module.with_suffix(".cfg")
    jar = args.jar.resolve(strict=True)
    if module.suffix != ".tla" or not module.is_file() or not re.fullmatch(r"[A-Za-z_]\w*", module.stem):
        raise ValueError("Expected a named .tla module")
    # Keep TLC state files and counterexample modules out of the ADR directory.
    inputs = [config, *sorted(module.parent.glob("*.tla"))]
    for source in inputs:
        shutil.copyfile(source, work / source.name)
    hashes = [f"- {path.name}  {digest(work / path.name)}" for path in inputs]
    hashes.append(f"- TLC jar  {digest(jar)}")
    command = ["java", "-cp", str(jar), "tlc2.TLC", "-workers", "1", "-config", config.name, module.name]
    started = datetime.now(timezone.utc).isoformat()
    try:
        run = subprocess.run(command, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             timeout=args.timeout, check=False)
        log = run.stdout.decode("utf-8", errors="replace")
        passed = run.returncode == 0 and "Model checking completed. No error has been found." in log
        status = "Passed" if passed else "Failed or incomplete"
        outcome = f"TLC exit code {run.returncode}"
    except subprocess.TimeoutExpired as exc:
        log = (exc.stdout or b"").decode("utf-8", errors="replace")
        status = "Incomplete"
        outcome = f"Timed out after {args.timeout} seconds"
        passed = False
    report = [
        f"# TLC verification for {module.stem}", "", f"**{status}** · {outcome}", "",
        f"Run started {started}. This result applies to the model and configuration below.", "",
        "## Invocation", "", f"    java -cp tla2tools.jar tlc2.TLC -workers 1 -config {config.name} {module.name}", "",
        "## Inputs (SHA-256)", "", *hashes, "", "## Configuration", "",
        indent((work / config.name).read_text(encoding="utf-8-sig"), "    "), "",
        "## TLC output", "", indent(log, "    "),
    ]
    with args.out.open("x", encoding="utf-8") as output:
        output.write("\n".join(report) + "\n")
    print(f"{status}. {outcome}. Evidence in {args.out}")
    return 0 if passed else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", type=Path, help="Module with a same-stem .cfg and any sibling .tla dependencies")
    parser.add_argument("--jar", required=True, type=Path, help="Path to tla2tools.jar")
    parser.add_argument("--out", required=True, type=Path, help="New Markdown evidence file")
    parser.add_argument("--timeout", type=int, default=120, help="Wall time limit in seconds")
    args = parser.parse_args()
    if args.timeout <= 0 or args.out.exists():
        parser.error("Supply a positive timeout and an unused evidence path")
    try:
        with TemporaryDirectory() as folder:
            return run_check(args, Path(folder))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
