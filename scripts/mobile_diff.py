#!/usr/bin/env python3
"""mobile_diff.py — Turn git unified diffs into compact, mobile-friendly review digests.

Zero third-party dependencies (Python 3.9+ standard library only).
Supports reading directly from git or from stdin (`git diff | python3 scripts/mobile_diff.py --stdin`).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import textwrap
from dataclasses import asdict, dataclass, field
from typing import Iterable, List, Optional

SENSITIVE_PATH_PATTERNS = (
    re.compile(r"(^|/)\.env(\.|$)", re.IGNORECASE),
    re.compile(r"(id_rsa|id_ed25519|\.pem|\.key)$", re.IGNORECASE),
    re.compile(r"credentials|secrets?\.(json|ya?ml|toml)", re.IGNORECASE),
)

SECRET_LINE_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret[_-]?key|access[_-]?token)\s*[:=]\s*['\"][^'\"]{12,}['\"]"),
)

LOCKFILE_NAMES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "uv.lock",
    "Cargo.lock",
    "go.sum",
}


@dataclass
class FileDiffSummary:
    path: str
    status: str = "modified"
    added: int = 0
    removed: int = 0
    binary: bool = False
    flags: List[str] = field(default_factory=list)
    preview: List[str] = field(default_factory=list)


@dataclass
class DiffReport:
    total_files: int
    total_added: int
    total_removed: int
    risk_flags: List[str]
    files: List[FileDiffSummary]


def _base_name(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def parse_unified_diff(diff_text: str, max_preview_lines: int = 12) -> DiffReport:
    files: List[FileDiffSummary] = []
    current: Optional[FileDiffSummary] = None
    global_flags: List[str] = []

    def add_flag(target: List[str], label: str) -> None:
        if label not in target:
            target.append(label)

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("diff --git "):
            parts = raw_line.split()
            path = parts[-1][2:] if len(parts) >= 4 and parts[-1].startswith("b/") else raw_line[11:]
            current = FileDiffSummary(path=path)
            files.append(current)
            if any(p.search(path) for p in SENSITIVE_PATH_PATTERNS):
                add_flag(current.flags, "sensitive-path")
                add_flag(global_flags, f"sensitive-path:{path}")
            if _base_name(path) in LOCKFILE_NAMES:
                add_flag(current.flags, "lockfile")
            continue

        if current is None:
            continue

        if raw_line.startswith("new file mode "):
            current.status = "added"
        elif raw_line.startswith("deleted file mode "):
            current.status = "deleted"
        elif raw_line.startswith("rename to "):
            current.status = "renamed"
            current.path = raw_line[len("rename to "):].strip()
        elif raw_line.startswith("Binary files ") or raw_line == "GIT binary patch":
            current.binary = True
            add_flag(current.flags, "binary")
        elif raw_line.startswith("@@"):
            if len(current.preview) < max_preview_lines:
                current.preview.append(raw_line)
        elif raw_line.startswith("+") and not raw_line.startswith("+++"):
            current.added += 1
            body = raw_line[1:]
            if any(p.search(body) for p in SECRET_LINE_PATTERNS):
                add_flag(current.flags, "possible-secret")
                add_flag(global_flags, f"possible-secret:{current.path}")
            if len(current.preview) < max_preview_lines:
                current.preview.append(raw_line)
        elif raw_line.startswith("-") and not raw_line.startswith("---"):
            current.removed += 1
            if len(current.preview) < max_preview_lines:
                current.preview.append(raw_line)

    for item in files:
        if item.removed >= 100 and item.removed > item.added * 2:
            add_flag(item.flags, "large-deletion")
            add_flag(global_flags, f"large-deletion:{item.path}")

    return DiffReport(
        total_files=len(files),
        total_added=sum(f.added for f in files),
        total_removed=sum(f.removed for f in files),
        risk_flags=global_flags,
        files=files,
    )


def _wrap_line(line: str, width: int) -> List[str]:
    if len(line) <= width:
        return [line]
    prefix = line[0] if line[:1] in {"+", "-", " "} else ""
    body = line[1:] if prefix else line
    wrapped = textwrap.wrap(body, width=max(16, width - len(prefix)), break_long_words=True)
    if not wrapped:
        return [line[:width]]
    return [f"{prefix}{wrapped[0]}"] + [f"  {chunk}" for chunk in wrapped[1:]]


def render_text(report: DiffReport, width: int = 56, show_preview: bool = True) -> str:
    if report.total_files == 0:
        return "No changes detected."

    lines: List[str] = [
        f"DIFF SUMMARY | files={report.total_files} +{report.total_added} -{report.total_removed}"
    ]
    if report.risk_flags:
        lines.append("RISKS: " + ", ".join(report.risk_flags))
    lines.append("-" * min(width, 56))

    for item in report.files:
        tag = f" [{','.join(item.flags)}]" if item.flags else ""
        stat = "binary" if item.binary else f"+{item.added}/-{item.removed}"
        lines.append(f"[{item.status[:3].upper()}] {item.path} ({stat}){tag}")
        if show_preview and item.preview and "lockfile" not in item.flags:
            for p_line in item.preview:
                lines.extend(_wrap_line(p_line, width))
    return "\n".join(lines)


def render_markdown(report: DiffReport, width: int = 56, show_preview: bool = True) -> str:
    if report.total_files == 0:
        return "_No changes detected._"

    lines: List[str] = [
        f"### Diff Digest (`{report.total_files}` files, `+{report.total_added}` / `-{report.total_removed}`)"
    ]
    if report.risk_flags:
        lines.append("")
        lines.append("**Attention:** " + ", ".join(f"`{flag}`" for flag in report.risk_flags))

    lines.append("")
    for item in report.files:
        stat = "binary" if item.binary else f"+{item.added}/-{item.removed}"
        flags = f" · flags: {', '.join(item.flags)}" if item.flags else ""
        lines.append(f"- **`{item.path}`** ({item.status}, `{stat}`{flags})")
        if show_preview and item.preview and "lockfile" not in item.flags:
            snippet: List[str] = []
            for p_line in item.preview:
                snippet.extend(_wrap_line(p_line, width))
            lines.append("  ```diff")
            lines.extend(f"  {s}" for s in snippet)
            lines.append("  ```")
    return "\n".join(lines)


def read_git_diff(repo: str, staged: bool, rev_range: Optional[str]) -> str:
    cmd = ["git", "-C", repo, "diff", "--no-color"]
    if staged:
        cmd.append("--cached")
    if rev_range:
        cmd.append(rev_range)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"git diff exited with code {proc.returncode}")
    return proc.stdout


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Format git diff into a narrow, mobile-friendly review digest."
    )
    parser.add_argument("--repo", default=".", help="Path to git repository (default: current dir)")
    parser.add_argument("--staged", action="store_true", help="Inspect staged changes (--cached)")
    parser.add_argument("--range", dest="rev_range", help="Optional git revision range, e.g. HEAD~1..HEAD")
    parser.add_argument("--stdin", action="store_true", help="Read unified diff from standard input")
    parser.add_argument("--width", type=int, default=56, help="Max wrap width for mobile screens (default: 56)")
    parser.add_argument("--max-lines", type=int, default=12, help="Max preview lines per file (default: 12)")
    parser.add_argument("--no-preview", action="store_true", help="Show file summary only without hunk lines")
    parser.add_argument("--format", choices=("text", "markdown", "json"), default="text", help="Output format")
    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    args = build_parser().parse_args(list(argv) if argv is not None else None)
    try:
        diff_text = sys.stdin.read() if args.stdin else read_git_diff(args.repo, args.staged, args.rev_range)
    except RuntimeError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    report = parse_unified_diff(diff_text, max_preview_lines=max(0, args.max_lines))
    if args.format == "json":
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    elif args.format == "markdown":
        print(render_markdown(report, width=args.width, show_preview=not args.no_preview))
    else:
        print(render_text(report, width=args.width, show_preview=not args.no_preview))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
