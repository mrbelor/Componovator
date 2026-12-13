"""Сравнение адресов из таблицы и из писем.

Адрес - единственный ключ: в таблице и в письмах он записан по-разному.
Адрес разбирается модулем address_module на части. Правила сравнения:

1. Не сравниваются: индекс, область, район, город, село, посёлок.
   В таблице их нет, а в письмах они есть.
2. Регистр не важен, "ё" = "е", лишние пробелы не важны.
3. Буква в номере дома = литера: "д. 54 А" = "д. 54, лит. А" = "д. 54, литера А".
4. Дом, литера, корпус, строение, квартира, офис должны совпасть все.
5. Тип улицы не сравнивается (ул., пр-кт, пер. ...), только название.
   Название улицы из таблицы должно быть среди частей адреса письма.
   Так "Энск, Садовая, д. 7, кв. 1" совпадёт с "ул. Садовая, д. 7, кв. 1".
6. Нераспознанные части адреса из таблицы (например "ком. 1") должны быть и в письме.

Не совпадут (нужно исправить данные): "пр-кт Карла Маркса" и "пр-кт Маркса К",
"пер. 1-й Пархоменко" и "пер. Пархоменко 1".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from constants import resource

from .address_module import AddressNormaliser

_SKIP = {"индекс", "обл", "р-н", "г", "с", "п", "рп", "нп"}
_STREET = {"тер", "мкр", "кв-л", "ш", "пр-кт", "пр-д", "ул", "пер", "наб", "бул", "пл", "туп", "жд ст"}
_HOUSE_LETTER = re.compile(r"^(\d[\d/]*)\s*([а-я])$")
# В реестрах УК и некоторых таблицах перед д./корп./лит./кв. нет запятой:
# "Жуковского Д 115 Кв 44", "д. 21 корп.1". Делим их на части до разбора по запятым.
_INLINE_NUM = re.compile(
    r"(?<![,\s])\s+((?:д|дом|дм|корп|корпус|кор|стр|строение|кв|квартира|кв-ра|оф|офис)(?:\.\s*|\s+)(?=\d))",
    re.I,
)
_INLINE_LIT = re.compile(
    r"(?<![,\s])\s+((?:лит|литера|литер)(?:\.\s*|\s+)(?=[а-яёa-z](?:\b|[^а-яёa-z])))",
    re.I,
)

_normaliser: AddressNormaliser | None = None


def _norm() -> AddressNormaliser:
    global _normaliser
    if _normaliser is None:
        _normaliser = AddressNormaliser(str(resource("Model/address_module/address_config.json")))
    return _normaliser


def _text(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower().replace("ё", "е")).strip(" .")


@dataclass(frozen=True)
class AddressKey:
    fixed: frozenset          # (вид, значение): д, лит, корп, стр, кв, оф
    streets: frozenset        # названия улиц, территорий, микрорайонов
    unknown: frozenset        # нераспознанные части

    def matches(self, other: "AddressKey") -> bool:
        """self - адрес из таблицы, other - адрес из письма."""
        if self.fixed != other.fixed:
            return False
        names = other.streets | other.unknown
        return self.streets <= names and self.unknown <= names


def address_key(raw: str) -> AddressKey:
    n = _norm()
    prepared = _INLINE_LIT.sub(r", \1", _INLINE_NUM.sub(r", \1", raw))
    fixed, streets, unknown = set(), set(), set()
    for chunk in prepared.split(","):
        chunk = n._clean(chunk)
        if not chunk:
            continue
        canon, value = n._parse_chunk(chunk) or ("?", chunk)
        value = _text(value)
        if canon in _SKIP or not value:
            continue
        if canon == "д":
            m = _HOUSE_LETTER.match(value)
            if m:
                value = m.group(1)
                fixed.add(("лит", m.group(2)))
            fixed.add(("д", value))
        elif canon in _STREET:
            streets.add(value)
        elif canon == "?":
            unknown.add(value)
        else:
            fixed.add((canon, value))
    return AddressKey(frozenset(fixed), frozenset(streets), frozenset(unknown))
