# CompileDesk

A lightweight Windows desktop coding workspace with a beginner-friendly editor and one-click Run / Build actions.

## Highlights

- Clean desktop UI with a code editor, line numbers, language selector, output panel, and file open/save.
- Run and compile common languages using tools already installed on the computer.
- Automatic compiler/runtime detection and clear setup hints when a tool is missing.
- No cloud account, telemetry, remote API, or runtime network dependency.
- Keyboard shortcuts: Ctrl+N (new), Ctrl+O (open), Ctrl+S (save), F5 (run), Ctrl+F5 (build).

## Supported languages

Python, C, C++, Java, JavaScript (Node.js), Go, Rust, C#, PHP, Ruby, Bash, PowerShell, and HTML preview. The corresponding interpreter, SDK, or compiler must be installed locally. CompileDesk detects available tools; it does not silently download compilers.

## Build the Windows executable

The GitHub Actions workflow builds a self-contained one-file Windows GUI executable using PyInstaller. It uses only the Python standard library at runtime.

## Run from source

Install Python 3.10 or newer with Tcl/Tk support, then run:

```powershell
python main.py
```

## Safety note

Code runs locally with the permissions of the current Windows user. Only run code you trust. CompileDesk does not sandbox programs.
