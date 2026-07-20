import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
import threading


# -------------------- класс для работы с данными --------------------

class DataProcessor:
    """Класс для обработки ZIP-архивов и извлечения данных из XML"""

    @staticmethod
    def extract_data_from_zip(zip_path):
        """Извлекает кадастровый район и индекс из XML внутри ZIP"""
        try:
            with zipfile.ZipFile(zip_path) as z:
                xml_files = [n for n in z.namelist() if n.lower().endswith(".xml")]
                if not xml_files:
                    return None, None, "XML файл не найден"

                with z.open(xml_files[0]) as f:
                    tree = ET.parse(f)
                    root = tree.getroot()

                    district = ""
                    index = ""

                    for elem in root.iter():
                        tag = elem.tag.split("}")[-1]
                        if tag == "cadastral_district":
                            district = elem.text or ""
                        elif tag == "index":
                            index = elem.text or ""

                    if not district or not index:
                        return None, None, "Данные не найдены"

                    return district, index, None

        except zipfile.BadZipFile:
            return None, None, "Неверный ZIP-файл"
        except ET.ParseError:
            return None, None, "Ошибка парсинга XML"
        except Exception as e:
            return None, None, str(e)

    @staticmethod
    def process_folder(base_path, progress_callback=None):
        """Обрабатывает папку с населенными пунктами"""
        results = {}
        total = 0
        processed = 0

        # Собираем все НП
        settlements = [p for p in base_path.iterdir() if p.is_dir()]
        total = len(settlements)

        for settlement in settlements:
            settlement_data = {}

            # Проходим по папкам индексов
            for index_folder in settlement.iterdir():
                if not index_folder.is_dir():
                    continue

                # Ищем ZIP
                zip_files = list(index_folder.glob("*.zip"))
                if not zip_files:
                    continue

                # Обрабатываем ZIP
                district, index, error = DataProcessor.extract_data_from_zip(zip_files[0])

                if error:
                    settlement_data[index_folder.name] = {"district": None, "error": error}
                else:
                    settlement_data[index_folder.name] = {"district": district, "index": index}

            if settlement_data:
                results[settlement.name] = settlement_data

            processed += 1
            if progress_callback:
                progress_callback(processed, total)

        return results


# -------------------- главное окно --------------------

class MainApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Анализ XML")
        self.root.geometry("900x650")

        # Настройка стилей
        self.setup_styles()

        # Переменные
        self.path_var = tk.StringVar()
        self.results = {}
        self.detail_windows = []
        self.sort_state = {}
        self.processing = False
        self._sorting = False  # Флаг для предотвращения рекурсии

        # Создание интерфейса
        self.create_widgets()

        # Горячие клавиши
        self.setup_bindings()

    def setup_styles(self):
        """Настройка стилей для красивого интерфейса"""
        style = ttk.Style()
        style.theme_use('clam')

        # Настройка цветов
        style.configure('Header.TLabel', font=('Segoe UI', 10, 'bold'))
        style.configure('Status.TLabel', font=('Segoe UI', 9))
        style.configure('Accent.TButton', font=('Segoe UI', 10, 'bold'))

        # Настройка Treeview
        style.configure('Treeview',
                        font=('Segoe UI', 9),
                        rowheight=28,
                        background='white',
                        fieldbackground='white')
        style.configure('Treeview.Heading',
                        font=('Segoe UI', 9, 'bold'),
                        background='#f0f0f0')
        style.map('Treeview',
                  background=[('selected', '#0078d4')],
                  foreground=[('selected', 'white')])

        # Настройка полей ввода
        style.configure('TEntry', padding=5)
        style.configure('TButton', padding=6)

    def create_widgets(self):
        """Создание всех виджетов"""
        # Верхняя панель
        self.create_top_panel()

        # Таблица
        self.create_table()

        # Статусная строка
        self.create_status_bar()

        # Контекстные меню
        self.create_context_menus()

    def create_top_panel(self):
        """Создание верхней панели с выбором папки"""
        top_frame = ttk.Frame(self.root, padding="10 10 10 5")
        top_frame.pack(fill="x")

        # Заголовок
        title_label = ttk.Label(
            top_frame,
            text="Анализ кадастровых районов",
            font=('Segoe UI', 14, 'bold')
        )
        title_label.pack(anchor="w", pady=(0, 10))

        # Панель выбора пути
        path_frame = ttk.Frame(top_frame)
        path_frame.pack(fill="x", pady=5)

        ttk.Label(path_frame, text="Путь к папке:", style='Header.TLabel').pack(anchor="w")

        entry_frame = ttk.Frame(path_frame)
        entry_frame.pack(fill="x", pady=5)

        self.path_entry = ttk.Entry(entry_frame, textvariable=self.path_var, font=('Segoe UI', 9))
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        # Контекстное меню для поля ввода
        self.entry_menu = tk.Menu(self.root, tearoff=0)
        self.entry_menu.add_command(label="Вырезать", command=self.cut_path)
        self.entry_menu.add_command(label="Копировать", command=self.copy_path)
        self.entry_menu.add_command(label="Вставить", command=self.paste_path)
        self.entry_menu.add_separator()
        self.entry_menu.add_command(label="Удалить", command=self.clear_path)
        self.entry_menu.add_command(label="Выбрать всё", command=self.select_all_path)

        self.path_entry.bind("<Button-3>", self.show_entry_menu)

        # Горячие клавиши для поля ввода
        self.path_entry.bind("<Control-a>", lambda e: self.select_all_path())
        self.path_entry.bind("<Control-A>", lambda e: self.select_all_path())
        self.path_entry.bind("<Control-c>", lambda e: self.copy_path())
        self.path_entry.bind("<Control-C>", lambda e: self.copy_path())
        self.path_entry.bind("<Control-v>", lambda e: self.paste_path())
        self.path_entry.bind("<Control-V>", lambda e: self.paste_path())
        self.path_entry.bind("<Control-x>", lambda e: self.cut_path())
        self.path_entry.bind("<Control-X>", lambda e: self.cut_path())

        browse_btn = ttk.Button(entry_frame, text="📁 Обзор", command=self.browse_folder, style='Accent.TButton')
        browse_btn.pack(side="left", padx=(0, 5))

        self.process_btn = ttk.Button(entry_frame, text="▶ Обработать", command=self.start_processing,
                                      style='Accent.TButton')
        self.process_btn.pack(side="left")

        # Разделитель
        ttk.Separator(top_frame, orient='horizontal').pack(fill="x", pady=10)

    def create_table(self):
        """Создание таблицы с результатами"""
        table_frame = ttk.Frame(self.root, padding="10 0 10 10")
        table_frame.pack(fill="both", expand=True)

        # Контейнер для таблицы
        container = ttk.Frame(table_frame)
        container.pack(fill="both", expand=True)

        # Treeview
        columns = ("settlement", "count", "districts")
        self.table = ttk.Treeview(
            container,
            columns=columns,
            show="headings",
            selectmode="extended"
        )

        # Настройка заголовков
        self.table.heading("settlement", text="Населенный пункт", command=lambda: self.sort_column("settlement"))
        self.table.heading("count", text="Индексов", command=lambda: self.sort_column("count"))
        self.table.heading("districts", text="Кадастровые районы", command=lambda: self.sort_column("districts"))

        # Настройка колонок
        self.table.column("settlement", width=300, anchor="w")
        self.table.column("count", width=120, anchor="center")
        self.table.column("districts", width=400, anchor="w")

        # Скроллы
        yscroll = ttk.Scrollbar(container, orient="vertical", command=self.table.yview)
        xscroll = ttk.Scrollbar(container, orient="horizontal", command=self.table.xview)

        self.table.configure(
            yscrollcommand=yscroll.set,
            xscrollcommand=xscroll.set
        )

        # Размещение
        self.table.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")

        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        # Привязка событий
        self.table.bind("<Double-1>", self.on_double_click)
        self.table.bind("<Button-3>", self.show_main_menu)

    def create_status_bar(self):
        """Создание статусной строки"""
        status_frame = ttk.Frame(self.root, padding="10 5 10 5")
        status_frame.pack(fill="x", side="bottom")

        self.status_label = ttk.Label(
            status_frame,
            text="Готов к работе",
            style='Status.TLabel'
        )
        self.status_label.pack(side="left")

        self.progress_bar = ttk.Progressbar(
            status_frame,
            length=200,
            mode='determinate'
        )
        self.progress_bar.pack(side="right", padx=(10, 0))

    def create_context_menus(self):
        """Создание контекстных меню"""
        # Главное меню для таблицы
        self.main_menu = tk.Menu(self.root, tearoff=0, font=('Segoe UI', 9))
        self.main_menu.add_command(label="📋 Копировать", command=self.copy_selected)
        self.main_menu.add_command(label="📋 Копировать всё", command=self.copy_all)
        self.main_menu.add_separator()
        self.main_menu.add_command(label="🔍 Показать детали", command=self.show_details)

    def show_entry_menu(self, event):
        """Показ контекстного меню для поля ввода"""
        self.entry_menu.post(event.x_root, event.y_root)

    def cut_path(self):
        """Вырезать путь"""
        self.path_entry.event_generate("<<Cut>>")

    def copy_path(self):
        """Копировать путь"""
        self.path_entry.event_generate("<<Copy>>")

    def paste_path(self):
        """Вставить путь"""
        self.path_entry.event_generate("<<Paste>>")

    def clear_path(self):
        """Очистить поле пути"""
        self.path_var.set("")

    def select_all_path(self):
        """Выбрать всё в поле пути"""
        self.path_entry.focus_set()
        self.path_entry.select_range(0, tk.END)
        self.path_entry.icursor(tk.END)
        return "break"  # Предотвращаем дальнейшую обработку события

    def setup_bindings(self):
        """Настройка горячих клавиш"""
        # Глобальные горячие клавиши для главного окна
        self.root.bind("<Control-c>", self.on_global_copy)
        self.root.bind("<Control-C>", self.on_global_copy)
        self.root.bind("<Control-a>", self.on_global_select_all)
        self.root.bind("<Control-A>", self.on_global_select_all)

        # Enter для запуска обработки
        self.path_entry.bind("<Return>", lambda e: self.start_processing())

        # Защита от случайного двойного клика по заголовку
        self.table.bind("<Button-1>", self.on_table_click)

    def on_global_copy(self, event):
        """Глобальная обработка Ctrl+C"""
        # Проверяем, активен ли виджет ввода
        if self.root.focus_get() == self.path_entry:
            self.copy_path()
            return "break"

        # Иначе копируем из таблицы
        if self.table.focus_get() == self.table or self.root.focus_get() == self.table:
            self.copy_selected()
            return "break"

        # Если фокус на другом виджете, пропускаем

    def on_global_select_all(self, event):
        """Глобальная обработка Ctrl+A"""
        # Проверяем, активен ли виджет ввода
        if self.root.focus_get() == self.path_entry:
            self.select_all_path()
            return "break"

        # Иначе выделяем всё в таблице
        if self.table.focus_get() == self.table or self.root.focus_get() == self.table:
            self.copy_all()
            return "break"

        # Если фокус на другом виджете, пропускаем

    def on_table_click(self, event):
        """Обработка клика по таблице"""
        # Проверяем, что клик не по заголовку
        region = self.table.identify_region(event.x, event.y)
        if region == "heading":
            return

    def browse_folder(self):
        """Выбор папки через диалог"""
        folder = filedialog.askdirectory(title="Выберите папку с населенными пунктами")
        if folder:
            self.path_var.set(folder)

    def update_progress(self, current, total):
        """Обновление прогресса"""
        if total > 0:
            progress = (current / total) * 100
            self.progress_bar['value'] = progress
            self.status_label.config(text=f"Обработка: {current} из {total} населенных пунктов")
            self.root.update_idletasks()

    def start_processing(self):
        """Запуск обработки в отдельном потоке"""
        if self.processing:
            return

        folder = Path(self.path_var.get())

        if not folder.exists():
            messagebox.showerror("Ошибка", "Указанная папка не существует")
            return

        if not any(folder.iterdir()):
            messagebox.showerror("Ошибка", "Папка пуста")
            return

        # Очистка таблицы
        for row in self.table.get_children():
            self.table.delete(row)

        self.results = {}
        self.processing = True
        self.process_btn.config(state="disabled")
        self.progress_bar['value'] = 0

        # Запуск в отдельном потоке
        thread = threading.Thread(target=self.process_data, args=(folder,))
        thread.daemon = True
        thread.start()

    def process_data(self, folder):
        """Обработка данных в отдельном потоке"""
        try:
            processor = DataProcessor()
            results = processor.process_folder(folder, self.update_progress)

            # Обновление UI в главном потоке
            self.root.after(0, lambda: self.display_results(results))

        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Ошибка", f"Произошла ошибка: {str(e)}"))
        finally:
            self.root.after(0, self.finish_processing)

    def display_results(self, results):
        """Отображение результатов в таблице"""
        self.results = results
        single_district = 0
        multiple_districts = 0

        for settlement, data in results.items():
            districts = {}
            for index_data in data.values():
                if index_data.get("district"):
                    district = index_data["district"]
                    districts[district] = districts.get(district, 0) + 1

            count = len(data)

            if len(districts) == 1:
                district_text = list(districts.keys())[0]
                single_district += 1
                tags = ()
            else:
                district_text = "Несколько"
                multiple_districts += 1
                tags = ("multiple",)

            # Вставка в таблицу
            item = self.table.insert(
                "",
                "end",
                values=(settlement, count, district_text),
                tags=tags
            )

        # Настройка цветов для строк с несколькими районами
        self.table.tag_configure('multiple', background='#fff3cd')

        # Обновление статуса
        total = single_district + multiple_districts
        status_text = f"НП: {total} | Одинаковый район: {single_district} | Несколько районов: {multiple_districts}"
        self.status_label.config(text=status_text)

    def finish_processing(self):
        """Завершение обработки"""
        self.processing = False
        self.process_btn.config(state="normal")
        self.progress_bar['value'] = 100
        self.status_label.config(text="Обработка завершена")

    def sort_column(self, col):
        """Сортировка по колонке"""
        if self._sorting:
            return

        self._sorting = True

        try:
            # Получаем текущее состояние сортировки
            reverse = self.sort_state.get(col, False)

            # Собираем данные
            items = self.table.get_children("")
            if not items:
                return

            data = []
            for item in items:
                value = self.table.set(item, col)
                data.append((value, item))

            # Сортируем
            try:
                # Пробуем сортировать как числа
                data.sort(key=lambda x: int(x[0]) if x[0].isdigit() else x[0], reverse=reverse)
            except:
                # Если не числа - сортируем как строки
                data.sort(key=lambda x: x[0].lower(), reverse=reverse)

            # Перемещаем элементы
            for index, (_, item) in enumerate(data):
                self.table.move(item, "", index)

            # Меняем состояние сортировки
            self.sort_state[col] = not reverse

            # Сбрасываем выделение
            self.table.selection_remove(*self.table.selection())

        finally:
            self._sorting = False

    def copy_selected(self):
        """Копирование выбранных строк"""
        rows = self.table.selection()
        if not rows:
            return

        text = []
        for row in rows:
            values = self.table.item(row)["values"]
            text.append("\t".join(map(str, values)))

        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(text))
        self.status_label.config(text=f"Скопировано строк: {len(rows)}")

    def copy_all(self):
        """Копирование всех строк"""
        all_items = self.table.get_children()
        if not all_items:
            return
        self.table.selection_set(all_items)
        self.copy_selected()

    def show_main_menu(self, event):
        """Показ контекстного меню - сохраняем выделение"""
        selection = self.table.selection()
        iid = self.table.identify_row(event.y)

        if iid:
            if iid not in selection:
                self.table.selection_set(iid)

        self.main_menu.post(event.x_root, event.y_root)

    def on_double_click(self, event):
        """Обработка двойного клика"""
        region = self.table.identify_region(event.x, event.y)
        if region == "heading":
            return
        self.show_details()

    def show_details(self):
        """Показ окна с деталями"""
        selection = self.table.selection()
        if not selection:
            return

        item = selection[0]
        values = self.table.item(item)["values"]
        settlement = values[0]

        if settlement not in self.results:
            return

        data = self.results[settlement]
        districts = {}
        for index_data in data.values():
            if index_data.get("district"):
                district = index_data["district"]
                if district not in districts:
                    districts[district] = []
                if index_data.get("index"):
                    districts[district].append(index_data["index"])

        if len(districts) == 1:
            messagebox.showinfo(
                "Информация",
                f"В населенном пункте '{settlement}' все индексы принадлежат одному району: {list(districts.keys())[0]}"
            )
            return

        DetailWindow(self.root, settlement, data, self)

    def on_closing(self):
        """Закрытие приложения"""
        for window in self.detail_windows:
            try:
                if window.winfo_exists():
                    window.destroy()
            except:
                pass
        self.root.destroy()


# -------------------- окно деталей --------------------

class DetailWindow:
    def __init__(self, parent, settlement, data, main_app):
        self.main_app = main_app
        self.window = tk.Toplevel(parent)
        self.window.title(f"Детали: {settlement}")
        self.window.geometry("550x450")
        self.window.transient(parent)
        self.window.grab_set()

        # Переменные для сортировки
        self.sort_state = {}
        self._sorting = False

        if hasattr(parent, 'detail_windows'):
            parent.detail_windows.append(self.window)
            self.window.protocol("WM_DELETE_WINDOW", lambda: self.on_close(parent))

        # Заголовок
        title_frame = ttk.Frame(self.window, padding="10 10 10 5")
        title_frame.pack(fill="x")

        ttk.Label(
            title_frame,
            text=f"Детальный анализ: {settlement}",
            font=('Segoe UI', 12, 'bold')
        ).pack(anchor="w")

        # Статистика
        districts = {}
        for index_data in data.values():
            if index_data.get("district"):
                district = index_data["district"]
                if district not in districts:
                    districts[district] = []
                if index_data.get("index"):
                    districts[district].append(index_data["index"])

        stats = f"Всего индексов: {len(data)} | Районов: {len(districts)}"
        ttk.Label(title_frame, text=stats, font=('Segoe UI', 9)).pack(anchor="w", pady=(5, 0))

        district_list = ", ".join([f"{k} ({len(v)})" for k, v in districts.items()])
        ttk.Label(title_frame, text=f"Районы: {district_list}", font=('Segoe UI', 9)).pack(anchor="w", pady=(2, 0))

        ttk.Separator(title_frame, orient='horizontal').pack(fill="x", pady=10)

        # Таблица
        table_frame = ttk.Frame(self.window, padding="10 0 10 10")
        table_frame.pack(fill="both", expand=True)

        container = ttk.Frame(table_frame)
        container.pack(fill="both", expand=True)

        columns = ("index", "district")
        self.detail_table = ttk.Treeview(
            container,
            columns=columns,
            show="headings",
            selectmode="extended"
        )

        self.detail_table.heading("index", text="Индекс", command=lambda: self.sort_detail_column("index"))
        self.detail_table.heading("district", text="Кадастровый район",
                                  command=lambda: self.sort_detail_column("district"))

        self.detail_table.column("index", width=200, anchor="center")
        self.detail_table.column("district", width=250, anchor="center")

        yscroll = ttk.Scrollbar(container, orient="vertical", command=self.detail_table.yview)
        xscroll = ttk.Scrollbar(container, orient="horizontal", command=self.detail_table.xview)

        self.detail_table.configure(
            yscrollcommand=yscroll.set,
            xscrollcommand=xscroll.set
        )

        self.detail_table.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")

        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)

        # Заполнение данных
        for index_data in data.values():
            if index_data.get("index") and index_data.get("district"):
                self.detail_table.insert(
                    "",
                    "end",
                    values=(index_data["index"], index_data["district"])
                )

        # Контекстное меню для деталей
        self.detail_menu = tk.Menu(self.window, tearoff=0)
        self.detail_menu.add_command(label="📋 Копировать", command=self.copy_detail_selected)
        self.detail_menu.add_command(label="📋 Копировать всё", command=self.copy_detail_all)
        self.detail_table.bind("<Button-3>", self.show_detail_menu)

        # Горячие клавиши
        self.window.bind("<Control-c>", lambda e: self.copy_detail_selected())
        self.window.bind("<Control-C>", lambda e: self.copy_detail_selected())
        self.window.bind("<Control-a>", lambda e: self.copy_detail_all())
        self.window.bind("<Control-A>", lambda e: self.copy_detail_all())

        self.detail_table.bind("<Button-1>", self.on_detail_table_click)

    def on_detail_table_click(self, event):
        region = self.detail_table.identify_region(event.x, event.y)
        if region == "heading":
            return

    def sort_detail_column(self, col):
        """Сортировка в окне деталей"""
        if self._sorting:
            return

        self._sorting = True

        try:
            reverse = self.sort_state.get(col, False)

            items = self.detail_table.get_children("")
            if not items:
                return

            data = []
            for item in items:
                value = self.detail_table.set(item, col)
                data.append((value, item))

            try:
                data.sort(key=lambda x: int(x[0]) if x[0].isdigit() else x[0], reverse=reverse)
            except:
                data.sort(key=lambda x: x[0].lower(), reverse=reverse)

            for index, (_, item) in enumerate(data):
                self.detail_table.move(item, "", index)

            self.sort_state[col] = not reverse
            self.detail_table.selection_remove(*self.detail_table.selection())

        finally:
            self._sorting = False

    def copy_detail_selected(self):
        """Копирование выбранных строк в окне деталей"""
        rows = self.detail_table.selection()
        if not rows:
            return

        text = []
        for row in rows:
            values = self.detail_table.item(row)["values"]
            text.append("\t".join(map(str, values)))

        self.window.clipboard_clear()
        self.window.clipboard_append("\n".join(text))
        if self.main_app:
            self.main_app.status_label.config(text=f"Скопировано строк в деталях: {len(rows)}")

    def copy_detail_all(self):
        """Копирование всех строк в окне деталей"""
        all_items = self.detail_table.get_children()
        if not all_items:
            return
        self.detail_table.selection_set(all_items)
        self.copy_detail_selected()

    def show_detail_menu(self, event):
        selection = self.detail_table.selection()
        iid = self.detail_table.identify_row(event.y)

        if iid:
            if iid not in selection:
                self.detail_table.selection_set(iid)

        self.detail_menu.post(event.x_root, event.y_root)

    def on_close(self, parent):
        if self.window in parent.detail_windows:
            parent.detail_windows.remove(self.window)
        self.window.destroy()


# -------------------- запуск --------------------

if __name__ == "__main__":
    root = tk.Tk()
    app = MainApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()
    