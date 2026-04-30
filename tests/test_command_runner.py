from __future__ import annotations

from world_weaver_ide.command_runner import SubprocessCommandRunner


def test_subprocess_runner_captures_stdout_stderr_and_returncode():
    runner = SubprocessCommandRunner()

    result = runner.run(
        [
            "python",
            "-c",
            "import sys; print('hello'); print('bad', file=sys.stderr); sys.exit(3)",
        ]
    )

    assert result.command[0] == "python"
    assert result.returncode == 3
    assert result.stdout.strip() == "hello"
    assert result.stderr.strip() == "bad"
    assert result.duration_ms >= 0
    assert result.ok is False


def test_subprocess_runner_reports_missing_command():
    runner = SubprocessCommandRunner()

    result = runner.run(["definitely-not-a-real-command"])

    assert result.returncode == 127
    assert result.stderr
