"""Настройки пользователя (тема окна). Где хранятся:
Windows - %APPDATA%/Componovator/config.json, macOS - ~/Library/Application Support/Componovator/."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from constants import APP_NAME

DEFAULTS = {"appearance_mode": "dark"}


def _app_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path.home() / ".config"
    return base / APP_NAME


class Settings:
    def __init__(self):
        self.path = _app_dir() / "config.json"
        self.data = dict(DEFAULTS)
        try:
            self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass        # нет файла или он битый: работаем с настройками по умолчанию

    def get(self, key: str):
        return self.data.get(key, DEFAULTS.get(key))

    def set(self, key: str, value) -> None:
        self.data[key] = value
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            part = self.path.with_name(self.path.name + ".part")
            part.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(part, self.path)
        except OSError:
            pass        # тема не сохранилась - не повод останавливать работу
