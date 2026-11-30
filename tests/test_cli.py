"""Property tests for diagnostic CLI exit codes, JSON mode, and compound overrides."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import yaml

from otif_attribution_ledger.cli import (
    EXIT_CLEAN,
    EXIT_MISATTRIBUTION_ALERT,
    EXIT_RUNTIME_ERROR,
    main,
)
from tests.test_config import _valid_raw


class TestCli(unittest.TestCase):
    def _write_policy(self, tmp: str) -> Path:
        p = Path(tmp) / "p.yaml"
        p.write_text(yaml.safe_dump(_valid_raw()), encoding="utf-8")
        return p

    def test_cli_returns_exit_code_1_on_missing_policy(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["audit", "--policy", "/missing/file.yaml"])
        self.assertEqual(code, EXIT_RUNTIME_ERROR)
        self.assertIn("Validation error", err.getvalue())

    def test_cli_returns_exit_code_1_on_negative_carrier_scale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write_policy(tmp)
            err = io.StringIO()
            with redirect_stderr(err):
                code = main(["audit", "--policy", str(p), "--carrier-scale", "-1.0"])
            self.assertEqual(code, EXIT_RUNTIME_ERROR)

    def test_cli_returns_exit_code_1_on_invalid_compound_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write_policy(tmp)
            err = io.StringIO()
            with redirect_stderr(err):
                code = main(["audit", "--policy", str(p), "--compound-policy", "invalid"])
            self.assertEqual(code, EXIT_RUNTIME_ERROR)

    def test_cli_returns_exit_code_2_when_wrongful_blame_exceeds_alert_threshold(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write_policy(tmp)
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["audit", "--policy", str(p)])
            self.assertEqual(code, EXIT_MISATTRIBUTION_ALERT)
            self.assertIn("MISATTRIBUTION_ALERT", out.getvalue())

    def test_cli_returns_exit_code_0_when_carrier_disruption_is_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write_policy(tmp)
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["audit", "--policy", str(p), "--carrier-scale", "0.0"])
            self.assertEqual(code, EXIT_CLEAN)
            self.assertIn("Verdict: CLEAN", out.getvalue())

    def test_cli_json_flag_emits_valid_json_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write_policy(tmp)
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["audit", "--policy", str(p), "--json"])
            self.assertEqual(code, EXIT_MISATTRIBUTION_ALERT)
            data = json.loads(out.getvalue())
            self.assertIn("wrongful_chargeback_usd", data)
            self.assertIn("compound_miss_share_pct", data)

    def test_cli_table_prints_all_four_miss_categories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write_policy(tmp)
            out = io.StringIO()
            with redirect_stdout(out):
                main(["audit", "--policy", str(p)])
            txt = out.getvalue()
            for lbl in (
                "Supplier Only",
                "Carrier Only",
                "DC Dock Backlog",
                "Compound Multi-Cause",
            ):
                self.assertIn(lbl, txt)

    def test_cli_compound_policy_override_updates_printed_policy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write_policy(tmp)
            out = io.StringIO()
            with redirect_stdout(out):
                main(["audit", "--policy", str(p), "--compound-policy", "strict_supplier"])
            self.assertIn("Policy: strict_supplier", out.getvalue())

    def test_cli_exclude_compound_policy_executes_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = self._write_policy(tmp)
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["audit", "--policy", str(p), "--compound-policy", "exclude", "--json"])
            self.assertEqual(code, EXIT_MISATTRIBUTION_ALERT)
            data = json.loads(out.getvalue())
            self.assertEqual(data["compound_policy"], "exclude")

    def test_cli_default_policy_50k_is_deterministic_json(self) -> None:
        out1, out2 = io.StringIO(), io.StringIO()
        with redirect_stdout(out1):
            main(["audit", "--policy", "config/default_policy.yaml", "--json"])
        with redirect_stdout(out2):
            main(["audit", "--policy", "config/default_policy.yaml", "--json"])
        self.assertEqual(out1.getvalue(), out2.getvalue())


if __name__ == "__main__":
    unittest.main()
