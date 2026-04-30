from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .command_runner import CommandResult, Runner
from .config import AppSettings, WorldInfo, discover_worlds, save_settings, update_selection


@dataclass(frozen=True)
class ModelTestResult:
    set_provider: CommandResult
    test_connection: CommandResult

    @property
    def ok(self) -> bool:
        return self.set_provider.ok and self.test_connection.ok


def list_worlds(settings: AppSettings) -> list[WorldInfo]:
    return discover_worlds(settings.world_roots)


def run_model_connection_test(
    *,
    settings: AppSettings,
    runner: Runner,
    provider: str,
    model: str,
    config_dir,
    timeout_seconds: int = 60,
) -> ModelTestResult:
    update_selection(settings, provider=provider, model=model)
    save_settings(settings, config_dir)
    newsroom = resolve_executable(settings.tool_executable("world_weaver"))
    cwd = settings.tool_working_directory("world_weaver") or None
    set_result = runner.run(
        [newsroom, "set-llm-provider", "--provider", provider, "--model", model],
        timeout_seconds=timeout_seconds,
        cwd=cwd,
    )
    if not set_result.ok:
        return ModelTestResult(set_provider=set_result, test_connection=skipped_result([newsroom, "test-llm-connection", "--model", model]))
    test_result = runner.run(
        [newsroom, "test-llm-connection", "--model", model],
        timeout_seconds=timeout_seconds,
        cwd=cwd,
    )
    return ModelTestResult(set_provider=set_result, test_connection=test_result)


def skipped_result(command: Sequence[str]) -> CommandResult:
    return CommandResult(
        command=tuple(command),
        returncode=130,
        stdout="",
        stderr="Skipped because provider selection failed.",
        duration_ms=0,
    )


def resolve_executable(executable: str) -> str:
    if Path(executable).exists():
        return executable
    resolved = shutil.which(executable)
    if resolved:
        return resolved
    fallback = Path("/home/ubuntu/projects/world_weaver/.venv/bin") / executable
    if fallback.exists():
        return str(fallback)
    return executable
