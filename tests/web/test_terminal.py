"""Opens a whitelisted demo command in a local Ghostty window."""

from __future__ import annotations

import pytest

from presentation.actions import ROOT, ActionError, terminal_command

PERMISSION_CHECK = ("uv run python scripts/check_permissions.py "
                    "--target ci --profile arctiq-finance")


def test_permission_check_opens_in_ghostty_in_the_repository():
    command = terminal_command("check_permissions")
    assert command[:4] == ["open", "-na", "Ghostty", "--args"]
    assert f"--working-directory={ROOT}" in command
    # A login shell finds uv; the window stays open on a shell after the check.
    assert command[-3:-1] == ["/bin/zsh", "-lc"]
    assert command[-1] == f"{PERMISSION_CHECK}; exec /bin/zsh -l"


def test_only_named_commands_can_be_opened():
    with pytest.raises(ActionError):
        terminal_command("rm -rf /")
