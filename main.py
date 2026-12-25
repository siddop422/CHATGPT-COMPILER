import os
import re
import sys
import shutil
import tempfile
import subprocess
import threading
import webbrowser
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_NAME = "CompileDesk"
APP_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
BUILD_DIR = APP_DIR / "builds"

LANGUAGES = {
    "Python": {"ext": ".py", "tool": "Python", "sample": 'print("Hello from CompileDesk!")\n'},
    "C": {"ext": ".c", "tool": "GCC / Clang", "sample": '#include <stdio.h>\n\nint main(void) {\n    printf("Hello from CompileDesk!\\n");\n    return 0;\n}\n'},
    "C++": {"ext": ".cpp", "tool": "G++ / Clang++", "sample": '#include <iostream>\n\nint main() {\n    std::cout << "Hello from CompileDesk!" << std::endl;\n    return 0;\n}\n'},
    "Java": {"ext": ".java", "tool": "Java JDK", "sample": 'public class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello from CompileDesk!");\n    }\n}\n'},
    "JavaScript": {"ext": ".js", "tool": "Node.js", "sample": 'console.log("Hello from CompileDesk!");\n'},
    "Go": {"ext": ".go", "tool": "Go", "sample": 'package main\n\nimport "fmt"\n\nfunc main() {\n    fmt.Println("Hello from CompileDesk!")\n}\n'},
    "Rust": {"ext": ".rs", "tool": "Rust", "sample": 'fn main() {\n    println!("Hello from CompileDesk!");\n}\n'},
    "C#": {"ext": ".cs", "tool": ".NET SDK", "sample": 'using System;\n\nclass Program {\n    static void Main() {\n        Console.WriteLine("Hello from CompileDesk!");\n    }\n}\n'},
    "PHP": {"ext": ".php", "tool": "PHP", "sample": '<?php\necho "Hello from CompileDesk!" . PHP_EOL;\n'},
    "Ruby": {"ext": ".rb", "tool": "Ruby", "sample": 'puts "Hello from CompileDesk!"\n'},
    "Bash": {"ext": ".sh", "tool": "Bash", "sample": '#!/usr/bin/env bash\necho "Hello from CompileDesk!"\n'},
    "PowerShell": {"ext": ".ps1", "tool": "PowerShell", "sample": 'Write-Output "Hello from CompileDesk!"\n'},
    "HTML": {"ext": ".html", "tool": "Web browser", "sample": '<!doctype html>\n<html>\n<head>\n  <meta charset="utf-8">\n  <title>Hello</title>\n  <style>body { font: 20px sans-serif; padding: 2rem; background: #101722; color: white; }</style>\n</head>\n<body>\n  <h1>Hello from CompileDesk!</h1>\n  <p>Edit this file and click Run to preview it in your browser.</p>\n</body>\n</html>\n'},
}

KEYWORDS = set((
    "and as assert async await break class continue def del elif else except False finally "
    "for from global if import in is lambda None nonlocal not or pass raise return True "
    "try while with yield const let var function new this public private static void int "
    "float double char bool string return include using namespace std class struct enum "
    "package import func go defer select case switch default fallthrough type map range "
    "fn let mut impl trait pub mod use match loop move self Self true false null"
).split())


def find_command(*names):
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def python_command():
    if os.name == "nt":
        launcher = find_command("py")
        if launcher:
            return [launcher, "-3"]
    executable = find_command("python", "python3")
    if executable:
        return [executable]
    if not getattr(sys, "frozen", False):
        return [sys.executable]
    return None


class CodeEditor(tk.Frame):
    def __init__(self, parent, on_change=None):
        super().__init__(parent, bg="#111821")
        self.on_change = on_change
        self._highlight_job = None
        self.gutter = tk.Canvas(self, width=48, bg="#151e29", highlightthickness=0)
        self.gutter.pack(side="left", fill="y")
        self.text = tk.Text(
            self, wrap="none", undo=True, maxundo=-1, bg="#111821", fg="#d8e1ec",
            insertbackground="#ffffff", selectbackground="#294968",
            selectforeground="#ffffff", relief="flat", borderwidth=0,
            padx=12, pady=12, font=("Consolas", 11), spacing1=1,
            tabs=("2c",), yscrollcommand=self._on_scroll
        )
        self.text.pack(side="left", fill="both", expand=True)
        self.scroll = ttk.Scrollbar(self, orient="vertical", command=self._scroll)
        self.scroll.pack(side="right", fill="y")
        self.text.bind("<KeyRelease>", self._edited)
        self.text.bind("<MouseWheel>", lambda _e: self.redraw_numbers())
        self.text.bind("<ButtonRelease-1>", lambda _e: self.redraw_numbers())
        self.text.bind("<<Modified>>", self._modified)
        for tag, color in {
            "keyword": "#c792ea", "string": "#c3e88d", "comment": "#718096",
            "number": "#f78c6c"
        }.items():
            self.text.tag_configure(tag, foreground=color)
        self.text.edit_modified(False)
        self.redraw_numbers()

    def _on_scroll(self, first, last):
        self.scroll.set(first, last)
        self.redraw_numbers()

    def _scroll(self, *args):
        self.text.yview(*args)
        self.redraw_numbers()

    def _modified(self, _event=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            if self.on_change:
                self.on_change()

    def _edited(self, _event=None):
        self.redraw_numbers()
        if self._highlight_job:
            self.after_cancel(self._highlight_job)
        self._highlight_job = self.after(180, self.highlight)

    def redraw_numbers(self):
        self.gutter.delete("all")
        try:
            first_line = int(self.text.index("@0,0").split(".")[0])
            height = self.text.winfo_height()
            line = first_line
            while True:
                info = self.text.dlineinfo(f"{line}.0")
                if info is None:
                    if line > first_line + 1:
                        break
                    y = 12
                else:
                    y = info[1]
                if y > height:
                    break
                self.gutter.create_text(
                    38, y, anchor="ne", text=str(line), fill="#687789",
                    font=("Consolas", 10)
                )
                line += 1
                if line > first_line + 400:
                    break
        except tk.TclError:
            pass

    def highlight(self):
        self._highlight_job = None
        try:
            source = self.text.get("1.0", "end-1c")
            if len(source) > 100000:
                return
            for tag in ("keyword", "string", "comment", "number"):
                self.text.tag_remove(tag, "1.0", "end")
            patterns = [
                ("comment", r"#.*|//.*|/\*[\s\S]*?\*/"),
                ("string", r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''),
                ("number", r"\b\d+(?:\.\d+)?\b"),
                ("keyword", r"\b(?:" + "|".join(sorted(KEYWORDS)) + r")\b"),
            ]
            for tag, pattern in patterns:
                for match in re.finditer(pattern, source):
                    start = f"1.0+{match.start()}c"
                    end = f"1.0+{match.end()}c"
                    self.text.tag_add(tag, start, end)
        except (tk.TclError, re.error):
            pass

    def get(self):
        return self.text.get("1.0", "end-1c")

    def set(self, value):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", value)
        self.text.edit_modified(False)
        self.redraw_numbers()
        self.highlight()

    def focus_editor(self):
        self.text.focus_set()


class CompileDesk:
    def __init__(self, root):
        self.root = root
        self.root.title("CompileDesk — Simple coding workspace")
        self.root.geometry("1180x780")
        self.root.minsize(900, 620)
        self.root.configure(bg="#0c1118")
        self.file_path = None
        self.dirty = False
        self.busy = False
        self.language = tk.StringVar(value="Python")
        self.status = tk.StringVar(value="Ready")
        self.tool_status = tk.StringVar()
        self._configure_style()
        self._build_ui()
        self._set_sample("Python")
        self.refresh_tool_status()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind("<Control-n>", lambda _e: self.new_file())
        self.root.bind("<Control-o>", lambda _e: self.open_file())
        self.root.bind("<Control-s>", lambda _e: self.save_file())
        self.root.bind("<F5>", lambda _e: self.run_code())
        self.root.bind("<Control-F5>", lambda _e: self.run_code(build_only=True))
        self.root.bind("<Control-Return>", lambda _e: self.run_code())

    def _configure_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#0c1118")
        style.configure("Panel.TFrame", background="#151e29")
        style.configure("TLabel", background="#0c1118", foreground="#dce5ef", font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background="#151e29", foreground="#91a1b4", font=("Segoe UI", 8))
        style.configure("TCombobox", fieldbackground="#202c3b", background="#202c3b", foreground="#e7edf5")
        style.map("TCombobox", fieldbackground=[("readonly", "#202c3b")], foreground=[("readonly", "#e7edf5")])
        style.configure("Vertical.TScrollbar", background="#253344", troughcolor="#111821", bordercolor="#111821")
        style.configure("Horizontal.TScrollbar", background="#253344", troughcolor="#111821", bordercolor="#111821")

    def _button(self, parent, label, command, primary=False):
        color = "#2369aa" if primary else "#202c3b"
        active = "#2d7bc2" if primary else "#2b3b4e"
        return tk.Button(
            parent, text=label, command=command, bg=color, fg="#ffffff",
            activebackground=active, activeforeground="#ffffff",
            relief="flat", bd=0, padx=13, pady=8,
            font=("Segoe UI Semibold", 9), cursor="hand2"
        )

    def _build_ui(self):
        header = tk.Frame(self.root, bg="#121a24", height=58)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)
        brand = tk.Frame(header, bg="#121a24")
        brand.pack(side="left", padx=18)
        tk.Label(brand, text="CompileDesk", bg="#121a24", fg="#f2f6fb",
                 font=("Segoe UI Semibold", 15)).pack(anchor="w", pady=(7, 0))
        tk.Label(brand, text="A simpler place to write and run code",
                 bg="#121a24", fg="#8698ad", font=("Segoe UI", 8)).pack(anchor="w")
        actions = tk.Frame(header, bg="#121a24")
        actions.pack(side="right", padx=14)
        self.run_button = self._button(actions, "▶  Run  F5", self.run_code, True)
        self.run_button.pack(side="left", padx=4, pady=10)
        self.build_button = self._button(actions, "⚙  Build  Ctrl+F5", lambda: self.run_code(build_only=True))
        self.build_button.pack(side="left", padx=4, pady=10)
        self._button(actions, "Open", self.open_file).pack(side="left", padx=4, pady=10)
        self._button(actions, "Save", self.save_file).pack(side="left", padx=4, pady=10)

        body = tk.Frame(self.root, bg="#0c1118")
        body.pack(fill="both", expand=True, padx=12, pady=(10, 8))

        side = tk.Frame(body, bg="#151e29", width=205)
        side.pack(side="left", fill="y", padx=(0, 10))
        side.pack_propagate(False)
        tk.Label(side, text="WORKSPACE", bg="#151e29", fg="#7f91a7",
                 font=("Segoe UI Semibold", 8)).pack(anchor="w", padx=14, pady=(16, 8))
        tk.Label(side, text="Language", bg="#151e29", fg="#dce5ef",
                 font=("Segoe UI Semibold", 9)).pack(anchor="w", padx=14)
        self.language_box = ttk.Combobox(
            side, textvariable=self.language, values=list(LANGUAGES.keys()),
            state="readonly", width=20
        )
        self.language_box.pack(fill="x", padx=12, pady=(6, 14))
        self.language_box.bind("<<ComboboxSelected>>", self._language_changed)

        tk.Frame(side, bg="#29384a", height=1).pack(fill="x", padx=12, pady=3)
        tk.Label(side, text="COMPILER STATUS", bg="#151e29", fg="#7f91a7",
                 font=("Segoe UI Semibold", 8)).pack(anchor="w", padx=14, pady=(12, 7))
        self.tool_title = tk.Label(side, text="", bg="#151e29", fg="#e4edf7",
                                   font=("Segoe UI Semibold", 9), anchor="w")
        self.tool_title.pack(fill="x", padx=14)
        self.tool_badge = tk.Label(side, text="", bg="#273b32", fg="#91dfac",
                                   font=("Segoe UI", 8), padx=7, pady=4, anchor="w")
        self.tool_badge.pack(fill="x", padx=12, pady=(6, 5))
        self.tool_detail = tk.Label(side, text="", bg="#151e29", fg="#91a1b4",
                                    justify="left", wraplength=175, font=("Segoe UI", 8))
        self.tool_detail.pack(fill="x", padx=14)
        tk.Button(side, text="↻  Check again", command=self.refresh_tool_status,
                  bg="#202c3b", fg="#cbd6e3", activebackground="#2b3b4e",
                  activeforeground="#ffffff", relief="flat", bd=0,
                  font=("Segoe UI", 8), pady=6).pack(fill="x", padx=12, pady=(8, 12))

        tk.Frame(side, bg="#29384a", height=1).pack(fill="x", padx=12, pady=3)
        tk.Label(side, text="QUICK START", bg="#151e29", fg="#7f91a7",
                 font=("Segoe UI Semibold", 8)).pack(anchor="w", padx=14, pady=(12, 7))
        tk.Label(side, text="Load a ready-to-run example:",
                 bg="#151e29", fg="#a7b5c6", font=("Segoe UI", 8),
                 wraplength=175, justify="left").pack(anchor="w", padx=14, pady=(0, 8))
        self._button(side, "Hello world", self.load_example).pack(fill="x", padx=12, pady=3)
        self._button(side, "Clear editor", self.clear_editor).pack(fill="x", padx=12, pady=3)
        tk.Label(side, text="Tip: F5 runs your code.\nCtrl + S saves your file.",
                 bg="#151e29", fg="#728399", font=("Segoe UI", 8),
                 justify="left").pack(anchor="w", padx=14, pady=(18, 0))

        main = tk.Frame(body, bg="#0c1118")
        main.pack(side="left", fill="both", expand=True)
        file_bar = tk.Frame(main, bg="#151e29", height=38)
        file_bar.pack(fill="x")
        file_bar.pack_propagate(False)
        self.file_label = tk.Label(file_bar, text="●  Untitled.py",
                                   bg="#151e29", fg="#b8c5d4",
                                   font=("Segoe UI", 9), anchor="w")
        self.file_label.pack(side="left", padx=13, fill="y")
        tk.Label(file_bar, text="EDITOR", bg="#151e29", fg="#8193a8",
                 font=("Segoe UI Semibold", 8)).pack(side="right", padx=13)

        split = tk.PanedWindow(main, orient="vertical", bg="#0c1118",
                               sashwidth=6, sashrelief="flat", borderwidth=0)
        split.pack(fill="both", expand=True, pady=(7, 0))
        editor_frame = tk.Frame(split, bg="#111821")
        self.editor = CodeEditor(editor_frame, self._on_edit)
        self.editor.pack(fill="both", expand=True)
        split.add(editor_frame, minsize=200, stretch="always")

        output_frame = tk.Frame(split, bg="#151e29")
        output_header = tk.Frame(output_frame, bg="#151e29", height=36)
        output_header.pack(fill="x")
        output_header.pack_propagate(False)
        tk.Label(output_header, text="OUTPUT", bg="#151e29", fg="#91a1b4",
                 font=("Segoe UI Semibold", 8)).pack(side="left", padx=13)
        self.output_state = tk.Label(output_header, text="Waiting for a run",
                                     bg="#151e29", fg="#77899f", font=("Segoe UI", 8))
        self.output_state.pack(side="left", padx=8)
        tk.Button(output_header, text="Clear", command=self.clear_output,
                  bg="#202c3b", fg="#b8c5d4", activebackground="#2b3b4e",
                  activeforeground="#ffffff", relief="flat", bd=0,
                  font=("Segoe UI", 8), padx=10, pady=4).pack(side="right", padx=10)
        self.output = tk.Text(output_frame, height=9, wrap="word", bg="#101720",
                              fg="#c9d5e3", insertbackground="#ffffff",
                              relief="flat", bd=0, padx=13, pady=10,
                              font=("Consolas", 9), state="disabled")
        self.output.pack(fill="both", expand=True, padx=1, pady=(0, 1))
        self.output.tag_configure("error", foreground="#ff8c8c")
        self.output.tag_configure("success", foreground="#92dfa9")
        split.add(output_frame, minsize=115)

        footer = tk.Frame(self.root, bg="#121a24", height=28)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)
        tk.Label(footer, textvariable=self.status, bg="#121a24", fg="#91a1b4",
                 font=("Segoe UI", 8), anchor="w").pack(side="left", padx=13, fill="y")
        tk.Label(footer, text="LOCAL • NO CLOUD REQUIRED", bg="#121a24",
                 fg="#65778c", font=("Segoe UI", 8)).pack(side="right", padx=13)

    def _on_edit(self):
        self.dirty = True
        self._update_file_label()

    def _update_file_label(self):
        name = self.file_path.name if self.file_path else f"Untitled{LANGUAGES[self.language.get()]['ext']}"
        self.file_label.config(text=("●  " if self.dirty else "   ") + name + ("  •" if self.dirty else ""))

    def _set_sample(self, language):
        self.editor.set(LANGUAGES[language]["sample"])
        self.dirty = False
        self.file_path = None
        self._update_file_label()
        self.status.set(f"{language} example loaded")

    def _language_changed(self, _event=None):
        language = self.language.get()
        self.refresh_tool_status()
        self.status.set(f"Selected {language}. Existing code has been kept.")

    def refresh_tool_status(self):
        language = self.language.get()
        tool = LANGUAGES[language]["tool"]
        command = None
        detail = ""
        if language == "Python":
            command = python_command()
            detail = "Uses an installed Python 3 interpreter."
        elif language in ("C", "C++"):
            names = ("gcc", "clang") if language == "C" else ("g++", "clang++")
            command = find_command(*names)
            detail = "Install MinGW-w64 or LLVM and add it to PATH."
        elif language == "Java":
            command = find_command("javac") and find_command("java")
            detail = "Install a Java JDK (not only a JRE)."
        elif language == "JavaScript":
            command = find_command("node")
            detail = "Install Node.js to run JavaScript."
        elif language == "Go":
            command = find_command("go")
            detail = "Install the Go SDK."
        elif language == "Rust":
            command = find_command("rustc")
            detail = "Install Rust using rustup."
        elif language == "C#":
            command = find_command("dotnet")
            detail = "Install the .NET SDK."
        elif language == "PHP":
            command = find_command("php")
            detail = "Install PHP and add php.exe to PATH."
        elif language == "Ruby":
            command = find_command("ruby")
            detail = "Install Ruby."
        elif language == "Bash":
            command = find_command("bash", "sh")
            detail = "Install Git for Windows (Git Bash) or another Bash shell."
        elif language == "PowerShell":
            command = find_command("pwsh", "powershell")
            detail = "Windows PowerShell is included with Windows."
        elif language == "HTML":
            command = True
            detail = "Opens your HTML file in the default browser."
        self.tool_title.config(text=tool)
        if command:
            self.tool_badge.config(text="●  AVAILABLE", bg="#203b30", fg="#91dfac")
            self.tool_detail.config(text=detail)
        else:
            self.tool_badge.config(text="●  NOT FOUND", bg="#40292a", fg="#ffaaaa")
            self.tool_detail.config(text=detail + "\n\nCompileDesk does not download tools. Install the compiler, reopen the app, then check again.")

    def load_example(self):
        language = self.language.get()
        if self.dirty and not messagebox.askyesno("Replace code?", "Replace the current editor contents with the example?"):
            return
        self._set_sample(language)

    def clear_editor(self):
        if self.dirty and not messagebox.askyesno("Clear editor?", "Discard the current unsaved changes?"):
            return
        self.editor.set("")
        self.file_path = None
        self.dirty = False
        self._update_file_label()
        self.status.set("Editor cleared")

    def _confirm_discard(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("Unsaved changes", "Save your changes before continuing?")
        if answer is None:
            return False
        if answer:
            return self.save_file()
        return True

    def new_file(self):
        if not self._confirm_discard():
            return
        self.file_path = None
        self.editor.set("")
        self.dirty = False
        self._update_file_label()
        self.status.set("New file")

    def open_file(self):
        if not self._confirm_discard():
            return
        path = filedialog.askopenfilename(
            title="Open source file",
            filetypes=[
                ("Code files", "*.py *.c *.h *.cpp *.cc *.cxx *.java *.js *.go *.rs *.cs *.php *.rb *.sh *.ps1 *.html"),
                ("All files", "*.*")
            ]
        )
        if not path:
            return
        try:
            file_path = Path(path)
            content = file_path.read_text(encoding="utf-8-sig")
            self.editor.set(content)
            self.file_path = file_path
            self.dirty = False
            self._select_language_for_path(file_path)
            self._update_file_label()
            self.status.set(f"Opened {file_path.name}")
        except Exception as exc:
            messagebox.showerror("Open failed", str(exc))

    def _select_language_for_path(self, path):
        extension_map = {item["ext"]: name for name, item in LANGUAGES.items()}
        language = extension_map.get(path.suffix.lower())
        if language:
            self.language.set(language)
            self.refresh_tool_status()

    def save_file(self):
        if self.file_path is None:
            path = filedialog.asksaveasfilename(
                title="Save source file",
                defaultextension=LANGUAGES[self.language.get()]["ext"],
                initialfile="main" + LANGUAGES[self.language.get()]["ext"],
                filetypes=[("Source file", "*" + LANGUAGES[self.language.get()]["ext"]), ("All files", "*.*")]
            )
            if not path:
                return False
            self.file_path = Path(path)
        try:
            self.file_path.write_text(self.editor.get(), encoding="utf-8")
            self.dirty = False
            self._update_file_label()
            self.status.set(f"Saved {self.file_path.name}")
            return True
        except Exception as exc:
            messagebox.showerror("Save failed", str(exc))
            return False

    def clear_output(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")
        self.output_state.config(text="Waiting for a run", fg="#77899f")

    def _write_output(self, text, success=None):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        tag = "success" if success is True else "error" if success is False else None
        if text:
            self.output.insert("end", text, tag)
        self.output.see("end")
        self.output.configure(state="disabled")
        if success is True:
            self.output_state.config(text="Completed", fg="#92dfa9")
        elif success is False:
            self.output_state.config(text="Needs attention", fg="#ff9c9c")
        else:
            self.output_state.config(text="Running…", fg="#e8c77a")

    def run_code(self, build_only=False):
        if self.busy:
            return
        language = self.language.get()
        source = self.editor.get()
        if not source.strip():
            messagebox.showinfo("Nothing to run", "Write some code first, or load the Hello world example.")
            return
        if language == "HTML" and not build_only:
            self._preview_html(source)
            return
        if language == "HTML" and build_only:
            self._preview_html(source)
            return
        self.busy = True
        self.run_button.config(state="disabled", text="Running…")
        self.build_button.config(state="disabled")
        self.status.set("Preparing " + language + "…")
        self._write_output("Working…", None)
        thread = threading.Thread(target=self._worker, args=(language, source, build_only), daemon=True)
        thread.start()

    def _preview_html(self, source):
        try:
            preview_dir = APP_DIR / "previews"
            preview_dir.mkdir(parents=True, exist_ok=True)
            path = preview_dir / "preview.html"
            path.write_text(source, encoding="utf-8")
            webbrowser.open(path.resolve().as_uri())
            self._write_output("HTML preview opened in your default browser.\nFile: " + str(path), True)
            self.status.set("HTML preview opened")
        except Exception as exc:
            self._write_output("Could not open preview:\n" + str(exc), False)
            self.status.set("Preview failed")

    def _run_process(self, command, cwd, timeout=50):
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        return subprocess.run(
            command, cwd=str(cwd), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=creationflags
        )

    def _worker(self, language, source, build_only):
        try:
            BUILD_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            workdir = BUILD_DIR / (language.lower().replace("#", "sharp") + "-" + stamp)
            workdir.mkdir(parents=True, exist_ok=True)
            result_text, success = self._execute(language, source, workdir, build_only)
        except subprocess.TimeoutExpired:
            result_text, success = "The process exceeded its time limit and was stopped.", False
        except Exception as exc:
            result_text, success = "CompileDesk error:\n" + str(exc), False
        self.root.after(0, self._finish_action, result_text, success)

    def _execute(self, language, source, folder, build_only):
        def run(command, timeout=60):
            proc = self._run_process(command, folder, timeout)
            output = (proc.stdout or "") + (proc.stderr or "")
            return proc.returncode == 0, output, proc.returncode

        ext = LANGUAGES[language]["ext"]
        if language == "Python":
            runner = python_command()
            if not runner:
                return "Python 3 was not found. Install Python and add it to PATH, then click Check again.", False
            path = folder / ("main" + ext)
            path.write_text(source, encoding="utf-8")
            if build_only:
                return "Python is interpreted, so there is no separate build step. Use Run to execute this file.", True
            ok, output, code = run(runner + [str(path)], 50)
        elif language in ("C", "C++"):
            compiler_names = ("gcc", "clang") if language == "C" else ("g++", "clang++")
            compiler = find_command(*compiler_names)
            if not compiler:
                return f"{language} compiler not found. Install MinGW-w64 or LLVM and add it to PATH.", False
            path = folder / ("main" + ext)
            output_path = folder / ("program.exe" if os.name == "nt" else "program")
            path.write_text(source, encoding="utf-8")
            flags = ["-std=c11"] if language == "C" else ["-std=c++17"]
            ok, output, code = run([compiler, *flags, "-O2", str(path), "-o", str(output_path)], 100)
            if not ok:
                return "BUILD FAILED\n\n" + output, False
            if build_only:
                return "Build succeeded.\nExecutable created at:\n" + str(output_path) + ("\n\n" + output if output else ""), True
            ok, program_output, code = run([str(output_path)], 30)
            return "Build succeeded.\n\n" + (program_output or "(Program finished with no output.)") + f"\n\nExit code: {code}\nExecutable: {output_path}", ok
        elif language == "Java":
            javac, java = find_command("javac"), find_command("java")
            if not javac or not java:
                return "Java JDK was not found. Install a JDK and add its bin folder to PATH.", False
            match = re.search(r"\b(?:public\s+)?class\s+([A-Za-z_]\w*)", source)
            class_name = match.group(1) if match else "Main"
            path = folder / (class_name + ".java")
            classes = folder / "classes"
            classes.mkdir()
            path.write_text(source, encoding="utf-8")
            ok, output, code = run([javac, "-encoding", "UTF-8", "-d", str(classes), str(path)], 100)
            if not ok:
                return "BUILD FAILED\n\n" + output, False
            if build_only:
                return "Build succeeded.\nCompiled classes are in:\n" + str(classes) + ("\n\n" + output if output else ""), True
            ok, program_output, code = run([java, "-cp", str(classes), class_name], 30)
            return "Build succeeded.\n\n" + (program_output or "(Program finished with no output.)") + f"\n\nExit code: {code}", ok
        elif language == "JavaScript":
            node = find_command("node")
            if not node:
                return "Node.js was not found. Install Node.js to run JavaScript.", False
            path = folder / "main.js"
            path.write_text(source, encoding="utf-8")
            if build_only:
                return "JavaScript is normally run by Node.js. Use Run to execute this file.", True
            ok, output, code = run([node, str(path)], 50)
        elif language == "Go":
            go = find_command("go")
            if not go:
                return "Go was not found. Install the Go SDK and add it to PATH.", False
            path = folder / "main.go"
            path.write_text(source, encoding="utf-8")
            if build_only:
                output_path = folder / ("program.exe" if os.name == "nt" else "program")
                ok, output, code = run([go, "build", "-o", str(output_path), str(path)], 120)
                return ("Build succeeded.\nExecutable: " + str(output_path) + ("\n\n" + output if output else ""), True) if ok else ("BUILD FAILED\n\n" + output, False)
            ok, output, code = run([go, "run", str(path)], 90)
        elif language == "Rust":
            rustc = find_command("rustc")
            if not rustc:
                return "Rust compiler was not found. Install Rust using rustup.", False
            path = folder / "main.rs"
            output_path = folder / ("program.exe" if os.name == "nt" else "program")
            path.write_text(source, encoding="utf-8")
            ok, output, code = run([rustc, "-O", str(path), "-o", str(output_path)], 120)
            if not ok:
                return "BUILD FAILED\n\n" + output, False
            if build_only:
                return "Build succeeded.\nExecutable: " + str(output_path) + ("\n\n" + output if output else ""), True
            ok, program_output, code = run([str(output_path)], 30)
            return "Build succeeded.\n\n" + (program_output or "(Program finished with no output.)") + f"\n\nExit code: {code}", ok
        elif language == "C#":
            dotnet = find_command("dotnet")
            if not dotnet:
                return ".NET SDK was not found. Install the .NET SDK.", False
            project = folder / "App"
            project.mkdir()
            (project / "App.csproj").write_text(
                '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net8.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable></PropertyGroup></Project>',
                encoding="utf-8"
            )
            (project / "Program.cs").write_text(source, encoding="utf-8")
            out_dir = folder / "output"
            ok, output, code = run([dotnet, "build", str(project), "-o", str(out_dir), "--nologo", "-v", "quiet"], 150)
            if not ok:
                return "BUILD FAILED\n\n" + output, False
            if build_only:
                return "Build succeeded.\nOutput folder: " + str(out_dir) + ("\n\n" + output if output else ""), True
            ok, program_output, code = run([dotnet, str(out_dir / "App.dll")], 40)
            return "Build succeeded.\n\n" + (program_output or "(Program finished with no output.)") + f"\n\nExit code: {code}", ok
        elif language in ("PHP", "Ruby", "Bash", "PowerShell"):
            config = {
                "PHP": (("php",), "main.php"),
                "Ruby": (("ruby",), "main.rb"),
                "Bash": (("bash", "sh"), "main.sh"),
                "PowerShell": (("pwsh", "powershell"), "main.ps1"),
            }
            names, filename = config[language]
            executable = find_command(*names)
            if not executable:
                return LANGUAGES[language]["tool"] + " was not found. Install it and add it to PATH.", False
            path = folder / filename
            path.write_text(source, encoding="utf-8")
            if build_only:
                return language + " is interpreted. Use Run to execute this file.", True
            args = [executable, "-File", str(path)] if language == "PowerShell" else [executable, str(path)]
            ok, output, code = run(args, 60)
        else:
            return "This language is not supported yet.", False

        if ok:
            return (output if output.strip() else "Program finished successfully with no output.") + f"\n\nExit code: {code}", True
        return (output if output.strip() else "The program exited with an error.") + f"\n\nExit code: {code}", False

    def _finish_action(self, text, success):
        self.busy = False
        self.run_button.config(state="normal", text="▶  Run  F5")
        self.build_button.config(state="normal")
        self._write_output(text, success)
        self.status.set("Finished successfully" if success else "Finished with errors")
        self.refresh_tool_status()

    def on_close(self):
        if self.busy:
            if not messagebox.askyesno("Exit CompileDesk?", "A program is running. Close CompileDesk anyway?"):
                return
        if self._confirm_discard():
            self.root.destroy()


def main():
    root = tk.Tk()
    CompileDesk(root)
    root.mainloop()


if __name__ == "__main__":
    main()
