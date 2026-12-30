import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import mobile_diff  # noqa: E402
import ssh_healthcheck  # noqa: E402


SAMPLE_DIFF = """diff --git a/app/router.py b/app/router.py
index 1111111..2222222 100644
--- a/app/router.py
+++ b/app/router.py
@@ -10,3 +10,5 @@ def route(cost):
-    return "api"
+    if cost > 30:
+        return "seat"
+    return "api"
diff --git a/.env.production b/.env.production
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/.env.production
@@ -0,0 +1,2 @@
+APP_ENV=prod
+API_KEY="example_placeholder_not_real_12345"
"""


class TestMobileDiff(unittest.TestCase):
    def test_parse_counts_and_risk_flags(self) -> None:
        report = mobile_diff.parse_unified_diff(SAMPLE_DIFF)
        self.assertEqual(report.total_files, 2)
        self.assertEqual(report.total_added, 5)
        self.assertEqual(report.total_removed, 1)
        self.assertIn("sensitive-path:.env.production", report.risk_flags)
        self.assertIn("possible-secret:.env.production", report.risk_flags)

    def test_render_text_and_markdown_wrap(self) -> None:
        report = mobile_diff.parse_unified_diff(SAMPLE_DIFF)
        text_out = mobile_diff.render_text(report, width=40)
        md_out = mobile_diff.render_markdown(report, width=40)
        self.assertIn("DIFF SUMMARY | files=2 +5 -1", text_out)
        self.assertIn("app/router.py", md_out)
        self.assertIn("```diff", md_out)

    def test_cli_stdin_json(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "mobile_diff.py"), "--stdin", "--format", "json"],
            input=SAMPLE_DIFF,
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout)
        self.assertEqual(data["total_files"], 2)
        self.assertEqual(data["total_added"], 5)


class TestSshHealthcheck(unittest.TestCase):
    def test_audit_passes_for_complete_config(self) -> None:
        cfg = ssh_healthcheck.recommended_snippet("devbox")
        opts = ssh_healthcheck.parse_ssh_config(cfg, target_host="devbox")
        checks = ssh_healthcheck.audit_config(opts)
        self.assertTrue(all(c.status == "ok" for c in checks))

    def test_audit_warns_for_empty_config(self) -> None:
        opts = ssh_healthcheck.parse_ssh_config("", target_host="devbox")
        checks = ssh_healthcheck.audit_config(opts)
        self.assertTrue(all(c.status == "warn" for c in checks))

    def test_cli_json_on_temp_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config"
            cfg_path.write_text("Host devbox\n  ServerAliveInterval 30\n", encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts" / "ssh_healthcheck.py"),
                    "--config",
                    str(cfg_path),
                    "--host",
                    "devbox",
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["config_exists"])
            by_name = {c["setting"]: c["status"] for c in payload["checks"]}
            self.assertEqual(by_name["ServerAliveInterval"], "ok")
            self.assertEqual(by_name["ControlMaster"], "warn")


if __name__ == "__main__":
    unittest.main()
