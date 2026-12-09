"""Общие константы и пути программы."""

import sys
from pathlib import Path

APP_NAME = "Componovator"

try:
    from _version import VERSION  # файл создаёт сборка в CI
except ImportError:
    VERSION = "dev"

# Пакеты писем: имя подпапки внутри папки адреса. Порядок = порядок в окне.
PACKETS = ("1", "2", "3", "УК")

# Символ вместо "/" в имени папки адреса: "д. 20/1" -> "д. 20_1".
SLASH_REPLACEMENT = "_"

# Входные файлы
TABLE_EXTS = (".xls", ".xlsx")
WORD_EXTS = (".docx", ".doc")

BASE_DIR = Path(__file__).parent


def resource(relative: str) -> Path:
    """Путь к файлу программы и в исходниках, и в собранном exe."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / relative
    return BASE_DIR / relative
