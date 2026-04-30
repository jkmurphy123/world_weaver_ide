from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_PROVIDER = "mock"
DEFAULT_MODEL = "mock-world-architect-v1"
DEFAULT_PROVIDERS = ["mock", "openai"]
DEFAULT_MODELS_BY_PROVIDER = {
    "mock": ["mock-world-architect-v1", "mock-worldcodex-patch-v1"],
    "openai": ["gpt-4.1"],
}


@dataclass
class ToolSettings:
    label: str
    executable: str
    working_directory: str = ""


@dataclass
class AppSettings:
    current_world: str = ""
    current_provider: str = DEFAULT_PROVIDER
    current_model: str = DEFAULT_MODEL
    world_roots: list[str] = field(default_factory=lambda: default_world_roots())
    providers: list[str] = field(default_factory=lambda: list(DEFAULT_PROVIDERS))
    models_by_provider: dict[str, list[str]] = field(
        default_factory=lambda: {key: list(value) for key, value in DEFAULT_MODELS_BY_PROVIDER.items()}
    )
    tools: dict[str, ToolSettings] = field(default_factory=lambda: default_tools())

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "AppSettings":
        defaults = cls()
        raw_tools = payload.get("tools", {})
        tools = default_tools()
        if isinstance(raw_tools, dict):
            for key, value in raw_tools.items():
                if isinstance(value, dict):
                    existing = tools.get(key)
                    tools[key] = ToolSettings(
                        label=str(value.get("label") or (existing.label if existing else key)),
                        executable=str(value.get("executable") or (existing.executable if existing else key)),
                        working_directory=str(
                            value.get("working_directory") or (existing.working_directory if existing else "")
                        ),
                    )

        world_roots = payload.get("world_roots", defaults.world_roots)
        providers = payload.get("providers", defaults.providers)
        models_by_provider = payload.get("models_by_provider", defaults.models_by_provider)

        return cls(
            current_world=str(payload.get("current_world", defaults.current_world)),
            current_provider=str(payload.get("current_provider", defaults.current_provider)),
            current_model=str(payload.get("current_model", defaults.current_model)),
            world_roots=[str(item) for item in world_roots] if isinstance(world_roots, list) else defaults.world_roots,
            providers=[str(item) for item in providers] if isinstance(providers, list) else defaults.providers,
            models_by_provider=normalize_models_by_provider(models_by_provider, defaults.models_by_provider),
            tools=tools,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def tool_executable(self, tool_id: str) -> str:
        tool = self.tools.get(tool_id)
        return tool.executable if tool else tool_id

    def tool_working_directory(self, tool_id: str) -> str:
        tool = self.tools.get(tool_id)
        return tool.working_directory if tool else ""

    def model_options(self, provider: str | None = None) -> list[str]:
        selected_provider = provider or self.current_provider
        options = self.models_by_provider.get(selected_provider, [])
        if options:
            return options
        return [self.current_model] if self.current_model else []


@dataclass(frozen=True)
class WorldInfo:
    id: str
    title: str
    path: Path

    @property
    def label(self) -> str:
        return f"{self.title} ({self.id})" if self.title and self.title != self.id else self.id


def default_tools() -> dict[str, ToolSettings]:
    return {
        "worldcodex": ToolSettings(label="WorldCodex", executable="world"),
        "world_weaver": ToolSettings(
            label="WorldWeaver",
            executable=default_world_weaver_executable(),
            working_directory=default_world_weaver_project_dir(),
        ),
        "storycodex": ToolSettings(
            label="StoryCodex",
            executable=default_storycodex_executable(),
            working_directory=default_storycodex_project_dir(),
        ),
    }


def default_world_weaver_project_dir() -> str:
    path = Path("/home/ubuntu/projects/world_weaver")
    return str(path) if path.exists() else ""


def default_world_weaver_executable() -> str:
    local = Path("/home/ubuntu/projects/world_weaver/.venv/bin/newsroom")
    return str(local) if local.exists() else "newsroom"


def default_storycodex_project_dir() -> str:
    path = Path("/home/ubuntu/projects/storycodex")
    return str(path) if path.exists() else ""


def default_storycodex_executable() -> str:
    local = Path("/home/ubuntu/projects/storycodex/.venv/bin/storycodex")
    return str(local) if local.exists() else "storycodex"


def default_world_roots() -> list[str]:
    return [
        str(Path.cwd() / "worlds"),
        "/home/ubuntu/projects/worldcodex/worlds",
    ]


def normalize_models_by_provider(value: Any, fallback: dict[str, list[str]]) -> dict[str, list[str]]:
    if not isinstance(value, dict):
        return {key: list(items) for key, items in fallback.items()}
    result: dict[str, list[str]] = {}
    for key, items in value.items():
        if isinstance(items, list):
            result[str(key)] = [str(item) for item in items]
    return result or {key: list(items) for key, items in fallback.items()}


def default_config_dir(project_root: Path | None = None) -> Path:
    return (project_root or Path.cwd()) / "config"


def app_settings_path(config_dir: Path) -> Path:
    return config_dir / "app_settings.json"


def load_settings(config_dir: Path | None = None) -> AppSettings:
    resolved_dir = config_dir or default_config_dir()
    path = app_settings_path(resolved_dir)
    if not path.exists():
        settings = AppSettings()
        save_settings(settings, resolved_dir)
        return settings
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return AppSettings.from_dict(payload)


def save_settings(settings: AppSettings, config_dir: Path | None = None) -> Path:
    resolved_dir = config_dir or default_config_dir()
    resolved_dir.mkdir(parents=True, exist_ok=True)
    path = app_settings_path(resolved_dir)
    path.write_text(json.dumps(settings.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def update_selection(
    settings: AppSettings,
    *,
    world: str | None = None,
    provider: str | None = None,
    model: str | None = None,
) -> AppSettings:
    if world is not None:
        settings.current_world = world
    if provider is not None:
        settings.current_provider = provider
    if model is not None:
        settings.current_model = model
    return settings


def discover_worlds(world_roots: list[str]) -> list[WorldInfo]:
    worlds: list[WorldInfo] = []
    seen: set[Path] = set()
    for raw_root in world_roots:
        root = Path(raw_root).expanduser()
        if not root.exists() or not root.is_dir():
            continue
        candidates = [root] if (root / "world.toml").exists() else sorted(root.iterdir())
        for candidate in candidates:
            if not candidate.is_dir() or candidate in seen:
                continue
            world_toml = candidate / "world.toml"
            if not world_toml.exists():
                continue
            seen.add(candidate)
            worlds.append(read_world_info(candidate, world_toml))
    return sorted(worlds, key=lambda item: item.label.lower())


def read_world_info(path: Path, world_toml: Path) -> WorldInfo:
    text = world_toml.read_text(encoding="utf-8")
    world_id = extract_toml_string(text, "id") or path.name
    title = extract_toml_string(text, "title") or world_id
    return WorldInfo(id=world_id, title=title, path=path)


def extract_toml_string(text: str, key: str) -> str | None:
    match = re.search(rf"^\s*{re.escape(key)}\s*=\s*['\"]([^'\"]+)['\"]", text, re.MULTILINE)
    return match.group(1).strip() if match else None
