from __future__ import annotations

import argparse
import os
import shutil
import sys
import threading
from pathlib import Path


def configure_tesseract() -> None:
    """Use an explicit setting first, then common Windows installations."""
    import pytesseract

    configured = os.environ.get("TESSERACT_CMD")
    candidates = [
        configured,
        shutil.which("tesseract"),
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            return


def run_cli(args) -> int:
    from app.services.folder_batch import run_folder_batch

    configure_tesseract()
    report = run_folder_batch(
        Path(args.folder),
        args.iin_bin or "",
        recursive=not args.no_recursive,
        analysis_mode=args.mode,
        save_individual=True,
        save_combined=False,
        progress=print,
    )
    print(
        f"\nГотово. Найдено файлов: {report.discovered}; "
        f"обработано: {report.processed}; совпало: {report.matched}; "
        f"ошибок: {report.failed}; "
        f"Excel-файлов: {len(report.outputs)}."
    )
    return 1 if report.failed else 0


def launch_gui() -> int:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("Пакетный анализ кредитного досье")
    root.geometry("820x650")
    root.minsize(700, 560)

    folder_var = tk.StringVar()
    bin_var = tk.StringVar()
    mode_var = tk.StringVar(value="auto")
    recursive_var = tk.BooleanVar(value=True)
    active_control = {"value": None}
    worker_active = {"value": False}

    frame = ttk.Frame(root, padding=18)
    frame.pack(fill="both", expand=True)
    ttk.Label(
        frame,
        text="Пакетный анализ документов",
        font=("Segoe UI", 16, "bold"),
    ).pack(anchor="w")
    ttk.Label(
        frame,
        text=(
            "Выберите папку. Программа обработает файлы по очереди, "
            "сохранит ровно один Excel рядом с каждым документом "
            "и позволит сделать паузу "
            "или остановиться после текущего файла."
        ),
        wraplength=760,
    ).pack(anchor="w", pady=(4, 16))

    folder_row = ttk.Frame(frame)
    folder_row.pack(fill="x")
    ttk.Label(folder_row, text="Папка с документами").pack(anchor="w")
    folder_entry_row = ttk.Frame(folder_row)
    folder_entry_row.pack(fill="x", pady=(4, 12))
    ttk.Entry(folder_entry_row, textvariable=folder_var).pack(
        side="left", fill="x", expand=True
    )

    def choose_folder():
        chosen = filedialog.askdirectory(title="Выберите папку с документами")
        if chosen:
            folder_var.set(chosen)

    ttk.Button(folder_entry_row, text="Выбрать…", command=choose_folder).pack(
        side="left", padx=(8, 0)
    )

    options = ttk.Frame(frame)
    options.pack(fill="x")
    ttk.Label(options, text="Фильтр по БИН/ИИН (необязательно)").grid(
        row=0, column=0, sticky="w"
    )
    ttk.Entry(options, textvariable=bin_var, width=28).grid(
        row=1, column=0, sticky="w", pady=(4, 12), padx=(0, 24)
    )
    ttk.Label(options, text="Режим").grid(row=0, column=1, sticky="w")
    mode_box = ttk.Combobox(
        options,
        textvariable=mode_var,
        state="readonly",
        values=("auto", "fast", "standard", "accurate"),
        width=18,
    )
    mode_box.grid(row=1, column=1, sticky="w", pady=(4, 12))
    ttk.Label(
        options,
        text="Оставьте поле пустым, чтобы анализировать все документы.",
        foreground="#555555",
    ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(0, 10))

    ttk.Checkbutton(
        frame, text="Искать также во вложенных папках", variable=recursive_var
    ).pack(anchor="w")
    ttk.Label(
        frame,
        text=(
            "Результат: один файл АНАЛИЗ_<имя документа>.xlsx на каждый "
            "исходный документ. Повторный запуск обновляет этот же Excel."
        ),
        foreground="#2f5f3f",
        wraplength=760,
    ).pack(anchor="w", pady=(6, 0))

    log_box = tk.Text(frame, height=18, wrap="word", state="disabled")
    log_box.pack(fill="both", expand=True, pady=(16, 12))

    def log(message: str):
        def append():
            log_box.configure(state="normal")
            log_box.insert("end", message + "\n")
            log_box.see("end")
            log_box.configure(state="disabled")
        root.after(0, append)

    button_row = ttk.Frame(frame)
    button_row.pack(fill="x")
    start_button = ttk.Button(button_row, text="Начать анализ")
    start_button.pack(side="left")
    pause_button = ttk.Button(button_row, text="Пауза", state="disabled")
    pause_button.pack(side="left", padx=(8, 0))
    stop_button = ttk.Button(button_row, text="Остановить", state="disabled")
    stop_button.pack(side="left", padx=(8, 0))

    def close_window():
        control = active_control["value"]
        if worker_active["value"] and control is not None:
            if not messagebox.askyesno(
                "Анализ выполняется",
                "Остановить обработку после текущего файла и закрыть окно?",
            ):
                return
            control.stop()
        root.destroy()

    ttk.Button(button_row, text="Закрыть", command=close_window).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", close_window)

    def worker(settings, control):
        try:
            from app.services.folder_batch import run_folder_batch

            configure_tesseract()
            report = run_folder_batch(
                Path(settings["folder"]),
                settings["iin_bin"],
                recursive=settings["recursive"],
                analysis_mode=settings["mode"],
                save_individual=True,
                save_combined=False,
                progress=log,
                control=control,
            )
            heading = "Обработка остановлена" if report.stopped else "Готово"
            message = (
                f"{heading}.\n\nНайдено файлов: {report.discovered}\n"
                f"Обработано: {report.processed}\n"
                f"Совпало: {report.matched}\nОшибок: {report.failed}\n"
                f"Создано Excel: {len(report.outputs)}"
            )
            root.after(
                0,
                lambda title=heading, body=message: messagebox.showinfo(title, body),
            )
        except Exception as exc:
            log(f"Ошибка: {exc}")
            error_message = str(exc)
            root.after(
                0, lambda message=error_message: messagebox.showerror("Ошибка", message)
            )
        finally:
            worker_active["value"] = False
            active_control["value"] = None
            def reset_buttons():
                start_button.configure(state="normal")
                pause_button.configure(state="disabled", text="Пауза")
                stop_button.configure(state="disabled")
            root.after(0, reset_buttons)

    def toggle_pause():
        control = active_control["value"]
        if control is None:
            return
        if control.paused:
            control.resume()
            pause_button.configure(text="Пауза")
            log("Продолжение: будет запущен следующий файл.")
        else:
            control.pause()
            pause_button.configure(text="Продолжить")
            log(
                "Пауза запрошена. Текущий файл завершится, "
                "следующий не начнётся."
            )

    def stop():
        control = active_control["value"]
        if control is None:
            return
        control.stop()
        pause_button.configure(state="disabled", text="Пауза")
        stop_button.configure(state="disabled")
        log(
            "Остановка запрошена. Текущий файл завершится; "
            "оставшиеся файлы не будут обработаны."
        )

    def start():
        if not folder_var.get().strip():
            messagebox.showwarning("Не выбрана папка", "Сначала выберите папку.")
            return
        start_button.configure(state="disabled")
        log_box.configure(state="normal")
        log_box.delete("1.0", "end")
        log_box.configure(state="disabled")
        settings = {
            "folder": folder_var.get(),
            "iin_bin": bin_var.get(),
            "recursive": recursive_var.get(),
            "mode": mode_var.get(),
        }
        from app.services.folder_batch import BatchControl

        control = BatchControl()
        active_control["value"] = control
        worker_active["value"] = True
        pause_button.configure(state="normal", text="Пауза")
        stop_button.configure(state="normal")
        threading.Thread(
            target=worker, args=(settings, control), daemon=True
        ).start()

    start_button.configure(command=start)
    pause_button.configure(command=toggle_pause)
    stop_button.configure(command=stop)
    root.mainloop()
    return 0


def parse_args():
    parser = argparse.ArgumentParser(
        description="Пакетный анализ папки с документами."
    )
    parser.add_argument("--folder", help="Папка с документами")
    parser.add_argument("--bin", dest="iin_bin", help="12-значный БИН/ИИН")
    parser.add_argument(
        "--mode",
        choices=("auto", "fast", "standard", "accurate"),
        default="auto",
    )
    parser.add_argument("--no-recursive", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_args()
    try:
        sys.exit(run_cli(arguments) if arguments.folder else launch_gui())
    except KeyboardInterrupt:
        sys.exit(130)
