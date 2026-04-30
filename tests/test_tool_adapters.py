from __future__ import annotations

from collections.abc import Sequence

from world_weaver_ide.command_runner import CommandResult
from world_weaver_ide.config import AppSettings, load_settings
from world_weaver_ide.tool_adapters import run_model_connection_test


class FakeRunner:
    def __init__(self, returncodes: list[int] | None = None) -> None:
        self.calls: list[tuple[str, ...]] = []
        self.cwd_calls: list[str | None] = []
        self.returncodes = returncodes or [0, 0]

    def run(self, command: Sequence[str], *, timeout_seconds: int | None = None, cwd=None) -> CommandResult:
        self.calls.append(tuple(command))
        self.cwd_calls.append(str(cwd) if cwd else None)
        returncode = self.returncodes[min(len(self.calls) - 1, len(self.returncodes) - 1)]
        return CommandResult(
            command=tuple(command),
            returncode=returncode,
            stdout="ok" if returncode == 0 else "",
            stderr="" if returncode == 0 else "failed",
            duration_ms=1,
        )


def test_test_model_connection_calls_worldweaver_commands_and_saves_selection(tmp_path):
    settings = AppSettings()
    settings.tools["world_weaver"].executable = "newsroom"
    settings.tools["world_weaver"].working_directory = "/tmp/world-weaver"
    runner = FakeRunner()

    result = run_model_connection_test(
        settings=settings,
        runner=runner,
        provider="openai",
        model="gpt-4.1",
        config_dir=tmp_path,
    )

    assert result.ok is True
    assert runner.calls[0][-5:] == ("set-llm-provider", "--provider", "openai", "--model", "gpt-4.1")
    assert runner.calls[1][-3:] == ("test-llm-connection", "--model", "gpt-4.1")
    assert runner.cwd_calls == ["/tmp/world-weaver", "/tmp/world-weaver"]

    loaded = load_settings(tmp_path)
    assert loaded.current_provider == "openai"
    assert loaded.current_model == "gpt-4.1"


def test_test_model_connection_skips_connection_test_when_provider_save_fails(tmp_path):
    settings = AppSettings()
    runner = FakeRunner(returncodes=[1, 0])

    result = run_model_connection_test(
        settings=settings,
        runner=runner,
        provider="openai",
        model="gpt-4.1",
        config_dir=tmp_path,
    )

    assert result.ok is False
    assert len(runner.calls) == 1
    assert runner.calls[0][-5:] == ("set-llm-provider", "--provider", "openai", "--model", "gpt-4.1")
    assert result.test_connection.returncode == 130
