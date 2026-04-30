from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class StatusMessage:
    level: str
    text: str
    created_at: datetime


class StatusLog:
    def __init__(self) -> None:
        self.messages: list[StatusMessage] = []

    def info(self, text: str) -> StatusMessage:
        return self.add("info", text)

    def warning(self, text: str) -> StatusMessage:
        return self.add("warning", text)

    def error(self, text: str) -> StatusMessage:
        return self.add("error", text)

    def add(self, level: str, text: str) -> StatusMessage:
        if level not in {"info", "warning", "error"}:
            raise ValueError("Status level must be info, warning, or error")
        message = StatusMessage(level=level, text=text, created_at=datetime.now())
        self.messages.append(message)
        return message
