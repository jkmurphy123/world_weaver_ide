from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from world_weaver_ide.command_runner import CommandResult
from world_weaver_ide.commands import (
    build_command_argv,
    command_default_values,
    execute_command,
    load_command_catalog,
)
from world_weaver_ide.config import AppSettings


class FakeRunner:
    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.calls: list[tuple[str, ...]] = []
        self.cwd_calls: list[str | None] = []

    def run(self, command: Sequence[str], *, timeout_seconds: int | None = None, cwd=None) -> CommandResult:
        self.calls.append(tuple(command))
        self.cwd_calls.append(str(cwd) if cwd else None)
        return CommandResult(
            command=tuple(command),
            returncode=self.returncode,
            stdout=self.stdout,
            stderr=self.stderr,
            duration_ms=1,
        )


def find_node_by_id(nodes, node_id: str):
    for node in nodes:
        if node.id == node_id:
            return node
        match = find_node_by_id(node.children, node_id)
        if match is not None:
            return match
    return None


def test_load_command_catalog_from_repo_config():
    catalog = load_command_catalog(path=Path("/home/ubuntu/projects/world_weaver_ide/config/commands.json"))
    ids = [tool.id for tool in catalog.tools]
    assert "world_weaver" in ids
    assert "worldcodex" in ids
    assert "storycodex" in ids


def test_build_command_argv_generate_news():
    catalog = load_command_catalog(path=Path("/home/ubuntu/projects/world_weaver_ide/config/commands.json"))
    generate_news = catalog.tools[0].children[0].children[0]
    settings = AppSettings()
    settings.tools["world_weaver"].executable = "newsroom"

    argv = build_command_argv(
        generate_news,
        {"date": "2026-04-30", "body_words": 500},
        settings,
    )

    assert argv[0].endswith("newsroom")
    assert argv[1:] == (
        "generate-news",
        "--date",
        "2026-04-30",
        "--body-words",
        "500",
    )


def test_build_command_argv_omits_false_bool_flag():
    catalog = load_command_catalog(path=Path("/home/ubuntu/projects/world_weaver_ide/config/commands.json"))
    update_world = catalog.tools[0].children[0].children[2]
    settings = AppSettings()
    settings.tools["world_weaver"].executable = "newsroom"

    argv = build_command_argv(
        update_world,
        {"date": "2026-04-30", "apply": False},
        settings,
    )

    assert "--apply" not in argv


def test_execute_command_uses_tool_cwd_and_returns_result():
    catalog = load_command_catalog(path=Path("/home/ubuntu/projects/world_weaver_ide/config/commands.json"))
    test_conn = catalog.tools[0].children[1].children[1]
    settings = AppSettings()
    settings.tools["world_weaver"].executable = "newsroom"
    settings.tools["world_weaver"].working_directory = "/home/ubuntu/projects/world_weaver"
    runner = FakeRunner(returncode=0, stdout="OK")
    values = command_default_values(test_conn)
    values["model"] = "mock-world-architect-v1"

    execution = execute_command(test_conn, values, settings, runner)

    assert execution.result.ok is True
    assert len(runner.calls) == 1
    assert runner.calls[0][0].endswith("newsroom")
    assert runner.calls[0][1:] == ("test-llm-connection", "--model", "mock-world-architect-v1")
    assert runner.cwd_calls == ["/home/ubuntu/projects/world_weaver"]


def test_build_command_argv_handles_positional_and_current_world_binding():
    catalog = load_command_catalog(path=Path("/home/ubuntu/projects/world_weaver_ide/config/commands.json"))
    worldcodex = [tool for tool in catalog.tools if tool.id == "worldcodex"][0]
    patch_preview = worldcodex.children[2].children[1]
    settings = AppSettings()
    settings.current_world = "titan-osa"
    settings.tools["worldcodex"].executable = "world"

    values = command_default_values(patch_preview, settings)
    values["patch_file"] = "/tmp/demo_patch.json"
    argv = build_command_argv(patch_preview, values, settings)

    assert argv[0].endswith("world")
    assert argv[1:] == (
        "patch",
        "preview",
        "titan-osa",
        "/tmp/demo_patch.json",
    )


def test_storycodex_command_argv_uses_world_binding_and_bool_flags():
    catalog = load_command_catalog(path=Path("/home/ubuntu/projects/world_weaver_ide/config/commands.json"))
    node = find_node_by_id(catalog.tools, "storycodex.propose_world_patch")
    assert node is not None

    settings = AppSettings()
    settings.current_world = "titan-osa"
    settings.tools["storycodex"].executable = "storycodex"

    values = command_default_values(node, settings)
    values["scene"] = 3
    values["preview"] = True
    argv = build_command_argv(node, values, settings)

    assert argv == (
        "storycodex",
        "propose-world-patch",
        "--root",
        ".",
        "--scene",
        "3",
        "--input",
        "draft",
        "--preview",
        "--world",
        "titan-osa",
    )
