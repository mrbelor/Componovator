"""Окно программы. Только виджеты и события, без логики: всё решает Controller."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from tkinter import filedialog as fd

import customtkinter as ctk
from PIL import Image
from tkinterdnd2 import DND_FILES, REFUSE_DROP, TkinterDnD

from constants import APP_NAME, PACKETS, TABLE_EXTS, VERSION, WORD_EXTS, resource

PH_SHEET = "- лист -"
PH_COL = "- столбец -"
GRAY_BTN = dict(fg_color=("gray70", "gray28"), hover_color=("gray60", "gray38"))
RED_BTN = dict(fg_color="#c0392b", hover_color="#e74c3c")
COLORS = {"red": "#e74c3c", "green": "#2ecc71", "orange": "#f39c12", "gray": ("gray40", "gray60")}


ICONS: dict[str, ctk.CTkImage] = {}   # иконки из exe_belly/icons


def _load_icons():
    def load(rel, size=(20, 20)):
        img = Image.open(resource(f"exe_belly/{rel}"))
        return ctk.CTkImage(light_image=img, dark_image=img, size=size)

    ICONS.update(folder=load("icons/folder.png"), trash=load("icons/trash.png", (16, 16)),
                 sun=load("icons/sun.png"),
                 moon=load("icons/moon.png"), logo=load("logo.png", (36, 36)))


def parse_drop(data: str) -> list[str]:
    """Пути из события drag&drop: "{путь с пробелами} путь2"."""
    return [a or b for a, b in re.findall(r"\{([^}]*)\}|(\S+)", data)]


class TablePanel(ctk.CTkFrame):
    """Главная таблица: файл, лист, столбец с адресом."""

    def __init__(self, parent, on_pick, on_clear, on_sheet, on_column, **kw):
        super().__init__(parent, **kw)
        ctk.CTkLabel(self, text="ГЛАВНАЯ ТАБЛИЦА", font=("Arial", 13, "bold")).pack(
            anchor="w", padx=12, pady=(10, 4))

        fr = ctk.CTkFrame(self, fg_color="transparent")
        fr.pack(fill="x", padx=12, pady=2)
        self.file_lbl = ctk.CTkLabel(fr, anchor="w")
        self.file_lbl.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(fr, text="", image=ICONS["folder"], width=36, height=30, command=on_pick,
                      **GRAY_BTN).pack(side="left", padx=(6, 2))
        ctk.CTkButton(fr, text="", image=ICONS["trash"], width=36, height=30, command=on_clear,
                      **RED_BTN).pack(side="left")

        dr = ctk.CTkFrame(self, fg_color="transparent")
        dr.pack(fill="x", padx=12, pady=(4, 10))
        ctk.CTkLabel(dr, text="Лист:", font=("Arial", 11)).pack(side="left", padx=(0, 4))
        self.sheet_var = ctk.StringVar(value=PH_SHEET)
        self.sheet_menu = ctk.CTkOptionMenu(dr, variable=self.sheet_var, values=[PH_SHEET], width=132,
                                            dynamic_resizing=False, command=on_sheet)
        self.sheet_menu.pack(side="left", padx=(0, 14))
        ctk.CTkLabel(dr, text="Столбец с адресом:", font=("Arial", 11)).pack(side="left", padx=(0, 4))
        self.col_var = ctk.StringVar(value=PH_COL)
        self.col_menu = ctk.CTkOptionMenu(dr, variable=self.col_var, values=[PH_COL], width=170,
                                          dynamic_resizing=False, command=on_column)
        self.col_menu.pack(side="left")
        self.show_empty()

    def show_empty(self):
        self.file_lbl.configure(text="файл не выбран - перетащите сюда или выберите кнопкой справа", text_color="gray")
        self.set_sheets([])
        self.set_columns([])

    def show_file(self, name: str):
        self.file_lbl.configure(text=name, text_color=("black", "white"))

    def set_sheets(self, sheets: list[str], current: str | None = None):
        self.sheet_menu.configure(values=sheets or [PH_SHEET],
                                  state="normal" if len(sheets) > 1 else "disabled")
        self.sheet_var.set(current or (sheets[0] if sheets else PH_SHEET))

    def set_columns(self, cols: list[str], current: str | None = None):
        # столбец не угадываем: пока пользователь не выбрал, стоит заглушка
        self.col_menu.configure(values=cols or [PH_COL], state="normal" if cols else "disabled")
        self.col_var.set(current if current in cols else PH_COL)


class WordRow(ctk.CTkFrame):
    """Строка файла Word: имя, пакет [1][2][3][УК], удалить."""

    def __init__(self, parent, path: Path, on_packet, on_remove, **kw):
        super().__init__(parent, **kw)
        self.path = path
        ctk.CTkLabel(self, text=path.name, anchor="w").pack(side="left", fill="x", expand=True, padx=(10, 6))
        ctk.CTkButton(self, text="", image=ICONS["trash"], width=30, height=28,
                      command=lambda: on_remove(self), **RED_BTN).pack(
            side="right", padx=(6, 8), pady=6)
        # пакет не угадываем по имени файла: пользователь выбирает сам
        self.packet = ctk.CTkSegmentedButton(self, values=list(PACKETS), width=180,
                                             command=lambda v: on_packet(self, v))
        self.packet.pack(side="right", pady=6)


class MainWindow(ctk.CTk, TkinterDnD.DnDWrapper):

    def __init__(self, appearance_mode: str = "dark"):
        super().__init__()
        self.TkdndVersion = TkinterDnD._require(self)
        ctk.set_appearance_mode(appearance_mode)
        ctk.set_default_color_theme("blue")
        _load_icons()
        self.title(f"{APP_NAME} {VERSION}")
        self._set_icon(self)
        self._place(680, 760)
        self.minsize(620, 560)
        self.controller = None   # ставит Controller
        self.rows: list[WordRow] = []
        self._build()
        self._build_overlay()
        self.drop_target_register(DND_FILES)
        self.dnd_bind("<<DropEnter>>", self._on_drag_enter)
        self.dnd_bind("<<DropLeave>>", lambda _e: self._overlay.place_forget())
        self.dnd_bind("<<Drop>>", self._on_drop)

    # ── построение ────────────────────────────────────────────────────────────

    def _build(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=20, pady=(12, 0))
        ctk.CTkLabel(hdr, image=ICONS["logo"], text="").pack(side="left", padx=(0, 8))
        ctk.CTkLabel(hdr, text=APP_NAME, font=("Arial", 15, "bold")).pack(side="left")
        ctk.CTkLabel(hdr, text=VERSION, font=("Arial", 10), text_color="gray").pack(
            side="left", padx=(6, 0), pady=(4, 0))
        c = lambda name: (lambda *a: getattr(self.controller, name)(*a))
        # картинку даём сразу при создании: configure(image=...) у кнопки без картинки её не показывает
        self.theme_btn = ctk.CTkButton(hdr, text="", width=40, height=40, command=self._toggle_theme,
                                       image=self._theme_icon(),
                                       fg_color=("gray70", "gray30"), hover_color=("gray60", "gray40"))
        self.theme_btn.pack(side="right")

        self.table = TablePanel(self, on_pick=self._pick_table, on_clear=c("clear_table"),
                                on_sheet=c("select_sheet"), on_column=c("select_column"),
                                border_width=1, corner_radius=8)
        self.table.pack(fill="x", padx=20, pady=(12, 0))

        wh = ctk.CTkFrame(self, fg_color="transparent")
        wh.pack(fill="x", padx=20, pady=(14, 4))
        ctk.CTkLabel(wh, text="ПИСЬМА (WORD)", font=("Arial", 13, "bold")).pack(side="left")
        ctk.CTkButton(wh, text="+ Добавить", height=30,
                      text_color=("black", "white"), command=self._pick_words, **GRAY_BTN).pack(side="right")

        self.words = ctk.CTkScrollableFrame(self, corner_radius=8, border_width=1)
        self.words.pack(fill="both", expand=True, padx=20)
        self.hint = ctk.CTkLabel(
            self.words, text="Перетащите файлы Word сюда или нажмите «+ Добавить».\n"
                             "У каждого файла выберите пакет: 1, 2, 3 или УК.",
            text_color="gray", font=("Arial", 12))
        self.hint.pack(pady=28)

        out = ctk.CTkFrame(self, fg_color="transparent")
        out.pack(fill="x", padx=20, pady=(10, 0))
        ctk.CTkLabel(out, text="Сохранить в:", font=("Arial", 11)).pack(side="left", padx=(0, 6))
        self.out_lbl = ctk.CTkLabel(out, text="папка не выбрана", text_color="gray", anchor="w")
        self.out_lbl.pack(side="left", fill="x", expand=True)
        ctk.CTkButton(out, text="", image=ICONS["folder"], width=36, height=30, command=self._pick_out,
                      **GRAY_BTN).pack(side="left")

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(10, 0))
        btns.columnconfigure((0, 1), weight=1)
        self.check_btn = ctk.CTkButton(btns, text="Проверить", height=44, font=("Arial", 14, "bold"),
                                       command=c("check"))
        self.check_btn.grid(row=0, column=0, sticky="ew", padx=(0, 5))
        self.build_btn = ctk.CTkButton(btns, text="Собрать папки", height=44, font=("Arial", 14, "bold"),
                                       hover_color="#2ecc71", command=c("build"))
        self.build_btn.grid(row=0, column=1, sticky="ew", padx=(5, 0))
        self.allow_build(False)

        self.progress = ctk.CTkProgressBar(self)
        self.progress.set(0)
        self.status = ctk.CTkLabel(self, text="", font=("Arial", 12), wraplength=620, justify="left")
        self.status.pack(pady=(8, 12), padx=20, anchor="w")
        # подробности (списки адресов, строк): своя прокрутка, текст можно выделить и скопировать
        self.details = ctk.CTkTextbox(self, height=130, font=("Arial", 12), wrap="word",
                                      border_width=1, corner_radius=6)

    @staticmethod
    def _set_icon(win):
        ico = resource("exe_belly/app_icon.ico")
        if ico.exists():
            try:
                win.iconbitmap(str(ico))   # на macOS .ico не поддерживается: молча пропускаем
            except Exception:
                pass

    def _work_area(self) -> tuple[int, int, int, int]:
        """Свободная часть экрана (без панели задач) в настоящих пикселях: x, y, ширина, высота.
        На Windows winfo_screenwidth отдаёт пиксели с учётом масштаба (2560 -> 1707 при 150 %),
        а позиция окна задаётся в настоящих пикселях. Поэтому там спрашиваем систему."""
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes
                r = wintypes.RECT()
                ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)   # SPI_GETWORKAREA
                return r.left, r.top, r.right - r.left, r.bottom - r.top
            except Exception:
                pass
        return 0, 0, self.winfo_screenwidth(), self.winfo_screenheight() - 60

    def _place(self, width: int, height: int):
        """Окно по центру рабочей области и целиком на экране.
        Размер - в пикселях без масштаба (как везде в customtkinter), позиция - в настоящих."""
        scale = ctk.ScalingTracker.get_window_scaling(self)
        left, top, area_w, area_h = self._work_area()
        title = round(40 * scale)                                   # заголовок окна
        height = min(height, int((area_h - title) / scale))         # маленький экран: окно ниже
        w, h = round(width * scale), round(height * scale)
        x = left + max(0, (area_w - w) // 2)
        y = top + max(0, (area_h - h - title) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")

    # ── выбор файлов ──────────────────────────────────────────────────────────

    def _pick_table(self):
        p = fd.askopenfilename(filetypes=[("Excel", " ".join(f"*{e}" for e in TABLE_EXTS))])
        if p:
            self.controller.open_table(Path(p))

    def _pick_words(self):
        ps = fd.askopenfilenames(filetypes=[("Word", " ".join(f"*{e}" for e in WORD_EXTS))])
        for p in ps:
            self.controller.add_word(Path(p))

    def _pick_out(self):
        p = fd.askdirectory()
        if p:
            self.controller.set_output(Path(p))

    def _toggle_theme(self):
        new = "light" if ctk.get_appearance_mode() == "Dark" else "dark"
        ctk.set_appearance_mode(new)
        self._show_theme_icon()
        self.controller.save_appearance(new)

    @staticmethod
    def _theme_icon():
        return ICONS["sun"] if ctk.get_appearance_mode() == "Dark" else ICONS["moon"]

    def _show_theme_icon(self):
        self.theme_btn.configure(image=self._theme_icon())

    # ── перетаскивание: подсказка, куда бросать (как в SimpleExcelCopypaster) ──

    def _build_overlay(self):
        """Две зоны поверх окна, видны только пока над окном тащат файлы."""
        self._overlay = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self._ov_table = ctk.CTkFrame(self._overlay, fg_color=("gray95", "gray5"),
                                      border_width=4, border_color="#3498db", corner_radius=16)
        ctk.CTkLabel(self._ov_table, text="⬆  Главная таблица (Excel)", font=("Arial", 20, "bold"),
                     text_color="#3498db").place(relx=0.5, rely=0.5, anchor="center")
        self._ov_words = ctk.CTkFrame(self._overlay, fg_color=("gray95", "gray5"),
                                      border_width=4, border_color="#e67e22", corner_radius=16)
        ctk.CTkLabel(self._ov_words, text="⬇  Письма (Word)", font=("Arial", 20, "bold"),
                     text_color="#e67e22").place(relx=0.5, rely=0.5, anchor="center")

    def _split_y(self) -> int:
        """Граница зон в пикселях окна: низ панели главной таблицы."""
        return self.table.winfo_y() + self.table.winfo_height() + 6

    def _drops_closed(self) -> bool:
        """Сейчас бросать файлы нельзя: идёт работа или открыто окно с вопросом/ошибкой."""
        return self.controller.busy or self.grab_current() is not None

    def _on_drag_enter(self, _event):
        if self._drops_closed():
            return REFUSE_DROP
        h = max(self.winfo_height(), 1)
        split = self._split_y() / h
        self._ov_table.place(relx=0.02, rely=0.01, relwidth=0.96, relheight=split - 0.02)
        self._ov_words.place(relx=0.02, rely=split + 0.01, relwidth=0.96, relheight=0.98 - split - 0.01)
        self._overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._overlay.lift()
        self.update_idletasks()
        return _event.action

    def _on_drop(self, event):
        self._overlay.place_forget()
        if self._drops_closed():
            grab = self.grab_current()
            if grab is not None:
                grab.focus_force()
            return REFUSE_DROP
        self.focus_force()
        paths = [Path(p) for p in parse_drop(event.data)]
        if event.y_root - self.winfo_rooty() < self._split_y():
            self.controller.drop_table(paths)
        else:
            self.controller.drop_words(paths)
        return event.action

    # ── что показывает Controller ─────────────────────────────────────────────

    def add_word_row(self, path: Path):
        self.hint.pack_forget()
        row = WordRow(self.words, path, on_packet=lambda r, v: self.controller.set_packet(r.path, v),
                      on_remove=lambda r: self.controller.remove_word(r.path),
                      fg_color=("gray85", "gray22"), corner_radius=6)
        row.pack(fill="x", pady=(0, 6), padx=2)
        self.rows.append(row)

    def remove_word_row(self, path: Path):
        for r in self.rows:
            if r.path == path:
                r.destroy()
                self.rows.remove(r)
                break
        if not self.rows:
            self.hint.pack(pady=28)

    def show_output(self, path: Path | None):
        if path:
            self.out_lbl.configure(text=str(path), text_color=("black", "white"))
        else:
            self.out_lbl.configure(text="папка не выбрана", text_color="gray")

    def set_status(self, text: str, kind: str = "gray"):
        """Первая строка - в статус, остальные строки - в прокручиваемые подробности."""
        head, _, rest = text.partition("\n")
        color = COLORS.get(kind, COLORS["gray"])
        self.status.configure(text=head, text_color=color)
        self.details.configure(state="normal", text_color=color)
        self.details.delete("1.0", "end")
        if rest.strip():
            self.details.insert("1.0", rest)
            self.details.configure(state="disabled")
            self.status.pack_configure(pady=(8, 4))
            self.details.pack(fill="x", padx=20, pady=(0, 12), after=self.status)
        else:
            self.details.pack_forget()
            self.status.pack_configure(pady=(8, 12))

    def show_error(self, title: str, text: str):
        """Окно с ошибкой и кнопкой «Понятно».
        Открывается после выхода из обработчика drag&drop: иначе Проводник ждёт, пока окно закроют."""
        self.after(10, lambda: self._error_window(title, text))

    def _error_window(self, title: str, text: str):
        win = ctk.CTkToplevel(self)
        win.title(title)
        win.geometry(f"460x200+{self.winfo_rootx() + 100}+{self.winfo_rooty() + 200}")
        win.resizable(False, False)
        win.transient(self)
        win.after(250, lambda: self._set_icon(win))
        ctk.CTkLabel(win, text=text, justify="left", wraplength=420, text_color=COLORS["red"],
                     font=("Arial", 13)).pack(anchor="w", padx=20, pady=(20, 10), fill="both", expand=True)
        ctk.CTkButton(win, text="Понятно", command=win.destroy, width=120, **GRAY_BTN,
                      text_color=("black", "white")).pack(pady=(0, 16))
        win.after(50, lambda: (win.grab_set(), win.focus_force()))
        win.bind("<Return>", lambda _e: win.destroy())
        win.bind("<Escape>", lambda _e: win.destroy())
        self.wait_window(win)

    def ask_overwrite(self, folders: list[Path]) -> bool:
        """Окно: папки уже есть. «Перезаписать» (красная) или «Отмена» (серая)."""
        win = ctk.CTkToplevel(self)
        win.title("Папки уже есть")
        win.geometry(f"520x340+{self.winfo_rootx() + 80}+{self.winfo_rooty() + 160}")
        win.transient(self)
        win.after(250, lambda: self._set_icon(win))   # CTkToplevel на Windows ставит свою иконку через 200 мс
        answer = {"ok": False}
        ctk.CTkLabel(win, text=f"В папке для результата уже есть папки ({len(folders)} шт.).\n"
                               "Перезаписать: эти папки будут удалены целиком и созданы заново.",
                     justify="left", wraplength=480).pack(anchor="w", padx=16, pady=(14, 6))
        box = ctk.CTkTextbox(win, height=170, wrap="word")
        box.insert("1.0", "\n".join(f.name for f in folders))
        box.configure(state="disabled")
        box.pack(fill="both", expand=True, padx=16)
        btns = ctk.CTkFrame(win, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=12)

        def close(ok: bool):
            answer["ok"] = ok
            win.destroy()

        ctk.CTkButton(btns, text="Отмена", command=lambda: close(False), **GRAY_BTN,
                      text_color=("black", "white")).pack(side="right")
        ctk.CTkButton(btns, text="Перезаписать", command=lambda: close(True), **RED_BTN).pack(
            side="right", padx=(0, 8))
        win.protocol("WM_DELETE_WINDOW", lambda: close(False))
        win.after(50, lambda: (win.grab_set(), win.focus_force()))   # модальное окно: основное окно ждёт ответа
        self.wait_window(win)
        return answer["ok"]

    def set_busy(self, busy: bool):
        """Во время работы выключено всё, кроме темы: таблица, файлы, пакеты, папка, кнопки."""
        if busy:
            self.allow_build(False)
            self._locked = {}
            for w in self._controls():
                # CTkSegmentedButton не отдаёт state через cget
                self._locked[w] = w._state if isinstance(w, ctk.CTkSegmentedButton) else w.cget("state")
                w.configure(state="disabled")
            self.progress.pack(fill="x", padx=20, pady=(10, 0), before=self.status)
        else:
            for w, state in getattr(self, "_locked", {}).items():
                if w.winfo_exists():
                    w.configure(state=state)
            self._locked = {}
            self.progress.pack_forget()

    def _controls(self):
        """Все кнопки и списки окна, кроме темы и «Собрать папки» (ей управляет allow_build)."""
        kinds = (ctk.CTkButton, ctk.CTkOptionMenu, ctk.CTkSegmentedButton)
        stack, found = list(self.winfo_children()), []
        while stack:
            w = stack.pop()
            if isinstance(w, kinds):
                if w not in (self.theme_btn, self.build_btn):
                    found.append(w)
            else:
                stack.extend(w.winfo_children())
        return found

    def set_progress(self, done: int, total: int):
        self.progress.set(done / total if total else 0)

    def allow_build(self, allowed: bool):
        # выключенная кнопка серая, чтобы было видно, что нажать нельзя
        self.build_btn.configure(state="normal" if allowed else "disabled",
                                 fg_color="#27ae60" if allowed else ("gray75", "gray30"))
