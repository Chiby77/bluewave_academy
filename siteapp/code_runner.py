"""
Bluewave Code Runner — executes student code in 30+ languages.

Server-side execution goes to a sandbox you control (never this web server):

    CODE_RUNNER_BACKEND=piston   PISTON_URL=http://piston:2000/api/v2
    CODE_RUNNER_BACKEND=judge0   JUDGE0_URL=https://judge0-ce.p.rapidapi.com
                                 JUDGE0_KEY=<rapidapi or self-hosted auth token>
                                 JUDGE0_HOST=judge0-ce.p.rapidapi.com   (RapidAPI only)

If no backend is configured, the IDE still runs JavaScript, HTML/CSS,
Python (Pyodide/WebAssembly) and SQL (sql.js) entirely in the browser;
``run_code`` returns ``{"ok": False, "browser_only": True}`` for the rest.
"""

from __future__ import annotations

import base64
import logging
import os
import time
from typing import Dict, List, Optional

log = logging.getLogger("siteapp.code_runner")

# key: (label, piston language, judge0 CE id, monaco language id, file name, browser runtime, starter)
LANGUAGES: Dict[str, dict] = {}


def _lang(key, label, piston, judge0, monaco, filename, browser=None, starter=""):
    LANGUAGES[key] = {
        "key": key, "label": label, "piston": piston, "judge0": judge0,
        "monaco": monaco, "filename": filename, "browser": browser, "starter": starter.strip("\n"),
    }


_lang("python", "Python 3", "python", 71, "python", "main.py", "pyodide",
      'name = "Bluewave"\nprint(f"Hello, {name}!")\nfor i in range(1, 6):\n    print(i, i * i)\n')
_lang("javascript", "JavaScript (Node.js)", "javascript", 63, "javascript", "main.js", "js",
      'const nums = [1, 2, 3, 4, 5];\nconsole.log("Squares:", nums.map(n => n * n));\n')
_lang("typescript", "TypeScript", "typescript", 74, "typescript", "main.ts", None,
      'function greet(name: string): string {\n  return `Hello, ${name}!`;\n}\nconsole.log(greet("Bluewave"));\n')
_lang("html", "HTML / CSS / JS (live preview)", None, None, "html", "index.html", "html",
      '<!DOCTYPE html>\n<html>\n<head>\n  <style>\n    body { font-family: system-ui; padding: 2rem; background: #0f172a; color: #e2e8f0; }\n    h1 { color: #38bdf8; }\n  </style>\n</head>\n<body>\n  <h1>Hello, Bluewave!</h1>\n  <button onclick="this.textContent = \'Clicked!\'">Click me</button>\n</body>\n</html>\n')
_lang("css", "CSS (live preview)", None, None, "css", "style.css", "html",
      'body { font-family: system-ui; display: grid; place-items: center; height: 100vh; margin: 0; }\n.card { padding: 2rem; border-radius: 16px; background: linear-gradient(135deg, #2563eb, #06b6d4); color: white; }\n')
_lang("java", "Java", "java", 62, "java", "Main.java", None,
      'import java.util.*;\n\npublic class Main {\n    public static void main(String[] args) {\n        System.out.println("Hello, Bluewave!");\n        for (int i = 1; i <= 5; i++) System.out.println(i + " squared is " + i * i);\n    }\n}\n')
_lang("c", "C (GCC)", "c", 50, "c", "main.c", None,
      '#include <stdio.h>\n\nint main(void) {\n    printf("Hello, Bluewave!\\n");\n    for (int i = 1; i <= 5; i++) printf("%d\\n", i * i);\n    return 0;\n}\n')
_lang("cpp", "C++ (GCC)", "c++", 54, "cpp", "main.cpp", None,
      '#include <iostream>\nusing namespace std;\n\nint main() {\n    cout << "Hello, Bluewave!" << endl;\n    return 0;\n}\n')
_lang("csharp", "C#", "csharp", 51, "csharp", "Main.cs", None,
      'using System;\n\nclass Program {\n    static void Main() {\n        Console.WriteLine("Hello, Bluewave!");\n    }\n}\n')
_lang("vbnet", "Visual Basic .NET", "basic", 84, "vb", "Main.vb", None,
      'Imports System\n\nModule Program\n    Sub Main()\n        Dim name As String = "Bluewave"\n        Console.WriteLine("Hello, " & name & "!")\n        For i As Integer = 1 To 5\n            Console.WriteLine(i * i)\n        Next\n    End Sub\nEnd Module\n')
_lang("go", "Go", "go", 60, "go", "main.go", None,
      'package main\n\nimport "fmt"\n\nfunc main() {\n    fmt.Println("Hello, Bluewave!")\n}\n')
_lang("rust", "Rust", "rust", 73, "rust", "main.rs", None,
      'fn main() {\n    println!("Hello, Bluewave!");\n}\n')
_lang("kotlin", "Kotlin", "kotlin", 78, "kotlin", "Main.kt", None,
      'fun main() {\n    println("Hello, Bluewave!")\n}\n')
_lang("swift", "Swift", "swift", 83, "swift", "main.swift", None,
      'print("Hello, Bluewave!")\n')
_lang("php", "PHP", "php", 68, "php", "main.php", None,
      '<?php\necho "Hello, Bluewave!\\n";\n')
_lang("ruby", "Ruby", "ruby", 72, "ruby", "main.rb", None,
      'puts "Hello, Bluewave!"\n')
_lang("sql", "SQL (SQLite)", "sqlite3", 82, "sql", "main.sql", "sqljs",
      "CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT, score INTEGER);\nINSERT INTO students (name, score) VALUES ('Tariro', 88), ('Tendai', 74), ('Rudo', 93);\nSELECT name, score FROM students ORDER BY score DESC;\n")
_lang("bash", "Bash", "bash", 46, "shell", "main.sh", None,
      'echo "Hello, Bluewave!"\nfor i in 1 2 3; do echo "Line $i"; done\n')
_lang("r", "R", "rscript", 80, "r", "main.r", None,
      'x <- c(4, 8, 15, 16, 23, 42)\ncat("Mean:", mean(x), "\\n")\n')
_lang("dart", "Dart", "dart", 90, "dart", "main.dart", None,
      'void main() {\n  print("Hello, Bluewave!");\n}\n')
_lang("scala", "Scala", "scala", 81, "scala", "Main.scala", None,
      'object Main extends App {\n  println("Hello, Bluewave!")\n}\n')
_lang("perl", "Perl", "perl", 85, "perl", "main.pl", None,
      'print "Hello, Bluewave!\\n";\n')
_lang("lua", "Lua", "lua", 64, "lua", "main.lua", None,
      'print("Hello, Bluewave!")\n')
_lang("haskell", "Haskell", "haskell", 61, "haskell", "main.hs", None,
      'main :: IO ()\nmain = putStrLn "Hello, Bluewave!"\n')
_lang("pascal", "Pascal", "pascal", 67, "pascal", "main.pas", None,
      "program Hello;\nbegin\n  writeln('Hello, Bluewave!');\nend.\n")
_lang("fortran", "Fortran", "fortran", 59, "plaintext", "main.f90", None,
      "program hello\n  print *, 'Hello, Bluewave!'\nend program hello\n")
_lang("cobol", "COBOL", "cobol", 77, "plaintext", "main.cob", None,
      "       IDENTIFICATION DIVISION.\n       PROGRAM-ID. HELLO.\n       PROCEDURE DIVISION.\n           DISPLAY 'Hello, Bluewave!'.\n           STOP RUN.\n")
_lang("assembly", "Assembly (NASM x86-64)", "nasm64", 45, "plaintext", "main.asm", None,
      "section .data\n    msg db 'Hello, Bluewave!', 10\n    len equ $ - msg\nsection .text\n    global _start\n_start:\n    mov rax, 1\n    mov rdi, 1\n    mov rsi, msg\n    mov rdx, len\n    syscall\n    mov rax, 60\n    xor rdi, rdi\n    syscall\n")
_lang("elixir", "Elixir", "elixir", 57, "elixir", "main.exs", None, 'IO.puts("Hello, Bluewave!")\n')
_lang("erlang", "Erlang", "erlang", 58, "plaintext", "main.erl", None,
      'main(_) ->\n    io:format("Hello, Bluewave!~n").\n')
_lang("fsharp", "F#", "fsharp.net", 87, "fsharp", "main.fs", None, 'printfn "Hello, Bluewave!"\n')
_lang("clojure", "Clojure", "clojure", 86, "clojure", "main.clj", None, '(println "Hello, Bluewave!")\n')
_lang("prolog", "Prolog", "prolog", 69, "plaintext", "main.pl", None,
      ":- initialization(main).\nmain :- write('Hello, Bluewave!'), nl, halt.\n")
_lang("objectivec", "Objective-C", "objective-c", 79, "objective-c", "main.m", None,
      '#import <stdio.h>\n\nint main() {\n    printf("Hello, Bluewave!\\n");\n    return 0;\n}\n')

# Friendly aliases used in exams/assignments ("vb", "Vb.net", "js", "c#" ...)
ALIASES = {
    "py": "python", "python3": "python", "js": "javascript", "node": "javascript", "ts": "typescript",
    "vb": "vbnet", "vb.net": "vbnet", "visual basic": "vbnet", "visualbasic": "vbnet", "basic": "vbnet",
    "c#": "csharp", "cs": "csharp", "c++": "cpp", "cplusplus": "cpp", "golang": "go", "sh": "bash",
    "shell": "bash", "sqlite": "sql", "mysql": "sql", "web": "html", "asm": "assembly", "nasm": "assembly",
    "kt": "kotlin", "rb": "ruby", "rs": "rust", "f#": "fsharp", "objc": "objectivec",
}


def resolve(language: Optional[str]) -> Optional[dict]:
    if not language:
        return None
    key = str(language).strip().lower()
    key = ALIASES.get(key, key)
    return LANGUAGES.get(key)


def language_choices() -> List[tuple]:
    return [(k, v["label"]) for k, v in LANGUAGES.items()]


def public_language_list() -> List[dict]:
    """Serializable list for the front-end."""
    return [
        {k: v[k] for k in ("key", "label", "monaco", "filename", "browser", "starter")}
        for v in LANGUAGES.values()
    ]


# ---------------------------------------------------------------------------
# Backends
# ---------------------------------------------------------------------------

def _env(name, default=""):
    return (os.environ.get(name, default) or "").strip()


def backend_name() -> Optional[str]:
    b = _env("CODE_RUNNER_BACKEND").lower()
    if b == "piston" and _env("PISTON_URL"):
        return "piston"
    if b == "judge0" and _env("JUDGE0_URL"):
        return "judge0"
    if not b:
        if _env("PISTON_URL"):
            return "piston"
        if _env("JUDGE0_URL"):
            return "judge0"
    return None


MAX_CODE_BYTES = 64 * 1024
MAX_OUTPUT_CHARS = 20000


def _clip(text: Optional[str]) -> str:
    t = text or ""
    return t if len(t) <= MAX_OUTPUT_CHARS else t[:MAX_OUTPUT_CHARS] + "\n… output truncated …"


def _run_piston(lang: dict, code: str, stdin: str, timeout_ms: int) -> dict:
    import requests
    url = _env("PISTON_URL").rstrip("/") + "/execute"
    payload = {
        "language": lang["piston"],
        "version": "*",
        "files": [{"name": lang["filename"], "content": code}],
        "stdin": stdin or "",
        "compile_timeout": 15000,
        "run_timeout": timeout_ms,
        "compile_memory_limit": -1,
        "run_memory_limit": -1,
    }
    headers = {}
    if _env("PISTON_TOKEN"):
        headers["Authorization"] = _env("PISTON_TOKEN")
    r = requests.post(url, json=payload, headers=headers, timeout=timeout_ms / 1000 + 25)
    if r.status_code >= 400:
        raise RuntimeError(f"Piston {r.status_code}: {r.text[:200]}")
    data = r.json()
    run = data.get("run") or {}
    comp = data.get("compile") or {}
    exit_code = run.get("code")
    compile_failed = comp and comp.get("code") not in (0, None)
    return {
        "ok": not compile_failed and exit_code == 0,
        "stdout": _clip(run.get("stdout")),
        "stderr": _clip(run.get("stderr")),
        "compile_output": _clip((comp.get("stderr") or "") + (comp.get("stdout") or "")) if compile_failed else "",
        "exit_code": exit_code,
        "signal": run.get("signal"),
        "status": "Compilation error" if compile_failed else ("OK" if exit_code == 0 else "Runtime error"),
        "version": data.get("version", ""),
    }


def _b64(s: str) -> str:
    return base64.b64encode((s or "").encode()).decode()


def _unb64(s: Optional[str]) -> str:
    if not s:
        return ""
    try:
        return base64.b64decode(s).decode(errors="replace")
    except Exception:  # noqa: BLE001
        return s


def _run_judge0(lang: dict, code: str, stdin: str, timeout_ms: int) -> dict:
    import requests
    if not lang.get("judge0"):
        raise RuntimeError("Language not supported by Judge0")
    base = _env("JUDGE0_URL").rstrip("/")
    headers = {"Content-Type": "application/json"}
    if _env("JUDGE0_HOST"):  # RapidAPI
        headers["X-RapidAPI-Key"] = _env("JUDGE0_KEY")
        headers["X-RapidAPI-Host"] = _env("JUDGE0_HOST")
    elif _env("JUDGE0_KEY"):
        headers["X-Auth-Token"] = _env("JUDGE0_KEY")
    payload = {
        "language_id": lang["judge0"],
        "source_code": _b64(code),
        "stdin": _b64(stdin or ""),
        "cpu_time_limit": max(1, timeout_ms // 1000),
        "wall_time_limit": max(2, timeout_ms // 1000 * 2),
    }
    r = requests.post(f"{base}/submissions?base64_encoded=true&wait=true", json=payload, headers=headers,
                      timeout=timeout_ms / 1000 + 30)
    if r.status_code >= 400:
        raise RuntimeError(f"Judge0 {r.status_code}: {r.text[:200]}")
    data = r.json()
    status = (data.get("status") or {}).get("description", "")
    status_id = (data.get("status") or {}).get("id")
    return {
        "ok": status_id == 3,
        "stdout": _clip(_unb64(data.get("stdout"))),
        "stderr": _clip(_unb64(data.get("stderr"))),
        "compile_output": _clip(_unb64(data.get("compile_output"))),
        "exit_code": data.get("exit_code"),
        "signal": data.get("exit_signal"),
        "status": status,
        "time": data.get("time"),
        "memory": data.get("memory"),
    }


def run_code(language: str, code: str, stdin: str = "", timeout_ms: int = 5000) -> dict:
    """Execute code on the configured sandbox. Never raises."""
    lang = resolve(language)
    if not lang:
        return {"ok": False, "error": f"Unsupported language: {language}"}
    if len((code or "").encode()) > MAX_CODE_BYTES:
        return {"ok": False, "error": "Code is too large (64 KB max)."}
    backend = backend_name()
    if not backend or not (lang.get("piston") or lang.get("judge0")):
        return {
            "ok": False, "browser_only": True,
            "error": ("Server-side execution is not configured. JavaScript, HTML/CSS, Python and SQL "
                      "run in your browser; ask your admin to connect a Piston or Judge0 sandbox "
                      "for the other languages."),
        }
    started = time.monotonic()
    try:
        if backend == "piston" and lang.get("piston"):
            res = _run_piston(lang, code, stdin, timeout_ms)
        elif lang.get("judge0") and _env("JUDGE0_URL"):
            res = _run_judge0(lang, code, stdin, timeout_ms)
        else:
            res = _run_piston(lang, code, stdin, timeout_ms)
    except Exception as e:  # noqa: BLE001
        log.warning("Code runner (%s) failed: %s", backend, e)
        return {"ok": False, "error": f"The code sandbox is unavailable right now ({e.__class__.__name__}). Try again shortly."}
    res["backend"] = backend
    res["language"] = lang["key"]
    res.setdefault("time", round(time.monotonic() - started, 3))
    return res


def run_tests(language: str, code: str, tests: List[dict], timeout_ms: int = 5000) -> List[dict]:
    """Run code once per test case and compare outputs. Never raises."""
    from .grading_rules import outputs_match
    results = []
    for i, t in enumerate(tests or []):
        res = run_code(language, code, t.get("input", ""), timeout_ms)
        if res.get("browser_only") or (res.get("error") and "stdout" not in res):
            results.append({"index": i, "passed": False, "unavailable": True, "error": res.get("error", ""),
                            "weight": t.get("weight", 1), "hidden": bool(t.get("hidden"))})
            continue
        actual = res.get("stdout", "")
        passed = outputs_match(actual, t.get("expected", "")) and not res.get("compile_output")
        results.append({
            "index": i,
            "passed": passed,
            "hidden": bool(t.get("hidden")),
            "weight": t.get("weight", 1),
            "input": "" if t.get("hidden") else t.get("input", ""),
            "expected": "" if t.get("hidden") else t.get("expected", ""),
            "actual": "" if t.get("hidden") else actual[:2000],
            "stderr": (res.get("compile_output") or res.get("stderr") or "")[:1500],
            "status": res.get("status", ""),
        })
    return results
