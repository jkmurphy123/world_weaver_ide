from __future__ import annotations

from pathlib import Path

from .command_runner import SubprocessCommandRunner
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
    worlds = list_worlds(settings)
    world_options = [world.id for world in worlds]
    if settings.current_world and settings.current_world not in world_options:
        world_options.append(settings.current_world)
    if not world_options:
        status_log.warning("No WorldCodex worlds found. Add a world root in config/app_settings.json.")

    @ui.page("/")
    def index() -> None:
        render_layout(settings, resolved_config_dir, runner, status_log, world_options)


def render_layout(
    settings: AppSettings,
    config_dir: Path,
    runner: SubprocessCommandRunner,
    status_log: StatusLog,
    world_options: list[str],
) -> None:
    from nicegui import ui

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
            left_panel()
            right_panel()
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


def left_panel() -> None:
    from nicegui import ui

    with ui.column().classes("w-72 h-full overflow-auto border-r border-slate-200 bg-white p-3"):
        ui.label("Commands").classes("text-sm font-semibold text-slate-600 uppercase")
        with ui.expansion("WorldWeaver", value=True).classes("w-full"):
            ui.label("Commands load in milestone 2.").classes("text-sm text-slate-500")
        with ui.expansion("WorldCodex", value=False).classes("w-full"):
            ui.label("World commands load in a later milestone.").classes("text-sm text-slate-500")


def right_panel() -> None:
    from nicegui import ui

    with ui.column().classes("grow h-full overflow-auto p-5"):
        ui.label("Select a command").classes("text-xl font-semibold text-slate-800")
        ui.label("Milestone 1 provides global tool settings. Command detail forms arrive in milestone 2.").classes(
            "text-sm text-slate-600"
        )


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
    ui.run(title="World Weaver IDE", host="127.0.0.1", port=8080, reload=False, show=False)


if __name__ in {"__main__", "__mp_main__"}:
    main()
