from __future__ import annotations

import json
import shlex
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .command_runner import CommandResult, Runner
from .config import AppSettings
from .tool_adapters import resolve_executable

SUPPORTED_PARAM_TYPES = {"string", "int", "date", "bool", "select"}


@dataclass
class CommandParameter:
    name: str
    flag: str
    type: str = "string"
    positional: bool = False
    source: str = ""
    required: bool = False
    default: Any = None
    options: list[str] = field(default_factory=list)
    description: str = ""

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "CommandParameter":
        param_type = str(payload.get("type", "string"))
        if param_type not in SUPPORTED_PARAM_TYPES:
            raise ValueError(f"Unsupported parameter type: {param_type}")
        options = payload.get("options", [])
        return cls(
            name=str(payload["name"]),
            flag=str(payload["flag"]),
            type=param_type,
            positional=bool(payload.get("positional", False)),
            source=str(payload.get("source", "")),
            required=bool(payload.get("required", False)),
            default=payload.get("default"),
            options=[str(item) for item in options] if isinstance(options, list) else [],
            description=str(payload.get("description", "")),
        )


@dataclass
class CommandNode:
    id: str
    label: str
    description: str = ""
    command: list[str] = field(default_factory=list)
    parameters: list[CommandParameter] = field(default_factory=list)
    children: list["CommandNode"] = field(default_factory=list)
    hidden: bool = False
    deprecated: bool = False
    working_directory: str = ""
    timeout_seconds: int = 120
    tool_id: str = ""

    @property
    def runnable(self) -> bool:
        return bool(self.command)

    @classmethod
    def from_dict(cls, payload: dict[str, Any], *, tool_id: str = "") -> "CommandNode":
        parameters_raw = payload.get("parameters", [])
        children_raw = payload.get("children", [])
        parameters = [
            CommandParameter.from_dict(item)
            for item in parameters_raw
            if isinstance(item, dict)
        ]
        children = [
            CommandNode.from_dict(item, tool_id=tool_id)
            for item in children_raw
            if isinstance(item, dict)
        ]
        return cls(
            id=str(payload["id"]),
            label=str(payload.get("label", payload["id"])),
            description=str(payload.get("description", "")),
            command=[str(item) for item in payload.get("command", [])]
            if isinstance(payload.get("command", []), list)
            else [],
            parameters=parameters,
            children=children,
            hidden=bool(payload.get("hidden", False)),
            deprecated=bool(payload.get("deprecated", False)),
            working_directory=str(payload.get("working_directory", "")),
            timeout_seconds=int(payload.get("timeout_seconds", 120)),
            tool_id=tool_id,
        )


@dataclass
class CommandCatalog:
    tools: list[CommandNode]

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "CommandCatalog":
        tools_raw = payload.get("tools", [])
        if not isinstance(tools_raw, list):
            raise ValueError("Command catalog must contain a 'tools' list")
        tools = [
            CommandNode.from_dict(item, tool_id=str(item.get("id", "")))
            for item in tools_raw
            if isinstance(item, dict)
        ]
        return cls(tools=tools)

    def to_dict(self) -> dict[str, Any]:
        return {"tools": [to_dict_node(tool) for tool in self.tools]}


@dataclass(frozen=True)
class CommandExecution:
    argv: tuple[str, ...]
    cwd: str | None
    result: CommandResult


def to_dict_node(node: CommandNode) -> dict[str, Any]:
    payload = asdict(node)
    payload.pop("tool_id", None)
    return payload


def default_commands_path(config_dir: Path) -> Path:
    return config_dir / "commands.json"


def load_command_catalog(path: Path) -> CommandCatalog:
    if not path.exists():
        catalog = default_command_catalog()
        save_command_catalog(catalog, path)
        return catalog
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object at {path}")
    return CommandCatalog.from_dict(payload)


def save_command_catalog(catalog: CommandCatalog, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(catalog.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def default_command_catalog() -> CommandCatalog:
    return CommandCatalog.from_dict(
        {
            "tools": [
                {
                    "id": "world_weaver",
                    "label": "WorldWeaver",
                    "children": [
                        {
                            "id": "world_weaver.news",
                            "label": "News",
                            "children": [
                                {
                                    "id": "world_weaver.generate_news",
                                    "label": "Generate News",
                                    "description": "Generate and store a daily story batch.",
                                    "command": ["generate-news"],
                                    "parameters": [
                                        {"name": "date", "flag": "--date", "type": "date", "required": True},
                                        {"name": "body_words", "flag": "--body-words", "type": "int"},
                                    ],
                                },
                                {
                                    "id": "world_weaver.propose_world_patch",
                                    "label": "Propose World Patch",
                                    "description": "Generate a worldcodex.patch.v1 proposal from the story batch.",
                                    "command": ["propose-world-patch"],
                                    "parameters": [
                                        {"name": "date", "flag": "--date", "type": "date", "required": True}
                                    ],
                                },
                                {
                                    "id": "world_weaver.update_world",
                                    "label": "Update World",
                                    "description": "Validate and preview or apply a WorldCodex patch.",
                                    "command": ["update-world"],
                                    "parameters": [
                                        {"name": "date", "flag": "--date", "type": "date", "required": True},
                                        {"name": "apply", "flag": "--apply", "type": "bool"},
                                    ],
                                },
                            ],
                        },
                        {
                            "id": "world_weaver.llm",
                            "label": "LLM",
                            "children": [
                                {
                                    "id": "world_weaver.set_llm_provider",
                                    "label": "Set LLM Provider",
                                    "description": "Persist LLM provider + model in WorldWeaver .env.",
                                    "command": ["set-llm-provider"],
                                    "parameters": [
                                        {
                                            "name": "provider",
                                            "flag": "--provider",
                                            "type": "select",
                                            "required": True,
                                            "options": ["mock", "openai"],
                                        },
                                        {
                                            "name": "model",
                                            "flag": "--model",
                                            "type": "string",
                                            "required": False,
                                        },
                                    ],
                                },
                                {
                                    "id": "world_weaver.test_llm_connection",
                                    "label": "Test LLM Connection",
                                    "description": "Validate provider/model connectivity.",
                                    "command": ["test-llm-connection"],
                                    "parameters": [
                                        {"name": "model", "flag": "--model", "type": "string", "required": False}
                                    ],
                                },
                            ],
                        },
                    ],
                },
                {
                    "id": "worldcodex",
                    "label": "WorldCodex",
                    "children": [
                        {
                            "id": "worldcodex.worlds",
                            "label": "Worlds",
                            "children": [
                                {
                                    "id": "worldcodex.init",
                                    "label": "Create World",
                                    "description": "Initialize a new world folder.",
                                    "command": ["init"],
                                    "parameters": [
                                        {
                                            "name": "world",
                                            "flag": "",
                                            "type": "string",
                                            "required": True,
                                            "positional": True,
                                            "source": "current_world",
                                        },
                                        {"name": "title", "flag": "--title", "type": "string", "required": False},
                                    ],
                                },
                                {
                                    "id": "worldcodex.validate",
                                    "label": "Validate World",
                                    "description": "Run world structure and schema checks.",
                                    "command": ["validate"],
                                    "parameters": [
                                        {
                                            "name": "world",
                                            "flag": "",
                                            "type": "string",
                                            "required": True,
                                            "positional": True,
                                            "source": "current_world",
                                        }
                                    ],
                                },
                                {
                                    "id": "worldcodex.build",
                                    "label": "Build Index",
                                    "description": "Rebuild graph and indexes for a world.",
                                    "command": ["build"],
                                    "parameters": [
                                        {
                                            "name": "world",
                                            "flag": "",
                                            "type": "string",
                                            "required": True,
                                            "positional": True,
                                            "source": "current_world",
                                        }
                                    ],
                                },
                            ],
                        },
                        {
                            "id": "worldcodex.exports",
                            "label": "Exports",
                            "children": [
                                {
                                    "id": "worldcodex.export_story",
                                    "label": "Export Story Context",
                                    "description": "Export world context for StoryCodex.",
                                    "command": ["export"],
                                    "parameters": [
                                        {"name": "world", "flag": "", "type": "string", "required": True, "positional": True, "source": "current_world"},
                                        {"name": "context", "flag": "", "type": "string", "required": True, "positional": True, "default": "story-context"},
                                        {"name": "character", "flag": "--character", "type": "string"},
                                        {"name": "location", "flag": "--location", "type": "string"},
                                        {"name": "faction", "flag": "--faction", "type": "string"},
                                    ],
                                },
                                {
                                    "id": "worldcodex.export_news",
                                    "label": "Export News Context",
                                    "description": "Export world context for WorldWeaver newsroom.",
                                    "command": ["export"],
                                    "parameters": [
                                        {"name": "world", "flag": "", "type": "string", "required": True, "positional": True, "source": "current_world"},
                                        {"name": "context", "flag": "", "type": "string", "required": True, "positional": True, "default": "news-context"}
                                    ],
                                },
                            ],
                        },
                        {
                            "id": "worldcodex.patches",
                            "label": "Patches",
                            "children": [
                                {
                                    "id": "worldcodex.patch_validate",
                                    "label": "Validate Patch",
                                    "description": "Validate a worldcodex.patch.v1 file against the target world.",
                                    "command": ["patch", "validate"],
                                    "parameters": [
                                        {"name": "world", "flag": "", "type": "string", "required": True, "positional": True, "source": "current_world"},
                                        {"name": "patch_file", "flag": "", "type": "string", "required": True, "positional": True},
                                    ],
                                },
                                {
                                    "id": "worldcodex.patch_preview",
                                    "label": "Preview Patch",
                                    "description": "Preview patch effects without applying canon changes.",
                                    "command": ["patch", "preview"],
                                    "parameters": [
                                        {"name": "world", "flag": "", "type": "string", "required": True, "positional": True, "source": "current_world"},
                                        {"name": "patch_file", "flag": "", "type": "string", "required": True, "positional": True},
                                    ],
                                },
                                {
                                    "id": "worldcodex.patch_apply",
                                    "label": "Apply Patch",
                                    "description": "Apply a validated patch to the selected world.",
                                    "command": ["patch", "apply"],
                                    "parameters": [
                                        {"name": "world", "flag": "", "type": "string", "required": True, "positional": True, "source": "current_world"},
                                        {"name": "patch_file", "flag": "", "type": "string", "required": True, "positional": True},
                                    ],
                                },
                            ],
                        },
                    ],
                },
                {
                    "id": "storycodex",
                    "label": "StoryCodex",
                    "children": [
                        {
                            "id": "storycodex.setup",
                            "label": "Setup",
                            "children": [
                                {
                                    "id": "storycodex.init",
                                    "label": "Init Workspace",
                                    "description": "Initialize StoryCodex defaults and workspace files.",
                                    "command": ["init"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                },
                                {
                                    "id": "storycodex.seed_apply",
                                    "label": "Apply Seeds",
                                    "description": "Merge defaults and seed inputs into resolved story inputs.",
                                    "command": ["seed", "apply"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                },
                                {
                                    "id": "storycodex.world_export",
                                    "label": "Export World Context",
                                    "description": "Export WorldCodex story context into StoryCodex cache.",
                                    "command": ["world", "export"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "context", "flag": "--context", "type": "string", "default": "story-context"},
                                        {"name": "world", "flag": "--world", "type": "string", "source": "current_world"},
                                        {"name": "location", "flag": "--location", "type": "string"},
                                        {"name": "character", "flag": "--character", "type": "string"},
                                        {"name": "faction", "flag": "--faction", "type": "string"},
                                    ],
                                },
                            ],
                        },
                        {
                            "id": "storycodex.plan",
                            "label": "Plan",
                            "children": [
                                {
                                    "id": "storycodex.plan_spine",
                                    "label": "Plan Spine",
                                    "description": "Generate or refresh plot spine from story spec.",
                                    "command": ["plan", "spine"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "model", "flag": "--model", "type": "string"},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                },
                                {
                                    "id": "storycodex.plan_scenes",
                                    "label": "Plan Scenes",
                                    "description": "Generate scenes index for all chapters or one chapter.",
                                    "command": ["plan", "scenes"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "chapter", "flag": "--chapter", "type": "int"},
                                        {"name": "model", "flag": "--model", "type": "string"},
                                        {"name": "world", "flag": "--world", "type": "string", "source": "current_world"},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                },
                                {
                                    "id": "storycodex.plan_beats",
                                    "label": "Plan Beats",
                                    "description": "Generate scene beats for a selected scene id.",
                                    "command": ["plan", "beats"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "scene", "flag": "--scene", "type": "int", "required": True},
                                        {"name": "model", "flag": "--model", "type": "string"},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                },
                                {
                                    "id": "storycodex.build_context",
                                    "label": "Build Context",
                                    "description": "Build scene context packet from planned artifacts and world context.",
                                    "command": ["build-context"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "scene", "flag": "--scene", "type": "int", "required": True},
                                        {"name": "budget", "flag": "--budget", "type": "int", "default": 6500},
                                        {
                                            "name": "resolution",
                                            "flag": "--resolution",
                                            "type": "select",
                                            "default": "auto",
                                            "options": ["auto", "tiny", "medium", "full"],
                                        },
                                        {
                                            "name": "include",
                                            "flag": "--include",
                                            "type": "select",
                                            "default": "all",
                                            "options": ["all", "ringA", "ringB", "ringC"],
                                        },
                                        {"name": "world", "flag": "--world", "type": "string", "source": "current_world"},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                },
                            ],
                        },
                        {
                            "id": "storycodex.write",
                            "label": "Write",
                            "children": [
                                {
                                    "id": "storycodex.write_scene",
                                    "label": "Write Scene",
                                    "description": "Draft scene prose from the context packet.",
                                    "command": ["write", "scene"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "scene", "flag": "--scene", "type": "int", "required": True},
                                        {"name": "model", "flag": "--model", "type": "string"},
                                        {
                                            "name": "length",
                                            "flag": "--length",
                                            "type": "select",
                                            "default": "medium",
                                            "options": ["short", "medium", "long"],
                                        },
                                        {"name": "target_words", "flag": "--target-words", "type": "int"},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                },
                                {
                                    "id": "storycodex.write_diary",
                                    "label": "Write Diary",
                                    "description": "Draft a diary entry style scene output.",
                                    "command": ["write", "diary"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "scene", "flag": "--scene", "type": "int", "required": True},
                                        {"name": "model", "flag": "--model", "type": "string"},
                                        {
                                            "name": "length",
                                            "flag": "--length",
                                            "type": "select",
                                            "default": "medium",
                                            "options": ["short", "medium", "long"],
                                        },
                                        {"name": "target_words", "flag": "--target-words", "type": "int"},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                },
                            ],
                        },
                        {
                            "id": "storycodex.check",
                            "label": "Check",
                            "children": [
                                {
                                    "id": "storycodex.check_continuity",
                                    "label": "Check Continuity",
                                    "description": "Validate scene continuity against beats and locks.",
                                    "command": ["check", "continuity"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "scene", "flag": "--scene", "type": "int", "required": True},
                                        {
                                            "name": "input",
                                            "flag": "--input",
                                            "type": "select",
                                            "default": "draft",
                                            "options": ["draft", "final"],
                                        },
                                        {"name": "model", "flag": "--model", "type": "string"},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                }
                            ],
                        },
                        {
                            "id": "storycodex.world",
                            "label": "World Updates",
                            "children": [
                                {
                                    "id": "storycodex.propose_world_patch",
                                    "label": "Propose World Patch",
                                    "description": "Generate a worldcodex.patch.v1 proposal from a story scene.",
                                    "command": ["propose-world-patch"],
                                    "parameters": [
                                        {"name": "root", "flag": "--root", "type": "string", "default": "."},
                                        {"name": "scene", "flag": "--scene", "type": "int", "required": True},
                                        {
                                            "name": "input",
                                            "flag": "--input",
                                            "type": "select",
                                            "default": "draft",
                                            "options": ["draft", "final"],
                                        },
                                        {"name": "model", "flag": "--model", "type": "string"},
                                        {"name": "preview", "flag": "--preview", "type": "bool"},
                                        {"name": "world", "flag": "--world", "type": "string", "source": "current_world"},
                                        {"name": "force", "flag": "--force", "type": "bool"},
                                    ],
                                }
                            ],
                        },
                    ],
                },
            ]
        }
    )


def command_default_values(node: CommandNode, settings: AppSettings | None = None) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for parameter in node.parameters:
        if parameter.source == "current_world" and settings is not None:
            values[parameter.name] = settings.current_world
            continue
        if parameter.default is not None:
            values[parameter.name] = parameter.default
            continue
        if parameter.type == "bool":
            values[parameter.name] = False
        elif parameter.type == "date":
            values[parameter.name] = ""
        elif parameter.type == "select":
            values[parameter.name] = parameter.options[0] if parameter.options else ""
        else:
            values[parameter.name] = ""
    return values


def build_command_argv(
    node: CommandNode,
    values: dict[str, Any],
    settings: AppSettings,
) -> tuple[str, ...]:
    executable = resolve_executable(settings.tool_executable(node.tool_id))
    base = [executable] + list(node.command)
    for parameter in node.parameters:
        value = values.get(parameter.name)
        if parameter.positional:
            if value is None or str(value).strip() == "":
                if parameter.required:
                    raise ValueError(f"Missing required parameter: {parameter.name}")
                continue
            rendered = str(int(value)) if parameter.type == "int" else str(value)
            base.append(rendered)
            continue
        if parameter.type == "bool":
            if bool(value):
                base.append(parameter.flag)
            continue
        if value is None or str(value).strip() == "":
            if parameter.required:
                raise ValueError(f"Missing required parameter: {parameter.name}")
            continue
        rendered = str(int(value)) if parameter.type == "int" else str(value)
        base.extend([parameter.flag, rendered])
    return tuple(base)


def build_command_preview(argv: tuple[str, ...]) -> str:
    return shlex.join(argv)


def execute_command(
    node: CommandNode,
    values: dict[str, Any],
    settings: AppSettings,
    runner: Runner,
) -> CommandExecution:
    argv = build_command_argv(node, values, settings)
    cwd = node.working_directory or settings.tool_working_directory(node.tool_id) or None
    result = runner.run(argv, timeout_seconds=node.timeout_seconds, cwd=cwd)
    return CommandExecution(argv=argv, cwd=cwd, result=result)
