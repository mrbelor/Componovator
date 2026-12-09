"""Связывает окно и логику. Долгие операции идут в фоновом потоке."""

from __future__ import annotations

import threading
import traceback
from pathlib import Path

from constants import PACKETS, TABLE_EXTS, WORD_EXTS
from Model.composer import LOST_DIR, Job, Report, build, check, existing_folders
from Model.errors import UserError
from Model.word_pdf import remove_dir
from Model.table import Table, TableRow


def _idle(method):
    """Пока идёт фоновая работа, действия пользователя не принимаются (и drag&drop тоже)."""
    def wrapper(self, *args, **kw):
        if self.busy:
            return None
        return method(self, *args, **kw)
    wrapper.__name__ = method.__name__
    return wrapper


def _print_exc():
    # в exe с --windowed sys.stderr = None
    try:
        traceback.print_exc()
    except Exception:
        pass


class MainController:

    def __init__(self, view, settings):
        self.view = view
        self.settings = settings
        view.controller = self
        view.protocol("WM_DELETE_WINDOW", self.close)   # при закрытии убрать временные PDF
        self.table: Table | None = None
        self.sheet: str | None = None
        self.rows: list[TableRow] = []
        self.words: dict[Path, str | None] = {}   # файл -> пакет (None = не выбран)
        self.output: Path | None = None
        self.report: Report | None = None
        self.table_error: str | None = None   # последняя ошибка таблицы: повторяем её при «Проверить»
        self.busy = False                     # идёт проверка или сборка

    # ── главная таблица ───────────────────────────────────────────────────────

    @_idle
    def open_table(self, path: Path):
        self._reset_check()
        self.table_error = None
        try:
            self.table = Table(path)
        except UserError as e:
            self.table, self.rows = None, []
            self.view.table.show_empty()
            self.view.set_status(str(e), "red")
            return
        self.view.table.show_file(path.name)
        sheets = self.table.sheets
        self.view.table.set_sheets(sheets)
        self.select_sheet(sheets[0])

    @_idle
    def clear_table(self):
        self._reset_check()
        self.table, self.sheet, self.rows, self.table_error = None, None, [], None
        self.view.table.show_empty()
        self.view.set_status("")

    @_idle
    def select_sheet(self, sheet: str):
        self._reset_check()
        self.sheet, self.rows, self.table_error = sheet, [], None
        self.view.table.set_columns(self.table.columns(sheet))

    @_idle
    def select_column(self, column: str):
        """Адреса читаются сразу: дубли видны до любой работы с Word."""
        self._reset_check()
        self.table_error = None
        try:
            self.rows = self.table.addresses(self.sheet, column)
        except UserError as e:
            self.rows = []
            self.table_error = str(e)
            self.view.set_status(self.table_error, "red")
            return
        self.view.set_status(f"Адресов в таблице: {len(self.rows)}", "gray")

    # ── файлы Word ────────────────────────────────────────────────────────────

    @_idle
    def drop_table(self, paths: list[Path]):
        """Файлы брошены на зону главной таблицы: нужен ровно один Excel."""
        names = ", ".join(p.name for p in paths)
        if len(paths) != 1 or paths[0].suffix.lower() not in TABLE_EXTS:
            self.view.show_error(
                "Не тот файл",
                "Главная таблица - это один файл Excel (.xls или .xlsx).\n\n"
                f"Перетащено: {names}\n\nФайлы Word перетащите ниже, в зону «Письма».")
            return
        self.open_table(paths[0])

    @_idle
    def drop_words(self, paths: list[Path]):
        """Файлы брошены на зону писем: берутся только Word, про остальные - окно с ошибкой."""
        words = [p for p in paths if p.suffix.lower() in WORD_EXTS]
        other = [p.name for p in paths if p.suffix.lower() not in WORD_EXTS]
        for p in words:
            self.add_word(p)
        if other:
            hint = ("\n\nТаблицу Excel перетащите выше, в зону «Главная таблица»."
                    if any(Path(n).suffix.lower() in TABLE_EXTS for n in other) else "")
            self.view.show_error(
                "Не тот файл",
                "Письма - это файлы Word (.docx или .doc).\n\n"
                f"Не добавлены: {', '.join(other)}{hint}")

    @_idle
    def add_word(self, path: Path):
        if path in self.words:
            self.view.set_status(f'Файл "{path.name}" уже в списке.', "orange")
            return
        self._reset_check()
        self.words[path] = None
        self.view.add_word_row(path)

    @_idle
    def remove_word(self, path: Path):
        self._reset_check()
        self.words.pop(path, None)
        self.view.remove_word_row(path)

    @_idle
    def set_packet(self, path: Path, packet: str):
        self._reset_check()
        self.words[path] = packet

    @_idle
    def set_output(self, path: Path):
        self._reset_check()
        self.output = path
        self.view.show_output(path)

    # ── запуск ────────────────────────────────────────────────────────────────

    def _job(self) -> Job:
        if not self.table:
            raise UserError("Не выбрана главная таблица.")
        if self.table_error:
            raise UserError(self.table_error)
        if not self.rows:
            raise UserError("Не выбран столбец с адресом.")
        no_packet = [p.name for p, pk in self.words.items() if pk is None]
        if no_packet:
            raise UserError("Не выбран пакет (1, 2, 3 или УК) у файлов: " + ", ".join(no_packet))
        sources = {p: [] for p in PACKETS}
        for path, pk in self.words.items():
            sources[pk].append(path)
        return Job(rows=self.rows, output_dir=self.output, sources=sources)

    @_idle
    def check(self):
        try:
            job = self._job()
        except UserError as e:
            self.view.set_status(str(e), "red")
            return
        self._run(lambda: check(job, self._progress), self._checked)

    def _checked(self, report: Report):
        self.report = report
        head = (f"Адресов: {len(self.rows)}, писем найдено: {report.letters_total}, "
                f"будет положено PDF: {len(report.placements)}.")
        lines = []
        if report.problems:
            lines += [f"Проблемы ({len(report.problems)}):"] + report.problems
        if report.notes:
            lines += ["", "Для сведения:"] + report.notes
        if report.ok:
            text, kind = "Проверка пройдена. " + head, "green"
        else:
            text, kind = (f"Проблем: {len(report.problems)}. {head} "
                          "Можно разобраться или собрать то, что найдено."), "orange"
        self.view.set_status("\n".join([text] + lines), kind)
        self.view.allow_build(True)

    @_idle
    def build(self):
        if self.report is None:
            return
        job, report = self._job(), self.report
        try:
            existing = existing_folders(job)
        except UserError as e:
            self.view.set_status(str(e), "red")
            return
        # решение о перезаписи принимает пользователь
        if existing and not self.view.ask_overwrite(existing):
            self.view.set_status("Сборка отменена: папки не тронуты.", "gray")
            return

        def done(count):
            self.report = None       # временные PDF удалены сборкой
            self.view.allow_build(False)
            lost = f", в папке {LOST_DIR}: {len(report.lost)}" if report.lost else ""
            self.view.set_status(f"Готово: папок адресов {len(self.rows)}, PDF {count}{lost}. "
                                 f"Папка: {self.output}", "green")

        self._run(lambda: build(job, report, self._progress, overwrite=bool(existing)), done)

    def _reset_check(self):
        """Любое изменение входных данных делает старую проверку недействительной."""
        if self.report is not None:
            remove_dir(self.report.tmp_dir)
        self.report = None
        self.view.allow_build(False)

    def save_appearance(self, mode: str):
        self.settings.set("appearance_mode", mode)

    def close(self):
        if self.busy:
            # Word и запись файлов нельзя бросить на середине
            self.view.set_status("Дождитесь окончания работы, потом закройте окно.", "orange")
            return
        self._reset_check()
        self.view.destroy()

    def _progress(self, done: int, total: int, text: str):
        self.view.after(0, lambda: (self.view.set_progress(done, total), self.view.set_status(text)))

    def _run(self, work, on_done):
        self.busy = True
        self.view.set_busy(True)
        self.view.set_status("Работаю...")

        def target():
            try:
                result = work()
                self.view.after(0, lambda: on_done(result))
            except UserError as e:
                msg = str(e)
                self.view.after(0, lambda: self.view.set_status(msg, "red"))
            except NotImplementedError as e:
                msg = f"Ещё не сделано: {e}"
                self.view.after(0, lambda: self.view.set_status(msg, "orange"))
            except Exception as e:
                _print_exc()
                msg = f"Непредвиденная ошибка: {e}"
                self.view.after(0, lambda: self.view.set_status(msg, "red"))
            finally:
                self.view.after(0, self._idle_again)

        threading.Thread(target=target, daemon=True).start()

    def _idle_again(self):
        self.busy = False
        self.view.set_busy(False)
