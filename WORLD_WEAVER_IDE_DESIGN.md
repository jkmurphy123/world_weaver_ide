# World Weaver IDE Design

## Purpose

World Weaver IDE is a NiceGUI desktop-style web app for running WorldCodex-related tool commands without typing CLI commands directly. The first version should provide a stable shell around WorldCodex and WorldWeaver, then grow by adding command definitions for more tools such as StoryCodex.

The IDE should not reimplement world building, news generation, or story generation logic. It should discover or load command definitions, collect parameters in forms, execute the underlying CLI command, and show status/output in the GUI.

## Layout

The app uses a four-panel layout:

1. Top parameter bar
   - Narrow horizontal panel across the top.
   - Contains global controls:
     - Current World
     - Current Provider
     - Current Model
     - Test Model button
   - Selections persist between runs.

2. Left command tree
   - Expandable command list.
   - Top-level nodes are project/tool names such as `WorldWeaver`, `WorldCodex`, and later `StoryCodex`.
   - Child nodes are command groups and commands.
   - Clicking a runnable command refreshes the right detail panel.

3. Right command detail panel
   - Shows selected command name, description, parameters, command preview, and run button.
   - Later phases can add richer command-specific views, but the first version should use generic form rendering from command config.

4. Bottom status panel
   - Narrow horizontal panel.
   - Shows timestamped status messages.
   - Message levels:
     - Info
     - Warning
     - Error
   - Long command output should be collapsible or scrollable so status stays readable.

## Integration Model

Use subprocess-backed adapters first. This keeps the IDE flexible and avoids coupling it to internal Python APIs that may change.

Initial tool adapters:

- WorldCodex CLI
  - Script command: `world`
  - Current known command surface:
    - `world init`
    - `world add`
    - `world get`
    - `world build`
    - `world validate`
    - `world export`
    - `world patch validate|preview|apply`
    - `world query ...`
    - `world view ...`

- WorldWeaver CLI
  - Script command: `newsroom`
  - Current known command surface:
    - `newsroom generate-news --date YYYY-MM-DD`
    - `newsroom propose-world-patch --date YYYY-MM-DD`
    - `newsroom update-world --date YYYY-MM-DD [--apply]`
    - `newsroom set-llm-provider --provider mock|openai --model <model>`
    - `newsroom test-llm-connection [--model <model>]`
    - Deprecated world-building commands should either be hidden by default or marked as deprecated.

The adapters should return a structured result:

```json
{
  "ok": true,
  "command": ["newsroom", "test-llm-connection"],
  "returncode": 0,
  "stdout": "...",
  "stderr": "...",
  "duration_ms": 123
}
```

## Config Files

Store IDE-owned config under `config/` in this project.

### `config/app_settings.json`

Persists selected global values and tool executable paths.

Example:

```json
{
  "current_world": "titan-osa",
  "current_provider": "mock",
  "current_model": "mock-world-architect-v1",
  "tools": {
    "worldcodex": {
      "label": "WorldCodex",
      "executable": "world"
    },
    "world_weaver": {
      "label": "WorldWeaver",
      "executable": "newsroom"
    }
  }
}
```

### `config/commands.json`

Defines the command tree and generic form fields. This makes it possible to add commands without editing the GUI layout code.

Example:

```json
{
  "tools": [
    {
      "id": "world_weaver",
      "label": "WorldWeaver",
      "children": [
        {
          "id": "world_weaver.generate_news",
          "label": "Generate News",
          "command": ["newsroom", "generate-news"],
          "description": "Generate and save a daily fictional news batch.",
          "parameters": [
            {"name": "date", "flag": "--date", "type": "date", "required": true},
            {"name": "body_words", "flag": "--body-words", "type": "int", "required": false}
          ]
        },
        {
          "id": "world_weaver.update_world",
          "label": "Update World",
          "command": ["newsroom", "update-world"],
          "description": "Generate, validate, and preview a WorldCodex patch from news.",
          "parameters": [
            {"name": "date", "flag": "--date", "type": "date", "required": true},
            {"name": "apply", "flag": "--apply", "type": "bool", "required": false}
          ]
        }
      ]
    },
    {
      "id": "worldcodex",
      "label": "WorldCodex",
      "children": []
    }
  ]
}
```

## Top Panel Data Sources

Current World:
- Preferred source: WorldCodex world directory discovery.
- Initial implementation can use a configurable world root and scan child folders containing `world.toml`.
- Fallback: allow manual entry if discovery fails.
- Later improvement: add or use a formal `world list` command if WorldCodex exposes one.

Current Provider:
- Source from WorldWeaver provider support.
- Initial provider list can be config-driven: `mock`, `openai`.
- This matches `newsroom set-llm-provider --provider`.

Current Model:
- Source from provider defaults and config.
- Initial options:
  - `mock-world-architect-v1`
  - `mock-worldcodex-patch-v1`
  - `gpt-4.1`
- Later improvement: ask provider APIs for available models where practical.

Test Model:
- Runs:
  - `newsroom set-llm-provider --provider <provider> --model <model>`
  - `newsroom test-llm-connection --model <model>`
- Displays success or failure in the bottom status panel.

## Milestone 1: App Shell and Global Tool Settings

Goal: create the NiceGUI shell and connect enough WorldCodex/WorldWeaver integration to populate and persist the top controls.

Code changes:

- Add project scaffolding:
  - `pyproject.toml`
  - `src/world_weaver_ide/`
  - `src/world_weaver_ide/main.py`
  - `src/world_weaver_ide/config.py`
  - `src/world_weaver_ide/command_runner.py`
  - `src/world_weaver_ide/tool_adapters.py`
  - `tests/`
- Add NiceGUI dependency.
- Build the four-panel layout.
- Implement `app_settings.json` load/save with defaults.
- Implement WorldCodex world discovery:
  - scan configured world roots for folders with `world.toml`
  - populate Current World dropdown
  - show a warning status if no worlds are found
- Implement provider/model dropdowns from config defaults.
- Implement Test Model button:
  - persist selected provider/model
  - run `newsroom set-llm-provider`
  - run `newsroom test-llm-connection`
  - show Info on success and Error on failure
- Persist selected world/provider/model when changed.

Acceptance tests:

- Settings load when missing and create defaults.
- Settings save selected world/provider/model.
- World discovery finds fixture worlds with `world.toml`.
- Command runner captures stdout/stderr/return code without throwing away details.
- Test Model action calls expected `newsroom` commands through a fake runner.
- NiceGUI app module imports without starting a server.

Manual verification:

```bash
python -m world_weaver_ide.main
```

Expected result:
- Browser shows the four-panel layout.
- Top dropdowns render.
- Test Model produces a bottom status message.
- Restarting the app preserves selected values.

## Milestone 2: Config-Driven WorldWeaver Command Tree

Goal: connect to WorldWeaver commands in the left panel and render selected command details in the right panel from config.

Code changes:

- Add `config/commands.json` with the initial WorldWeaver command tree.
- Add command definition models:
  - tool node
  - command node
  - parameter definition
- Add command tree renderer for the left panel.
- Add selected command state.
- Add generic command detail renderer:
  - command title
  - description
  - parameter controls
  - generated CLI preview
  - Run button
- Add parameter control support:
  - string
  - int
  - date
  - bool
  - select
- Add command execution:
  - assemble argv from command config and form values
  - run subprocess through command runner
  - stream or append output to status panel
  - show command success/failure by status color
- Include at least these WorldWeaver commands:
  - Generate News
  - Propose World Patch
  - Update World
  - Set LLM Provider
  - Test LLM Connection
- Save command tree in config so new commands can be added without changing UI layout code.
- Hide deprecated WorldWeaver world-building commands by default.

Acceptance tests:

- `commands.json` loads and validates.
- Command tree contains top-level `WorldWeaver`.
- Selecting `WorldWeaver > Generate News` produces the expected detail model.
- Form values assemble expected argv, for example:
  - `["newsroom", "generate-news", "--date", "2026-04-30", "--body-words", "500"]`
- Bool flags are omitted when false and included when true.
- Fake command execution posts Info for success and Error for non-zero exit.
- Command config can add a new sub-command without code changes.

Manual verification:

```bash
python -m world_weaver_ide.main
```

Expected result:
- Left panel shows `WorldWeaver` with expandable commands.
- Selecting a command refreshes the right panel.
- Running a command shows status/output in the bottom panel.

## Deferred Work

These are intentionally outside the first two milestones:

- Full WorldCodex command forms.
- StoryCodex command forms.
- Live model discovery from OpenAI or local providers.
- Long-running job cancellation.
- Command history database.
- Rich artifact viewers for generated stories, patches, and exports.
- Applying WorldCodex patches from the GUI with confirmation.
- Multi-world workspaces.

## Design Notes

- Keep all tool execution behind a `CommandRunner` interface so tests can use fake runners.
- Keep command metadata in JSON for simple extension.
- Do not make the GUI depend on WorldWeaver or WorldCodex internals unless subprocess integration proves insufficient.
- Treat WorldCodex as the source of world data. The IDE should select worlds and run commands, not store or mutate canon directly.
- Prefer explicit status messages over silent failures; failed commands should show both stderr and command line context.
