"""Tests for SecurityPolicy and Telegram user whitelist."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from termux_agent.config import SecuritySettings
from termux_agent.security import CommandDecision, SecurityPolicy, is_telegram_user_allowed


class SecurityTests(unittest.TestCase):
    def test_allowlisted_command_passes_in_safe_and_confirm_modes(self) -> None:
        policy = SecurityPolicy(SecuritySettings(mode="safe"))
        res = policy.evaluate_command("ls -la && pwd")
        self.assertEqual(res.decision, CommandDecision.ALLOW)

    def test_non_allowlisted_command_behavior(self) -> None:
        safe_policy = SecurityPolicy(SecuritySettings(mode="safe"))
        self.assertEqual(safe_policy.evaluate_command("rm temp.txt").decision, CommandDecision.DENY)

        confirm_policy = SecurityPolicy(SecuritySettings(mode="confirm"))
        self.assertEqual(confirm_policy.evaluate_command("rm temp.txt").decision, CommandDecision.CONFIRM)

        unrestricted_policy = SecurityPolicy(SecuritySettings(mode="unrestricted"))
        self.assertEqual(unrestricted_policy.evaluate_command("rm temp.txt").decision, CommandDecision.ALLOW)

    def test_catastrophic_commands_always_denied(self) -> None:
        policy = SecurityPolicy(SecuritySettings(mode="unrestricted"))
        self.assertEqual(policy.evaluate_command("rm -rf /").decision, CommandDecision.DENY)
        self.assertEqual(policy.evaluate_command("rm -rf /*").decision, CommandDecision.DENY)
        self.assertEqual(policy.evaluate_command("rm -rf ~").decision, CommandDecision.DENY)
        self.assertEqual(policy.evaluate_command("rm -rf $HOME").decision, CommandDecision.DENY)
        self.assertEqual(policy.evaluate_command("dd if=/dev/zero of=/dev/sda").decision, CommandDecision.DENY)
        # Non-root deletion should still be allowed in unrestricted mode
        self.assertEqual(policy.evaluate_command("rm -rf /tmp/demo_dir").decision, CommandDecision.ALLOW)

    def test_subshell_requires_confirmation(self) -> None:
        policy = SecurityPolicy(SecuritySettings(mode="confirm"))
        res = policy.evaluate_command("echo $(whoami)")
        self.assertEqual(res.decision, CommandDecision.CONFIRM)

    def test_allowed_paths_sandbox(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            inside = root / "notes.txt"
            outside = root.parent / "secret.txt"
            policy = SecurityPolicy(SecuritySettings(allowed_paths=[str(root)]))
            self.assertEqual(policy.check_path("notes.txt", root), inside)
            with self.assertRaises(PermissionError):
                policy.check_path(outside, root)

    def test_telegram_whitelist_deny_by_default(self) -> None:
        self.assertFalse(is_telegram_user_allowed(12345, []))
        self.assertFalse(is_telegram_user_allowed(99999, [12345]))
        self.assertTrue(is_telegram_user_allowed(12345, [12345, 67890]))


if __name__ == "__main__":
    unittest.main()
