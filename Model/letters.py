"""Поиск писем в PDF: какие страницы к какому адресу относятся.

Исходный Word - это слияние: сотни писем подряд, по одному на квартиру.
Программа делит такой PDF на отдельные письма и узнаёт адрес каждого письма.
Адрес берётся из текста страницы.

Пакеты 1, 2, 3:
- Письмо начинается на странице, где есть "по адресу:" или строка "Адрес:" (регистр не важен).
- Следующие страницы без начала письма - продолжение того же письма.
- Адрес - текст после маркера до пустой строки или заголовка текста письма (хвост "№ л/с ..." отбрасывается).

Пакет УК:
- Письмо = ровно 2 страницы: письмо в УК и реестр.
- На второй странице должно быть слово "Реестр", иначе ошибка.
- Адреса - строки реестра: "№ лицевой_счёт адрес", следующая строка начинается с даты.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from .errors import UserError

_START_RE = re.compile(r"(?:\bпо\s+адресу|(?:^|\n)\s*адрес)\s*:", re.I)
_END_RE = re.compile(
    r"\n\s*\n"
    r"|\n\s*Настоящий\s+акт\b"
    r"|\n\s*Уведомление\s+о\b"
    r"|\n\s*Сопроводительное\s+письмо\b"
    r"|\n\s*Уважаемый\b",
    re.I,
)
_LS_TAIL_RE = re.compile(r",?\s*(?:№\s*)?л/с\b.*$", re.I)
UK_PAGES = 2
UK_MARK = "Реестр"

_ROW = re.compile(r"^\s*\d+\s+\S+\s+(.+?)\s*\n\s*(?:с\s+)?\d\d\.\d\d\.\s?\d{4}", re.M | re.S)


@dataclass
class Letter:
    source: Path            # исходный Word
    pages: list[int]        # номера страниц в PDF, с 0
    addresses: list[str]    # адреса, как они написаны в письме


def _flat(s: str) -> str:
    """Текст в одну строку. Перенос после дефиса склеивается: "Немировича-\nДанченко"."""
    return re.sub(r"\s+", " ", re.sub(r"-\s*\n\s*", "-", s)).strip()


def read_pages(pdf: Path) -> list[str]:
    try:
        return [p.extract_text() or "" for p in PdfReader(str(pdf)).pages]
    except Exception as e:
        raise UserError(f'Не удалось прочитать PDF "{pdf.name}": {e}') from e


def split_letters(pages: list[str], source: Path) -> list[Letter]:
    """Пакеты 1, 2, 3."""
    letters: list[Letter] = []
    for i, text in enumerate(pages):
        m = _START_RE.search(text)
        if not m:
            if not letters:
                raise UserError(
                    f'Файл "{source.name}", страница {i + 1}: перед ней нет начала письма '
                    '(слов "по адресу:" или "Адрес:"). Проверьте, что выбран правильный пакет.')
            letters[-1].pages.append(i)
            continue
        rest = text[m.end():]
        block = _END_RE.split(rest, maxsplit=1)[0]
        address = _LS_TAIL_RE.sub("", _flat(block)).rstrip(" .,")
        if not address:
            raise UserError(f'Файл "{source.name}", страница {i + 1}: после "{m.group(0).strip()}" нет адреса.')
        letters.append(Letter(source, [i], [address]))
    if not letters:
        raise UserError(f'В файле "{source.name}" не найдено ни одного письма (слов "по адресу:" или "Адрес:").')
    return letters


def split_uk(pages: list[str], source: Path) -> list[Letter]:
    """Пакет УК: по 2 страницы, адреса из реестра на второй."""
    if len(pages) % UK_PAGES:
        raise UserError(
            f'Файл УК "{source.name}": {len(pages)} стр., а должно делиться на {UK_PAGES} '
            "(каждое письмо УК = письмо + реестр).")
    letters = []
    for i in range(0, len(pages), UK_PAGES):
        reg = pages[i + 1]
        if UK_MARK not in reg:
            raise UserError(f'Файл УК "{source.name}", страница {i + 2}: нет слова "{UK_MARK}". '
                            "Ожидалась страница реестра.")
        addrs = [_flat(m.group(1)) for m in _ROW.finditer(reg)]
        if not addrs:
            raise UserError(f'Файл УК "{source.name}", страница {i + 2}: в реестре нет ни одного адреса.')
        letters.append(Letter(source, [i, i + 1], addrs))
    return letters


def find_letters(pdf: Path, source: Path, packet: str) -> list[Letter]:
    pages = read_pages(pdf)
    return split_uk(pages, source) if packet == "УК" else split_letters(pages, source)
