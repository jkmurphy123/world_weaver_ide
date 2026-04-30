from __future__ import annotations

from datetime import date
import os
from pathlib import Path
from typing import Any

from .command_runner import SubprocessCommandRunner
from .commands import (
    CommandNode,
    build_command_preview,
    command_default_values,
    default_commands_path,
    execute_command,
    load_command_catalog,
)
from .config import AppSettings, default_config_dir, load_settings, save_settings, update_selection
from .status import StatusLog
from .tool_adapters import list_worlds, run_model_connection_test


def build_app(*, config_dir: Path | None = None) -> None:
    try:
        from nicegui import ui
    except ImportError as exc:
        raise RuntimeError("NiceGUI is required to run the GUI. Install with `pip install -e .`.") from exc

    resolved_config_dir = config_dir or default_config_dir(project_root=Path.cwd())
    settings = load_settings(resolved_config_dir)
    runner = SubprocessCommandRunner()
    status_log = StatusLog()
    catalog = load_command_catalog(default_commands_path(resolved_config_dir))
    worlds = list_worlds(settings)
    world_options = [world.id for world in worlds]
    if settings.current_world and settings.current_world not in world_options:
        world_options.append(settings.current_world)
    if not world_options:
        status_log.warning("No WorldCodex worlds found. Add a world root in config/app_settings.json.")

    @ui.page("/")
    def index() -> None:
        render_layout(settings, resolved_config_dir, runner, status_log, world_options, catalog.tools)


def render_layout(
    settings: AppSettings,
    config_dir: Path,
    runner: SubprocessCommandRunner,
    status_log: StatusLog,
    world_options: list[str],
    tools: list[CommandNode],
) -> None:
    from nicegui import ui

    selected_command: dict[str, Any] = {"node": None, "values": {}}

    ui.query("body").classes("m-0 overflow-hidden")
    ui.add_head_html(
        """
        <style>
          .top-panel-select .q-field__label,
          .top-panel-select .q-field__native,
          .top-panel-select .q-field__input,
          .top-panel-select .q-field__append,
          .top-panel-select .q-select__dropdown-icon {
            color: white !important;
          }
          .top-panel-select .q-field__control {
            color: white !important;
          }
        </style>
        """
    )
    with ui.column().classes("w-full h-screen gap-0 bg-slate-50"):
        top_bar(settings, config_dir, runner, status_log, world_options)
        with ui.row().classes("w-full grow gap-0 overflow-hidden"):
            def select_command(node: CommandNode) -> None:
                selected_command["node"] = node
                selected_command["values"] = command_default_values(node, settings)
                render_right_panel()

            left_panel(tools, on_select=select_command)
            right_container = ui.column().classes("grow h-full overflow-auto p-5")

            def render_right_panel() -> None:
                right_container.clear()
                node: CommandNode | None = selected_command["node"]
                values: dict[str, Any] = selected_command["values"]
                with right_container:
                    if node is None:
                        right_panel_placeholder()
                    else:
                        right_panel_command(
                            node=node,
                            values=values,
                            settings=settings,
                            runner=runner,
                            status_log=status_log,
                        )

            render_right_panel()
        bottom_panel(status_log)


def top_bar(
    settings: AppSettings,
    config_dir: Path,
    runner: SubprocessCommandRunner,
    status_log: StatusLog,
    world_options: list[str],
) -> None:
    from nicegui import ui

    with ui.row().classes("w-full h-16 items-center gap-4 px-4 bg-slate-900 text-white"):
        ui.label("World Weaver IDE").classes("text-lg font-semibold min-w-40")
        world_select = ui.select(
            options=world_options,
            value=settings.current_world or (world_options[0] if world_options else None),
            label="Current World",
            with_input=True,
        ).classes("w-64 text-white top-panel-select")
        provider_select = ui.select(
            options=settings.providers,
            value=settings.current_provider,
            label="Current Provider",
        ).classes("w-48 text-white top-panel-select")
        model_select = ui.select(
            options=settings.model_options(settings.current_provider),
            value=settings.current_model,
            label="Current Model",
            with_input=True,
        ).classes("w-64 text-white top-panel-select")

        def save_world() -> None:
            update_selection(settings, world=str(world_select.value or ""))
            save_settings(settings, config_dir)

        def save_provider() -> None:
            provider = str(provider_select.value or settings.current_provider)
            model_options = settings.model_options(provider)
            model_select.options = model_options
            if model_options and model_select.value not in model_options:
                model_select.value = model_options[0]
            update_selection(settings, provider=provider, model=str(model_select.value or ""))
            save_settings(settings, config_dir)
            model_select.update()

        def save_model() -> None:
            update_selection(settings, model=str(model_select.value or ""))
            save_settings(settings, config_dir)

        def on_test_model() -> None:
            provider = str(provider_select.value or "")
            model = str(model_select.value or "")
            result = run_model_connection_test(
                settings=settings,
                runner=runner,
                provider=provider,
                model=model,
                config_dir=config_dir,
            )
            if result.ok:
                add_status(status_log, "info", f"LLM connection OK for {provider}/{model}")
            else:
                detail = result.set_provider.stderr or result.test_connection.stderr or "Unknown error"
                add_status(status_log, "error", f"LLM connection failed for {provider}/{model}: {detail}")

        world_select.on_value_change(lambda _: save_world())
        provider_select.on_value_change(lambda _: save_provider())
        model_select.on_value_change(lambda _: save_model())
        ui.button("Test Model", on_click=on_test_model).props("color=primary")


def left_panel(tools: list[CommandNode], *, on_select) -> None:
    from nicegui import ui

    with ui.column().classes("w-72 h-full overflow-auto border-r border-slate-200 bg-white p-3"):
        ui.label("Commands").classes("text-sm font-semibold text-slate-600 uppercase")
        for tool in tools:
            render_command_node(tool, default_open=True, on_select=on_select)


def render_command_node(node: CommandNode, *, default_open: bool, on_select) -> None:
    from nicegui import ui

    if node.hidden or node.deprecated:
        return
    if node.runnable:
        ui.button(node.label, on_click=lambda n=node: on_select(n)).props("flat dense align=left").classes("w-full justify-start")
        return
    with ui.expansion(node.label, value=default_open).classes("w-full"):
        for child in node.children:
            render_command_node(child, default_open=False, on_select=on_select)


def right_panel_placeholder() -> None:
    from nicegui import ui

    ui.label("Select a command").classes("text-xl font-semibold text-slate-800")
    ui.label("Choose a command from the left panel to view parameters and run it.").classes("text-sm text-slate-600")


def right_panel_command(
    *,
    node: CommandNode,
    values: dict[str, Any],
    settings: AppSettings,
    runner: SubprocessCommandRunner,
    status_log: StatusLog,
) -> None:
    from nicegui import ui

    ui.label(node.label).classes("text-xl font-semibold text-slate-800")
    if node.description:
        ui.label(node.description).classes("text-sm text-slate-600")

    preview = ui.code("").classes("w-full")

    def refresh_preview() -> None:
        try:
            argv = build_command_argv_safe(node, values, settings)
            preview.text = build_command_preview(argv)
        except ValueError as exc:
            preview.text = f"Missing required parameters: {exc}"
        preview.update()

    with ui.column().classes("w-full max-w-3xl gap-3"):
        for parameter in node.parameters:
            render_parameter_input(parameter=parameter, values=values, on_change=refresh_preview)

        def on_run() -> None:
            try:
                execution = execute_command(node=node, values=values, settings=settings, runner=runner)
            except ValueError as exc:
                add_status(status_log, "warning", str(exc))
                return
            command_text = build_command_preview(execution.argv)
            if execution.result.ok:
                output = (execution.result.stdout or "").strip()
                msg = f"OK: {command_text}"
                if output:
                    msg = f"{msg} | {output.splitlines()[0]}"
                add_status(status_log, "info", msg)
            else:
                detail = (execution.result.stderr or execution.result.stdout or "Unknown error").strip()
                add_status(status_log, "error", f"FAILED: {command_text} | {detail}")

        ui.button("Run Command", on_click=on_run).props("color=primary")

    refresh_preview()


def render_parameter_input(*, parameter, values: dict[str, Any], on_change) -> None:
    from nicegui import ui

    label = parameter.name.replace("_", " ").title()
    value = values.get(parameter.name)

    if parameter.type == "bool":
        control = ui.switch(label, value=bool(value))
    elif parameter.type == "select":
        control = ui.select(options=parameter.options, value=value or None, label=label).classes("w-80")
    elif parameter.type == "date":
        control = ui.input(label=label, value=value).props("type=date").classes("w-80")
    elif parameter.type == "int":
        control = ui.number(label=label, value=value if value != "" else None).classes("w-80")
    else:
        control = ui.input(label=label, value=value).classes("w-80")

    if parameter.description:
        ui.label(parameter.description).classes("text-xs text-slate-500")

    def on_value_change(event) -> None:
        values[parameter.name] = event.value
        on_change()

    control.on_value_change(on_value_change)


def build_command_argv_safe(node: CommandNode, values: dict[str, Any], settings: AppSettings) -> tuple[str, ...]:
    from .commands import build_command_argv

    return build_command_argv(node, values, settings)


def bottom_panel(status_log: StatusLog) -> None:
    from nicegui import ui

    with ui.column().classes("w-full h-24 overflow-auto border-t border-slate-300 bg-slate-100 px-4 py-2") as container:
        container.props("id=status-panel")
        ui.label("Status").classes("text-xs font-semibold uppercase text-slate-500")
        if not status_log.messages:
            ui.label("Info: Ready").classes("text-sm text-blue-700")
        for message in status_log.messages[-8:]:
            ui.label(format_status(message.level, message.text)).classes(status_class(message.level))


def add_status(status_log: StatusLog, level: str, text: str) -> None:
    status_log.add(level, text)
    try:
        from nicegui import ui

        color = {"info": "positive", "warning": "warning", "error": "negative"}[level]
        ui.notify(text, color=color)
    except ImportError:
        return


def format_status(level: str, text: str) -> str:
    return f"{level.upper()}: {text}"


def status_class(level: str) -> str:
    return {
        "info": "text-sm text-blue-700",
        "warning": "text-sm text-amber-700",
        "error": "text-sm text-red-700",
    }[level]


def main() -> None:
    try:
        from nicegui import ui
    except ImportError as exc:
        raise RuntimeError("NiceGUI is required to run the GUI. Install with `pip install -e .`.") from exc

    build_app()
    port = int(os.getenv("WORLD_WEAVER_IDE_PORT", "8080"))
    ui.run(title="World Weaver IDE", host="127.0.0.1", port=port, reload=False, show=False)


if __name__ in {"__main__", "__mp_main__"}:
    main()
