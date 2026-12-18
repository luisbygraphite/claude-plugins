#!/usr/bin/env python3
"""i18n_audit - audit translation catalogs across locales and source code.

Subcommands:
  check      Compare every locale against the base locale: missing keys,
             extra keys, empty strings, and interpolation placeholder
             mismatches. With --source, also scan code for undefined and
             unused keys. With --sync, preview (or --write) missing keys.
  scan-code  Scan source code for translation key calls and report keys
             used in code but missing from the base locale, plus keys in
             the base locale that no scanned code references.
  sync       Copy keys missing from a target locale out of the base locale
             (preview by default, --write to apply with a backup).

Standard library only. Exit codes: 0 = no errors, 1 = errors found,
2 = usage or parse failure.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

VERSION = "1.0.0"

LOCALE_DIR_CANDIDATES = (
    "locales",
    "messages",
    "i18n",
    "lang",
    "src/locales",
    "src/messages",
    "src/i18n",
    "public/locales",
)
SOURCE_EXTENSIONS = {
    ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".vue", ".svelte", ".astro", ".html",
}
SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", "out", "vendor", "venv", ".venv",
    "__pycache__", ".next", ".nuxt", "coverage", "target", ".dart_tool",
    ".turbo", ".cache",
}

# Interpolation placeholder syntaxes we recognize.
DOLLAR_RE = re.compile(r"\$\{\s*([A-Za-z0-9_.\-]+)\s*\}")
DOUBLE_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.\-]+)\s*\}\}")
SINGLE_RE = re.compile(r"\{\s*([A-Za-z0-9_.\-]+)\s*\}")
PRINTF_RE = re.compile(r"%(?:\d+\$)?[sdifuxo]")

# Source-code call patterns: t('key'), $t("key"), i18n.t(`key`), translate('key').
CALL_RE = re.compile(
    r"(?<![\w$.])(?:\$t|t|i18n\.t|translate)\s*\(\s*"
    r"(?P<q>['\"`])(?P<key>(?:\\.|(?!\1).)+?)\1"
)
NAMESPACE_RE = re.compile(
    r"\b(?:useTranslations|getTranslations|useTranslation|withTranslation)\s*\(\s*"
    r"(?P<q>['\"])(?P<ns>(?:\\.|(?!\1).)+?)\1"
)
KEY_LINE_RE = re.compile(r'"((?:[^"\\]|\\.)+)"\s*:')


class UsageError(Exception):
    """Exit code 2: missing path, unreadable JSON, bad options."""


class Report:
    """Collects findings. Severity is error, warning, or info."""

    def __init__(self):
        self.items = []

    def add(self, severity, code, message, key=None, locale=None, file=None, line=None):
        self.items.append(
            {
                "severity": severity,
                "code": code,
                "key": key,
                "locale": locale,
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


class Catalog:
    def __init__(self, name: str):
        self.name = name
        self.values: dict[str, str] = {}
        self.meta: dict[str, tuple[Path, int | None]] = {}
        self.files: list[Path] = []


def flatten(data, prefix=""):
    """Flatten nested JSON objects into dotted keys. Lists and scalars are leaves."""
    out = {}
    if isinstance(data, dict):
        if not data and prefix:
            out[prefix] = {}
        for k, v in data.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict) and v:
                out.update(flatten(v, key))
            else:
                out[key] = v
    else:
        out[prefix] = data
    return out


def index_lines(text: str):
    """Map a leaf key name to the first line where it appears as a JSON key."""
    lines = {}
    for lineno, line in enumerate(text.splitlines(), 1):
        m = KEY_LINE_RE.search(line)
        if m:
            lines.setdefault(m.group(1), lineno)
    return lines


def discover_locales_root(given):
    if given:
        return Path(given)
    for candidate in LOCALE_DIR_CANDIDATES:
        p = Path(candidate)
        if p.is_dir():
            return p
    raise UsageError(
        "no locale directory found (tried: "
        + ", ".join(LOCALE_DIR_CANDIDATES)
        + "). Pass --locales <path>."
    )


def load_locales(root: Path):
    if not root.exists():
        raise UsageError(f"locales path not found: {root}")
    entries = []
    if root.is_file():
        entries.append((root.stem, root))
    else:
        for p in sorted(root.rglob("*.json")):
            rel = p.relative_to(root)
            if any(part in SKIP_DIRS for part in rel.parts):
                continue
            locale = p.stem if len(rel.parts) == 1 else rel.parts[0]
            entries.append((locale, p))
    if not entries:
        raise UsageError(f"no JSON locale files under {root}")

    catalogs: dict[str, Catalog] = {}
    for locale, path in entries:
        cat = catalogs.setdefault(locale, Catalog(locale))
        try:
            text = path.read_text(encoding="utf-8")
            data = json.loads(text)
        except OSError as exc:
            raise UsageError(f"{path}: cannot read file: {exc}")
        except ValueError as exc:
            raise UsageError(f"{path}: invalid JSON: {exc}")
        if not isinstance(data, dict):
            raise UsageError(f"{path}: top level must be a JSON object")
        lines = index_lines(text)
        for key, value in flatten(data).items():
            if isinstance(value, (dict, list)):
                value = "" if not value else json.dumps(value, ensure_ascii=False)
            elif value is None:
                value = ""
            elif not isinstance(value, str):
                value = str(value)
            cat.values[key] = value
            leaf = key.rsplit(".", 1)[-1]
            cat.meta[key] = (path, lines.get(leaf))
        if path not in cat.files:
            cat.files.append(path)
    return catalogs


def pick_base(catalogs: dict[str, Catalog], requested: str | None):
    if requested:
        if requested not in catalogs:
            raise UsageError(
                f"base locale {requested!r} not found (available: {', '.join(sorted(catalogs))})"
            )
        return requested
    if "en" in catalogs:
        return "en"
    return sorted(catalogs)[0]


def mask(text: str, spans):
    chars = list(text)
    for start, end in spans:
        for i in range(start, end):
            chars[i] = " "
    return "".join(chars)


def extract_placeholders(text: str) -> Counter:
    """Return a Counter of placeholder tokens such as '{{name}}', '{name}', '${x}', '%s'."""
    counts: Counter = Counter()
    working = text
    for regex, fmt in (
        (DOLLAR_RE, lambda m: "${" + m.group(1) + "}"),
        (DOUBLE_RE, lambda m: "{{" + m.group(1) + "}}"),
        (SINGLE_RE, lambda m: "{" + m.group(1) + "}"),
    ):
        matches = list(regex.finditer(working))
        for m in matches:
            counts[fmt(m)] += 1
        working = mask(working, [(m.start(), m.end()) for m in matches])
    for m in PRINTF_RE.finditer(working):
        counts[m.group(0)] += 1
    return counts


def describe_tokens(counter: Counter) -> str:
    return ", ".join(token if n == 1 else f"{token} x{n}" for token, n in sorted(counter.items()))


def is_empty_value(value: str) -> bool:
    return value.strip() == ""


def check_catalogs(rep: Report, catalogs: dict[str, Catalog], base_name: str):
    base = catalogs[base_name]

    # Base locale: empty strings only.
    for key, value in base.values.items():
        if is_empty_value(value):
            path, line = base.meta.get(key, (None, None))
            rep.error("locale.empty", f"'{key}' is empty in base locale {base_name}", key=key, locale=base_name, file=path, line=line)

    others = [name for name in sorted(catalogs) if name != base_name]
    if not others:
        rep.warn("locale.single", f"only one locale ({base_name}) found; nothing to compare against")

    for name in others:
        loc = catalogs[name]
        # Keys missing from this locale.
        for key in base.values:
            if key not in loc.values:
                path = loc.files[0] if loc.files else None
                rep.error("locale.missing", f"'{key}' is missing in {name} (present in {base_name})", key=key, locale=name, file=path)

        # Empty values and placeholder mismatches for shared keys.
        for key, loc_value in loc.values.items():
            if key not in base.values:
                continue
            path, line = loc.meta.get(key, (None, None))
            if is_empty_value(loc_value):
                rep.error("locale.empty", f"'{key}' is empty in {name}", key=key, locale=name, file=path, line=line)
                continue
            base_ph = extract_placeholders(base.values[key])
            loc_ph = extract_placeholders(loc_value)
            missing = base_ph - loc_ph
            extra = loc_ph - base_ph
            if missing:
                rep.error(
                    "placeholder.missing",
                    f"'{key}' in {name} is missing placeholder(s): {describe_tokens(missing)}",
                    key=key, locale=name, file=path, line=line,
                )
            if extra:
                rep.error(
                    "placeholder.extra",
                    f"'{key}' in {name} has extra placeholder(s) not in {base_name}: {describe_tokens(extra)}",
                    key=key, locale=name, file=path, line=line,
                )

        # Extra keys not present in the base locale.
        for key in loc.values:
            if key not in base.values:
                path, line = loc.meta.get(key, (None, None))
                rep.warn("locale.extra", f"'{key}' exists in {name} but not in {base_name}", key=key, locale=name, file=path, line=line)


def iter_source_files(paths):
    seen = set()
    for path in paths:
        p = Path(path)
        if not p.exists():
            raise UsageError(f"source path not found: {p}")
        if p.is_file():
            if p.resolve() not in seen:
                seen.add(p.resolve())
                yield p
            continue
        for f in sorted(p.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in SOURCE_EXTENSIONS:
                continue
            rel_parts = f.relative_to(p).parts
            if any(part in SKIP_DIRS for part in rel_parts):
                continue
            resolved = f.resolve()
            if resolved not in seen:
                seen.add(resolved)
                yield f


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def scan_code(rep: Report, base: Catalog, base_name: str, source_paths):
    files = list(iter_source_files(source_paths))
    if not files:
        rep.info("code.nosource", "no source files found to scan (check --source and file extensions)")
        return

    known = base.values
    referenced: set[str] = set()
    call_count = 0

    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            rep.warn("code.unreadable", f"cannot read {path}: {exc}", file=path)
            continue

        namespaces = set()
        for m in NAMESPACE_RE.finditer(text):
            ns = m.group("ns")
            namespaces.add(ns)
            if ns and ns not in known and not any(k.startswith(ns + ".") for k in known):
                rep.warn(
                    "code.namespace",
                    f"namespace '{ns}' is not present in base locale {base_name}",
                    key=ns, locale=base_name, file=path, line=line_of(text, m.start()),
                )

        for m in CALL_RE.finditer(text):
            raw_key = m.group("key")
            if "${" in raw_key:  # dynamic template literal: not statically checkable
                continue
            key = raw_key
            call_count += 1
            resolved = None
            if key in known:
                resolved = key
            else:
                for ns in sorted(namespaces):
                    candidate = f"{ns}.{key}" if ns else key
                    if candidate in known:
                        resolved = candidate
                        break
            line = line_of(text, m.start())
            if resolved is None:
                rep.error(
                    "code.undefined",
                    f"key '{key}' is used in code but not defined in base locale {base_name}",
                    key=key, locale=base_name, file=path, line=line,
                )
                referenced.add(key)
            else:
                referenced.add(resolved)

    if call_count == 0:
        rep.info("code.nocalls", "no t()/$t() calls were found in the scanned source files")
        return

    for key in sorted(known):
        if is_empty_value(known[key]):
            continue  # already reported as locale.empty
        if key not in referenced:
            path, line = base.meta.get(key, (None, None))
            rep.warn("code.unused", f"'{key}' is defined in {base_name} but never referenced in the scanned code", key=key, locale=base_name, file=path, line=line)


def set_nested(data: dict, dotted: str, value):
    parts = dotted.split(".")
    cur = data
    for part in parts[:-1]:
        if part in cur and not isinstance(cur[part], dict):
            return False
        cur = cur.setdefault(part, {})
    if parts[-1] in cur:
        return False
    cur[parts[-1]] = value
    return True


def sync_locales(catalogs: dict[str, Catalog], base_name: str, targets, write: bool, empty: bool):
    """Preview or apply missing-key sync. Returns (actions, written_files)."""
    base = catalogs[base_name]
    actions = []
    written = []

    for name in targets:
        if name == base_name:
            continue
        loc = catalogs.get(name)
        if loc is None:
            raise UsageError(f"target locale {name!r} not found (available: {', '.join(sorted(catalogs))})")
        if len(loc.files) > 1:
            raise UsageError(
                f"locale {name} spans {len(loc.files)} files; sync supports single-file catalogs only"
            )
        missing = [k for k in base.values if k not in loc.values]
        if not missing:
            actions.append({"locale": name, "key": None, "value": None, "action": "none"})
            continue
        for key in missing:
            value = "" if empty else base.values[key]
            actions.append({"locale": name, "key": key, "value": value, "action": "add"})
        if write and loc.files:
            target_file = loc.files[0]
            try:
                text = target_file.read_text(encoding="utf-8")
                data = json.loads(text)
            except (OSError, ValueError) as exc:
                raise UsageError(f"{target_file}: cannot read/write: {exc}")
            if not isinstance(data, dict):
                raise UsageError(f"{target_file}: top level must be a JSON object")
            added = 0
            for key in missing:
                if set_nested(data, key, "" if empty else base.values[key]):
                    added += 1
            stamp = time.strftime("%Y%m%d-%H%M%S")
            backup = target_file.with_name(target_file.name + f".bak-{stamp}")
            shutil.copy2(target_file, backup)
            target_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written.append({"file": str(target_file), "backup": str(backup), "added": added})
    return actions, written


def render_human(rep: Report, quiet: bool):
    errors = rep.errors
    warnings = rep.warnings
    infos = rep.of("info")

    if quiet and not errors:
        print(f"i18n-audit: {len(errors)} error(s), {len(warnings)} warning(s), {len(infos)} note(s) — result: OK")
        return

    for label, items in (("ERROR", errors), ("WARNING", warnings), ("INFO", infos)):
        if not items:
            continue
        print(f"{label} ({len(items)})")
        for item in items:
            where = ""
            if item["file"]:
                where = f" [{item['file']}{':' + str(item['line']) if item['line'] else ''}]"
            print(f"  {item['code']}: {item['message']}{where}")
        print()
    print(
        f"i18n-audit: {len(errors)} error(s), {len(warnings)} warning(s), {len(infos)} note(s) — "
        f"result: {'FAILED' if errors or (rep.strict and warnings) else 'OK'}"
    )


def render_ci(rep: Report):
    for item in rep.items:
        if item["severity"] == "info":
            continue
        level = "error" if item["severity"] == "error" else "warning"
        loc = ""
        if item["file"]:
            loc = f"file={item['file']}" + (f",line={item['line']}" if item["line"] else "")
        prefix = f"::{level} {loc}::" if loc else f"::{level}::"
        print(f"{prefix}[{item['code']}] {item['message']}")
    print(
        f"i18n-audit: {len(rep.errors)} error(s), {len(rep.warnings)} warning(s) — "
        f"result: {'FAILED' if rep.errors or (rep.strict and rep.warnings) else 'OK'}"
    )


def render_json(rep: Report, base_name, catalogs, actions=None, written=None):
    counts = {"error": len(rep.errors), "warning": len(rep.warnings), "info": len(rep.of("info"))}
    payload = {
        "ok": not rep.errors and not (rep.strict and rep.warnings),
        "version": VERSION,
        "base": base_name,
        "locales": {name: len(cat.values) for name, cat in sorted(catalogs.items())} if catalogs else {},
        "counts": counts,
        "findings": rep.items,
    }
    if actions is not None:
        payload["sync"] = actions
    if written is not None:
        payload["written"] = written
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def finish(rep: Report, args, base_name, catalogs, sync_actions=None, sync_written=None):
    rep.strict = bool(getattr(args, "strict", False))
    failed = bool(rep.errors) or (rep.strict and bool(rep.warnings))
    if getattr(args, "json", False):
        render_json(rep, base_name, catalogs, sync_actions, sync_written)
    elif getattr(args, "ci", False):
        render_ci(rep)
    else:
        render_human(rep, bool(getattr(args, "quiet", False)))
    return 1 if failed else 0


def make_check_parser(sub):
    p = sub.add_parser("check", help="compare locales and optionally scan code")
    p.add_argument("--locales", help="locale directory or single JSON file (auto-discovered if omitted)")
    p.add_argument("--base", help="base locale name (default: en, else first alphabetically)")
    p.add_argument("--source", action="append", default=[], help="source file or directory to scan (repeatable)")
    p.add_argument("--sync", action="store_true", help="also report (or with --write apply) missing keys from the base locale")
    p.add_argument("--write", action="store_true", help="with --sync, write missing keys into target locale files")
    p.add_argument("--empty", action="store_true", help="with --sync, insert empty strings instead of copying base values")
    add_output_flags(p)
    return p


def make_scan_parser(sub):
    p = sub.add_parser("scan-code", help="check translation keys referenced in source code")
    p.add_argument("--locales", help="locale directory or single JSON file (auto-discovered if omitted)")
    p.add_argument("--base", help="base locale name (default: en, else first alphabetically)")
    p.add_argument("--source", action="append", default=[], help="source file or directory to scan (default: .)")
    add_output_flags(p)
    return p


def make_sync_parser(sub):
    p = sub.add_parser("sync", help="copy keys missing from target locales out of the base locale")
    p.add_argument("--locales", help="locale directory or single JSON file (auto-discovered if omitted)")
    p.add_argument("--base", help="base locale name (default: en, else first alphabetically)")
    p.add_argument("--locale", action="append", dest="targets", default=[], help="target locale to fill (repeatable; default: all except base)")
    p.add_argument("--write", action="store_true", help="apply changes (creates a .bak-<timestamp> backup first)")
    p.add_argument("--empty", action="store_true", help="insert empty strings instead of copying base values")
    add_output_flags(p)
    return p


def add_output_flags(p):
    p.add_argument("--json", action="store_true", help="machine-readable JSON output")
    p.add_argument("--ci", action="store_true", help="GitHub Actions annotation output")
    p.add_argument("--strict", action="store_true", help="treat warnings as errors")
    p.add_argument("--quiet", action="store_true", help="print one summary line when there are no errors")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="i18n_audit.py",
        description="Audit i18n locale files and source code for missing, empty, mismatched, undefined, and unused keys.",
    )
    parser.add_argument("--version", action="version", version=f"i18n_audit {VERSION}")
    sub = parser.add_subparsers(dest="command")
    make_check_parser(sub)
    make_scan_parser(sub)
    make_sync_parser(sub)

    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 2

    try:
        root = discover_locales_root(args.locales)
        catalogs = load_locales(root)
        base_name = pick_base(catalogs, args.base)
        base = catalogs[base_name]
        rep = Report()
        actions = None
        written = None

        if args.command == "check":
            check_catalogs(rep, catalogs, base_name)
            if args.source:
                scan_code(rep, base, base_name, args.source)
            if args.sync:
                targets = [n for n in sorted(catalogs) if n != base_name]
                if not targets:
                    rep.info("sync.none", "only the base locale exists; nothing to sync")
                else:
                    actions, written = sync_locales(catalogs, base_name, targets, args.write, args.empty)
                    add_count = sum(1 for a in actions if a["action"] == "add")
                    if add_count:
                        verb = "added" if args.write else "would add"
                        rep.info("sync.pending", f"{verb} {add_count} missing key(s) from {base_name}; run sync --write to apply" if not args.write else f"added {add_count} missing key(s) from {base_name}")
        elif args.command == "scan-code":
            sources = args.source or ["."]
            scan_code(rep, base, base_name, sources)
        elif args.command == "sync":
            targets = args.targets or [n for n in sorted(catalogs) if n != base_name]
            if not targets:
                raise UsageError("no target locales to sync (only the base locale exists)")
            actions, written = sync_locales(catalogs, base_name, targets, args.write, args.empty)
            added = sum(1 for a in actions if a["action"] == "add")
            if args.write:
                rep.info("sync.written", f"sync wrote {added} key(s) across {len(written)} file(s)")
            else:
                rep.info("sync.preview", f"sync would add {added} key(s); re-run with --write to apply")

        if actions is not None and not getattr(args, "json", False) and args.command == "sync" and not getattr(args, "ci", False):
            for a in actions:
                if a["action"] == "add":
                    shown = json.dumps(a["value"], ensure_ascii=False)
                    print(f"+ {a['locale']}  {a['key']} = {shown}")

        if args.command == "sync" and args.write and written and not getattr(args, "json", False) and not getattr(args, "ci", False):
            for w in written:
                print(f"wrote {w['file']} (+{w['added']} keys) backup: {w['backup']}")

        return finish(rep, args, base_name, catalogs, actions, written)
    except UsageError as exc:
        print(f"i18n_audit: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
