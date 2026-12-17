#!/usr/bin/env python3
"""envguard - keep .env files, their schema, and the code in sync.

Subcommands:
  check  Validate an env file against a JSON schema, compare it with the
         example file, optionally scan source code for env references, and
         flag values that look like live credentials.
  init   Infer a schema from an existing env file.
  sync   Report keys the env file is missing (or carry them over with --write).

Standard library only. Exit codes: 0 = no errors, 1 = errors found,
2 = usage or parse failure.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

VERSION = "1.0.0"

KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")
PLACEHOLDER_MARKERS = (
    "password",
    "passwd",
    "changeme",
    "change-me",
    "change_me",
    "your-",
    "your_",
    "yourkey",
    "example",
    "dummy",
    "placeholder",
    "todo",
    "fixme",
    "xxxx",
    "***",
    "redacted",
    "replace",
    "insert",
    "leftblank",
    "none",
    "null",
)
SECRET_NAME_RE = re.compile(
    r"(SECRET|PASSWORD|PASSWD|PWD|TOKEN|APIKEY|API_KEY|PRIVATE|CREDENTIAL|DSN|SALT|CERT|AUTH)",
    re.IGNORECASE,
)
VALUE_SIGNATURES = (
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key id"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"), "OpenAI-style API key"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "GitHub token"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b"), "Slack token"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}\b"), "Google API key"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"), "JWT"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key block"),
)
CONN_STRING_RE = re.compile(r"\b[A-Za-z][A-Za-z0-9+.\-]*://([^/\s:@]+):([^/\s:@]+)@")
EX_CODE_EXTENSIONS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".py", ".rb", ".go", ".php", ".java", ".kt", ".dart",
}
EX_SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", "out", "vendor", "venv", ".venv",
    "__pycache__", ".next", ".nuxt", "coverage", "target", ".dart_tool",
}
CODE_PATTERNS = (
    re.compile(r"process\.env\.([A-Za-z_][A-Za-z0-9_]*)"),
    re.compile(r"process\.env\[[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\]"),
    re.compile(r"import\.meta\.env\.([A-Za-z_][A-Za-z0-9_]*)"),
    re.compile(r"import\.meta\.env\[[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\]"),
    re.compile(r"os\.environ\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\]"),
    re.compile(r"os\.environ\.get\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"),
    re.compile(r"os\.getenv\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"),
    re.compile(r"Deno\.env\.get\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"),
    re.compile(r"os\.Getenv\(\s*\"([A-Za-z_][A-Za-z0-9_]*)\""),
    re.compile(r"os\.LookupEnv\(\s*\"([A-Za-z_][A-Za-z0-9_]*)\""),
    re.compile(r"ENV\.fetch\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"),
    re.compile(r"ENV\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\]"),
    re.compile(r"getenv\(\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']"),
    re.compile(r"\$_ENV\[\s*[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*\]"),
)
TYPES = ("string", "int", "float", "bool", "url", "email", "json", "uuid", "port")
TRUE_WORDS = {"1", "true", "yes", "on", "y", "t"}
FALSE_WORDS = {"0", "false", "no", "off", "n", "f"}


class Report:
    """Collects findings. Severity is error, warning, or info."""

    def __init__(self):
        self.items = []

    def add(self, severity, code, message, key=None, file=None, line=None):
        self.items.append(
            {
                "severity": severity,
                "code": code,
                "key": key,
                "file": str(file) if file else None,
                "line": line,
                "message": message,
            }
        )

    def error(self, *a, **kw):
        self.add("error", *a, **kw)

    def warn(self, *a, **kw):
        self.add("warning", *a, **kw)

    def info(self, *a, **kw):
        self.add("info", *a, **kw)

    def of(self, severity):
        return [i for i in self.items if i["severity"] == severity]

    @property
    def errors(self):
        return self.of("error")

    @property
    def warnings(self):
        return self.of("warning")


def unescape_double_quoted(value: str) -> str:
    out = []
    i = 0
    while i < len(value):
        ch = value[i]
        if ch == "\\" and i + 1 < len(value):
            nxt = value[i + 1]
            out.append({"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(nxt, "\\" + nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def strip_value(raw: str) -> str:
    """Turn the right-hand side of KEY= into the value a program would see."""
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        inner = raw[1:-1]
        return unescape_double_quoted(inner) if raw[0] == '"' else inner
    # An unquoted inline comment starts at a '#' preceded by whitespace.
    cut = len(raw)
    for i, ch in enumerate(raw):
        if ch == "#" and i > 0 and raw[i - 1] in " \t":
            cut = i
            break
    return raw[:cut].rstrip()


def parse_env(path: Path):
    """Return (entries, problems). Entry = dict(key, value, line)."""
    entries = []
    problems = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        problems.append({"line": None, "message": f"{path}: file not found"})
        return entries, problems
    for lineno, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("export "):
            stripped = stripped[len("export "):].lstrip()
        if "=" not in stripped:
            problems.append({"line": lineno, "message": f"line is not KEY=VALUE: {line.strip()[:60]}"})
            continue
        key, _, raw_value = stripped.partition("=")
        key = key.strip()
        if not KEY_RE.match(key):
            problems.append({"line": lineno, "message": f"invalid variable name: {key[:40]!r}"})
            continue
        entries.append({"key": key, "value": strip_value(raw_value.strip()), "line": lineno})
    return entries, problems


def is_placeholder(value: str) -> bool:
    if value == "":
        return True
    low = value.strip().lower()
    if low in {"none", "null", "nil"}:
        return True
    if any(marker in low for marker in PLACEHOLDER_MARKERS):
        return True
    if re.fullmatch(r"x{3,}|\*{3,}|\.{3,}|-{3,}", low):
        return True
    if re.fullmatch(r"<[^>]*>|\$\{[^}]*\}|\{\{[^}]*\}\}", value.strip()):
        return True
    return False


def shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    total = len(value)
    return -sum((n / total) * math.log2(n / total) for n in counts.values())


def looks_like_live_secret(key: str, value: str):
    """Return (reason, strong) when the value looks like a real credential.

    strong means a recognizable provider credential; weak means a heuristic
    guess from the value's shape under a secret-sounding name.
    """
    for pattern, label in VALUE_SIGNATURES:
        if pattern.search(value):
            return label, True
    conn = CONN_STRING_RE.search(value)
    if conn:
        password = conn.group(2)
        if not is_placeholder(password) and len(password) >= 6:
            return "connection string with password", True
    if SECRET_NAME_RE.search(key) and len(value) >= 16:
        if value.isalpha() or value.isdigit():
            return None, False
        if shannon_entropy(value) >= 3.4:
            return "high-entropy value under a secret-sounding key", False
    return None, False


def type_error(type_name: str, value: str) -> str | None:
    t = type_name
    if t == "string":
        return None
    if t == "int":
        try:
            int(value, 10)
        except ValueError:
            return f"expected an integer, got {value!r}"
        return None
    if t == "float":
        try:
            float(value)
        except ValueError:
            return f"expected a number, got {value!r}"
        return None
    if t == "bool":
        if value.strip().lower() in TRUE_WORDS | FALSE_WORDS:
            return None
        return f"expected a boolean (true/false/1/0), got {value!r}"
    if t == "url":
        parsed = urlparse(value)
        if parsed.scheme and (parsed.netloc or parsed.path) and " " not in value:
            return None
        return f"expected a URL with a scheme, got {value!r}"
    if t == "email":
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            return None
        return f"expected an email address, got {value!r}"
    if t == "json":
        try:
            json.loads(value)
        except ValueError as exc:
            return f"expected JSON, got a parse error: {exc}"
        return None
    if t == "uuid":
        if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", value):
            return None
        return f"expected a UUID, got {value!r}"
    if t == "port":
        try:
            port = int(value, 10)
        except ValueError:
            return f"expected a port number, got {value!r}"
        if not 1 <= port <= 65535:
            return f"port out of range 1-65535: {port}"
        return None
    return f"unknown type {t!r} in schema"


def load_schema(path: Path):
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("vars", {}), dict):
        raise ValueError("schema must be an object with a 'vars' object")
    data.setdefault("version", 1)
    data.setdefault("allow_extra", False)
    return data


def condition_met(expr: str, values: dict, default_missing: bool = False) -> bool:
    """Evaluate 'KEY=value' or 'KEY!=value' against the loaded env."""
    for op in ("!=", "="):
        if op in expr:
            key, _, expected = expr.partition(op)
            key, expected = key.strip(), expected.strip()
            actual = values.get(key)
            matched = actual == expected
            return (not matched) if op == "!=" else matched
    return default_missing


def check_env(rep: Report, schema, env_path: Path, example_path: Path | None, scan_path: Path | None, strict_keys: bool):
    entries, problems = parse_env(env_path)
    for problem in problems:
        rep.error("env.parse", problem["message"], file=env_path, line=problem["line"])

    values = {}
    lines = {}
    for entry in entries:
        if entry["key"] in values:
            rep.warn("env.duplicate", f"{entry['key']} is defined more than once; the last value wins", key=entry["key"], file=env_path, line=entry["line"])
        values[entry["key"]] = entry["value"]
        lines[entry["key"]] = entry["line"]

    spec_vars = schema.get("vars", {})
    allow_extra = bool(schema.get("allow_extra", False))

    for key, spec in spec_vars.items():
        if not isinstance(spec, dict):
            rep.error("schema.shape", f"schema entry for {key} must be an object", key=key)
            continue
        spec_type = spec.get("type", "string")
        if spec_type not in TYPES:
            rep.error("schema.shape", f"unknown type {spec_type!r} (allowed: {', '.join(TYPES)})", key=key)
        required = bool(spec.get("required", False))
        if "required_if" in spec and condition_met(str(spec["required_if"]), values):
            required = True
        present = key in values
        raw_value = values.get(key, "")

        if not present:
            if "default" in spec:
                rep.info("env.default", f"{key} is not set; the default {spec['default']!r} applies", key=key, file=env_path)
            elif required:
                hint = f" (required because {spec['required_if']} is set)" if "required_if" in spec else ""
                rep.error("env.missing", f"required variable {key} is missing{hint}", key=key, file=env_path)
            elif "required_if" in spec:
                rep.info("env.optional", f"{key} is not set; it is required only when {spec['required_if']}", key=key, file=env_path)
            else:
                rep.info("env.optional", f"{key} is not set and has no default", key=key, file=env_path)
            continue

        if raw_value == "" and required:
            rep.error("env.empty", f"required variable {key} is empty", key=key, file=env_path, line=lines.get(key))
            continue

        if raw_value != "":
            bad_type = type_error(str(spec_type), raw_value)
            if bad_type:
                rep.error("env.type", f"{key}: {bad_type}", key=key, file=env_path, line=lines.get(key))
            for bound, label in (("min_length", "at least"), ("max_length", "at most")):
                if bound in spec and not raw_value:
                    continue
                if bound in spec:
                    limit = int(spec[bound])
                    if (bound == "min_length" and len(raw_value) < limit) or (bound == "max_length" and len(raw_value) > limit):
                        rep.error("env.length", f"{key} must be {label} {limit} characters (got {len(raw_value)})", key=key, file=env_path, line=lines.get(key))
            for bound, phrase in (("min", ">="), ("max", "<=")):
                if bound in spec:
                    try:
                        numeric = float(raw_value)
                        limit = float(spec[bound])
                    except (TypeError, ValueError):
                        rep.error("schema.shape", f"{key}: {bound} needs a numeric value and a numeric variable", key=key)
                        continue
                    if (bound == "min" and numeric < limit) or (bound == "max" and numeric > limit):
                        rep.error("env.range", f"{key} must be {phrase} {spec[bound]} (got {raw_value})", key=key, file=env_path, line=lines.get(key))
            if "pattern" in spec:
                try:
                    if not re.search(str(spec["pattern"]), raw_value):
                        rep.error("env.pattern", f"{key} does not match /{spec['pattern']}/", key=key, file=env_path, line=lines.get(key))
                except re.error as exc:
                    rep.error("schema.shape", f"{key}: invalid pattern {spec['pattern']!r} ({exc})", key=key)
            enum_values = spec.get("enum") or spec.get("values")
            if enum_values and raw_value not in [str(v) for v in enum_values]:
                rep.error("env.enum", f"{key} must be one of {', '.join(map(str, enum_values))} (got {raw_value!r})", key=key, file=env_path, line=lines.get(key))
            if "one_of" in spec and raw_value not in [str(v) for v in spec["one_of"]]:
                rep.error("env.enum", f"{key} must be one of {', '.join(map(str, spec['one_of']))}", key=key, file=env_path, line=lines.get(key))

        reason, strong = looks_like_live_secret(key, raw_value)
        if reason and not is_placeholder(raw_value):
            if strong:
                rep.warn("secret.value", f"{key} holds what looks like a live credential ({reason}); keep {env_path.name} out of version control", key=key, file=env_path, line=lines.get(key))
            else:
                rep.info("secret.value", f"{key} looks like a real secret ({reason}); expected locally, but never commit {env_path.name}", key=key, file=env_path, line=lines.get(key))

    for key in values:
        if key not in spec_vars:
            severity = "error" if (strict_keys or not allow_extra) else "warning"
            rep.add(severity, "env.extra", f"{key} is set but not declared in the schema", key=key, file=env_path, line=lines.get(key))

    example_keys = None
    if example_path is not None:
        example_entries, example_problems = parse_env(example_path)
        for problem in example_problems:
            rep.warn("example.parse", problem["message"], file=example_path, line=problem["line"])
        example_values = {}
        for entry in example_entries:
            example_values[entry["key"]] = entry["value"]
        example_keys = set(example_values)
        for key in sorted(example_keys - set(values)):
            rep.warn("env.drift", f"{key} is in {example_path.name} but missing from {env_path.name}", key=key, file=env_path)
        for key in sorted(set(values) - example_keys):
            rep.info("env.drift", f"{key} is set in {env_path.name} but not documented in {example_path.name}", key=key, file=env_path, line=lines.get(key))
        for key, value in example_values.items():
            reason, _strong = looks_like_live_secret(key, value)
            if reason and not is_placeholder(value):
                rep.error("secret.example", f"{key} in {example_path.name} looks like a live credential ({reason}); examples are committed", key=key, file=example_path)
            spec = spec_vars.get(key, {})
            if spec.get("secret") and value and not is_placeholder(value):
                rep.error("secret.example", f"{key} is declared secret but {example_path.name} holds a concrete value", key=key, file=example_path)

    if scan_path is not None:
        scan_code(rep, scan_path, spec_vars, values, example_keys)


def iter_code_files(root: Path):
    if root.is_file():
        if root.suffix.lower() in EX_CODE_EXTENSIONS:
            yield root
        return
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in EX_SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in EX_CODE_EXTENSIONS:
            yield path


def scan_code(rep: Report, root: Path, spec_vars: dict, values: dict, example_keys):
    references = {}
    for path in iter_code_files(root):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for pattern in CODE_PATTERNS:
                for match in pattern.finditer(line):
                    name = match.group(1)
                    references.setdefault(name, []).append((path, lineno))
    if not references:
        rep.info("scan.empty", f"no environment variable references found under {root}")
        return
    for name in sorted(references):
        first_path, first_line = references[name][0]
        if name not in spec_vars:
            rep.error("code.undeclared", f"{name} is read in code but not declared in the schema", key=name, file=first_path, line=first_line)
            continue
        spec = spec_vars[name]
        if name not in values and "default" not in spec and not spec.get("required"):
            rep.warn("code.unset", f"{name} is read in code but not set and has no default", key=name, file=first_path, line=first_line)
    for name in sorted(spec_vars):
        if name in references:
            continue
        if example_keys is not None and name in example_keys and name not in values:
            rep.info("code.unused", f"{name} is declared and documented but never read in scanned code", key=name)
        elif name not in references:
            rep.warn("code.unused", f"{name} is declared in the schema but never read in scanned code", key=name)


def emit(rep: Report, args, files: dict):
    warnings_as_errors = getattr(args, "strict", False)
    errors = rep.errors
    warnings = rep.warnings
    failed = bool(errors) or (warnings_as_errors and bool(warnings))

    if getattr(args, "json", False):
        payload = {
            "ok": not failed,
            "version": VERSION,
            "files": {k: str(v) for k, v in files.items() if v is not None},
            "counts": {
                "error": len(errors),
                "warning": len(warnings),
                "info": len(rep.of("info")),
            },
            "findings": rep.items,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1 if failed else 0

    if getattr(args, "ci", False):
        for item in errors + (warnings if warnings_as_errors else []):
            loc = ""
            if item["file"]:
                loc = f" file={item['file']}"
                if item["line"]:
                    loc += f",line={item['line']}"
            print(f"::{item['severity']}{loc}::{item['message']}")
        print(f"envguard: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1 if failed else 0

    icons = {"error": "ERROR  ", "warning": "WARN   ", "info": "NOTE   "}
    order = ["error", "warning", "info"]
    for severity in order:
        group = rep.of(severity)
        if not group:
            continue
        print(f"\n{severity.upper()} ({len(group)})")
        for item in group:
            where = ""
            if item["file"]:
                where = f" [{item['file']}"
                where += f":{item['line']}" if item["line"] else ""
                where += "]"
            print(f"  {icons[severity]} {item['message']}{where}")
    summary = f"{len(errors)} error(s), {len(warnings)} warning(s), {len(rep.of('info'))} note(s)"
    if getattr(args, "quiet", False) and not failed:
        print("envguard: ok")
    else:
        print(f"\nenvguard: {summary}")
        if failed:
            print("result: FAILED")
        else:
            print("result: OK")
    return 1 if failed else 0


def cmd_check(args):
    rep = Report()
    schema_path = Path(args.schema)
    try:
        schema = load_schema(schema_path)
    except FileNotFoundError:
        print(f"envguard: schema not found: {schema_path}", file=sys.stderr)
        return 2
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"envguard: cannot read schema {schema_path}: {exc}", file=sys.stderr)
        return 2
    env_path = Path(args.env)
    if not env_path.exists():
        print(f"envguard: env file not found: {env_path}", file=sys.stderr)
        return 2
    example_path = Path(args.example) if args.example else None
    if example_path is not None and not example_path.exists():
        rep.warn("example.missing", f"example file not found: {example_path}", file=example_path)
    scan_path = Path(args.scan) if args.scan else None
    if scan_path is not None and not scan_path.exists():
        rep.warn("scan.missing", f"scan path not found: {scan_path}")
        scan_path = None
    check_env(rep, schema, env_path, example_path if (example_path and example_path.exists()) else None, scan_path, args.strict_keys)
    return emit(rep, args, {"schema": schema_path, "env": env_path, "example": example_path, "scan": scan_path})


def infer_spec(key: str, value: str) -> dict:
    spec = {}
    low = value.strip().lower()
    if low in TRUE_WORDS | FALSE_WORDS:
        spec["type"] = "bool"
    elif re.fullmatch(r"-?\d+", value.strip()):
        spec["type"] = "int"
        if key.upper() == "PORT":
            spec["type"] = "port"
    elif re.fullmatch(r"-?\d+\.\d+", value.strip()):
        spec["type"] = "float"
    elif value.startswith(("http://", "https://")):
        spec["type"] = "url"
    elif re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        spec["type"] = "email"
    else:
        spec["type"] = "string"
    if SECRET_NAME_RE.search(key):
        spec["secret"] = True
        if len(value) >= 16:
            spec["min_length"] = 16
    spec["required"] = True
    return spec


def cmd_init(args):
    env_path = Path(args.env)
    entries, problems = parse_env(env_path)
    if problems and not entries:
        for problem in problems:
            print(f"envguard: {problem['message']}", file=sys.stderr)
        return 2
    spec_vars = {}
    for entry in entries:
        spec_vars.setdefault(entry["key"], infer_spec(entry["key"], entry["value"]))
    schema = {"version": 1, "allow_extra": False, "vars": dict(sorted(spec_vars.items()))}
    out = Path(args.out)
    out.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"envguard: wrote {out} with {len(spec_vars)} variables")
    for problem in problems:
        print(f"envguard: skipped a line: {problem['message']}", file=sys.stderr)
    return 0


def cmd_sync(args):
    rep = Report()
    env_path = Path(args.env)
    example_path = Path(args.example)
    env_entries, env_problems = parse_env(env_path)
    for problem in env_problems:
        rep.warn("env.parse", problem["message"], file=env_path, line=problem["line"])
    example_entries, example_problems = parse_env(example_path)
    if example_problems and not example_entries:
        print(f"envguard: cannot read example file: {example_path}", file=sys.stderr)
        return 2
    have = {entry["key"] for entry in env_entries}
    missing = [entry for entry in example_entries if entry["key"] not in have]
    if not missing:
        print("envguard: nothing to sync")
        return 0
    for entry in missing:
        rep.info("sync.missing", f"{entry['key']} would be added from {example_path.name}", key=entry["key"], file=env_path)
    emit(rep, args, {"env": env_path, "example": example_path})
    if not args.write:
        print("\nenvguard: dry run. Re-run with --write to append these keys.")
        return 0
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = env_path.with_name(env_path.name + f".bak-{stamp}")
    shutil.copy2(env_path, backup)
    existing = env_path.read_text(encoding="utf-8")
    block = []
    if existing and not existing.endswith("\n"):
        block.append("")
    block.append(f"# added by envguard {stamp} from {example_path.name}")
    for entry in missing:
        block.append(f"{entry['key']}={entry['value']}")
    with env_path.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(block) + "\n")
    print(f"envguard: appended {len(missing)} key(s) to {env_path}; backup at {backup}")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="envguard",
        description="Validate .env files against a JSON schema, look for drift with code, and catch leaked secrets.",
    )
    parser.add_argument("--version", action="version", version=f"envguard {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="validate an env file against a schema")
    check.add_argument("--schema", default="envguard.json", help="schema JSON path (default: envguard.json)")
    check.add_argument("--env", default=".env", help="env file to validate (default: .env)")
    check.add_argument("--example", default=None, help="example/template env file to compare against (for example .env.example)")
    check.add_argument("--scan", default=None, help="file or directory to scan for environment variable references in code")
    check.add_argument("--json", action="store_true", help="print a JSON report")
    check.add_argument("--ci", action="store_true", help="print GitHub Actions annotations")
    check.add_argument("--strict", action="store_true", help="treat warnings as failures")
    check.add_argument("--strict-keys", action="store_true", help="treat undeclared variables as errors even when allow_extra is true")
    check.add_argument("--quiet", action="store_true", help="print only a one-line result when there are no errors")
    check.set_defaults(func=cmd_check)

    init = sub.add_parser("init", help="infer a schema from an existing env file")
    init.add_argument("--env", default=".env", help="env file to read (default: .env)")
    init.add_argument("--out", default="envguard.json", help="schema path to write (default: envguard.json)")
    init.set_defaults(func=cmd_init)

    sync = sub.add_parser("sync", help="report or append keys the env file is missing")
    sync.add_argument("--env", default=".env", help="env file to update (default: .env)")
    sync.add_argument("--example", default=".env.example", help="source of missing keys (default: .env.example)")
    sync.add_argument("--write", action="store_true", help="append the missing keys (a timestamped backup is written first)")
    sync.add_argument("--json", action="store_true", help="print a JSON report")
    sync.add_argument("--ci", action="store_true", help="print GitHub Actions annotations")
    sync.add_argument("--strict", action="store_true", help="treat warnings as failures")
    sync.add_argument("--quiet", action="store_true", help="print only a one-line result when there are no errors")
    sync.set_defaults(func=cmd_sync)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
