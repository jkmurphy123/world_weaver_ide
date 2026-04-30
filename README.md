# world_weaver_ide
A NiceGUI app to work with world building tools

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
```

## Run

```bash
world-weaver-ide
```

The app stores IDE settings in `config/app_settings.json`. The first milestone
provides the four-panel shell, Current World discovery from WorldCodex
`world.toml` folders, provider/model selection, and the Test Model action for
the WorldWeaver `newsroom` CLI.

Milestone 2 adds a config-driven command tree from `config/commands.json`.
Selecting a command in the left panel renders a generic form in the right
panel with a live CLI preview and run button.

If port `8080` is already in use, run on another port:

```bash
WORLD_WEAVER_IDE_PORT=8081 world-weaver-ide
```
