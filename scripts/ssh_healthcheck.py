#!/usr/bin/env python3
"""ssh_healthcheck.py — Audit SSH client config for long-running remote coding sessions.

Read-only tool: inspects ~/.ssh/config (or --config <path>) for keep-alive and
connection-multiplexing settings. Never reads SSH private keys.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional


@dataclass
class CheckResult:
    setting: str
    status: str  # "ok" | "warn"
    current: Optional[str]
    recommendation: str


def parse_ssh_config(text: str, target_host: str = "*") -> Dict[str, str]:
    """Extract effective key-value options for a host block plus wildcard '*'."""
    blocks: Dict[str, Dict[str, str]] = {}
    current_hosts: List[str] = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) < 2:
            continue
        key, value = parts[0].lower(), parts[1].strip()
        if key == "host":
            current_hosts = value.split()
            for host in current_hosts:
                blocks.setdefault(host, {})
            continue
        for host in current_hosts:
            blocks[host].setdefault(key, value)

    merged: Dict[str, str] = {}
    if target_host in blocks:
        merged.update(blocks[target_host])
    if "*" in blocks:
        for k, v in blocks["*"].items():
            merged.setdefault(k, v)
    return merged


def audit_config(options: Dict[str, str]) -> List[CheckResult]:
    results: List[CheckResult] = []

    sai = options.get("serveraliveinterval")
    sai_ok = sai is not None and sai.isdigit() and 15 <= int(sai) <= 60
    results.append(
        CheckResult(
            setting="ServerAliveInterval",
            status="ok" if sai_ok else "warn",
            current=sai,
            recommendation="Set 30 (seconds) so NAT gateways do not drop idle remote sessions.",
        )
    )

    sac = options.get("serveralivecountmax")
    sac_ok = sac is not None and sac.isdigit() and 3 <= int(sac) <= 10
    results.append(
        CheckResult(
            setting="ServerAliveCountMax",
            status="ok" if sac_ok else "warn",
            current=sac,
            recommendation="Set 3-6 to tolerate brief mobile/Wi-Fi packet loss before dropping.",
        )
    )

    cm = options.get("controlmaster")
    cm_ok = cm is not None and cm.lower() in {"auto", "yes"}
    results.append(
        CheckResult(
            setting="ControlMaster",
            status="ok" if cm_ok else "warn",
            current=cm,
            recommendation="Set auto to multiplex extra terminals/git checks over one SSH tunnel.",
        )
    )

    cp = options.get("controlpersist")
    cp_ok = cp is not None and cp.lower() not in {"no", "0"}
    results.append(
        CheckResult(
            setting="ControlPersist",
            status="ok" if cp_ok else "warn",
            current=cp,
            recommendation="Set 10m so reconnecting from laptop or mobile feels instant.",
        )
    )

    io_opt = options.get("identitiesonly")
    io_ok = io_opt is not None and io_opt.lower() == "yes"
    results.append(
        CheckResult(
            setting="IdentitiesOnly",
            status="ok" if io_ok else "warn",
            current=io_opt,
            recommendation="Set yes to avoid 'Too many authentication failures' when many keys exist.",
        )
    )
    return results


def recommended_snippet(host_alias: str = "devbox") -> str:
    return (
        f"Host {host_alias}\n"
        "  HostName YOUR_SERVER_IP_OR_DOMAIN\n"
        "  User dev\n"
        "  ServerAliveInterval 30\n"
        "  ServerAliveCountMax 5\n"
        "  TCPKeepAlive yes\n"
        "  ControlMaster auto\n"
        "  ControlPath ~/.ssh/cm-%r@%h:%p\n"
        "  ControlPersist 10m\n"
        "  IdentitiesOnly yes\n"
    )


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit SSH config for resilient remote Claude Code / Linux coding sessions."
    )
    parser.add_argument(
        "--config",
        default=str(Path.home() / ".ssh" / "config"),
        help="Path to SSH config file (default: ~/.ssh/config)",
    )
    parser.add_argument("--host", default="*", help="Host alias in SSH config to evaluate (default: *)")
    parser.add_argument("--snippet", action="store_true", help="Print a recommended SSH config block")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.snippet:
        print(recommended_snippet("devbox" if args.host == "*" else args.host))
        return 0

    cfg_path = Path(args.config)
    text = cfg_path.read_text(encoding="utf-8") if cfg_path.exists() else ""
    options = parse_ssh_config(text, target_host=args.host)
    checks = audit_config(options)

    if args.as_json:
        print(
            json.dumps(
                {
                    "config_exists": cfg_path.exists(),
                    "host": args.host,
                    "checks": [asdict(c) for c in checks],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if not cfg_path.exists():
        print(f"Note: {cfg_path} does not exist yet. Run with --snippet to generate a starter block.\n")

    for c in checks:
        marker = "[OK]  " if c.status == "ok" else "[WARN]"
        cur = c.current if c.current is not None else "(unset)"
        print(f"{marker} {c.setting}: {cur}")
        if c.status != "ok":
            print(f"       -> {c.recommendation}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
