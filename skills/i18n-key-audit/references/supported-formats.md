# i18n-key-audit supported formats

`scripts/i18n_audit.py` works on JSON translation catalogs and the source files that call them. This reference lists what is recognized, the CLI surface, and the output shapes.

## Catalog layout

`--locales <path>` accepts a directory or a single JSON file. Without `--locales`, these directories are tried in order from the working directory:

`locales`, `messages`, `i18n`, `lang`, `src/locales`, `src/messages`, `src/i18n`, `public/locales`

| On disk | Locale name | Notes |
|---|---|---|
| `locales/en.json` | `en` | File stem is the locale. |
| `locales/en/common.json`, `locales/en/auth.json` | `en` | Top-level folder is the locale; all JSON files under it are merged. |
| `locales/ko.json` | `ko` | |
| `--locales path/to/en.json` | `en` | Single-file mode. |

- Top-level JSON must be an object. Nested objects flatten to dot-separated keys: `{"nav":{"home":"Home"}}` → `nav.home`.
- Lists, numbers, booleans, and non-empty objects without leaf strings become JSON strings for comparison; `null`, `""`, `{}` and `[]` count as empty.
- Empty strings (or whitespace-only strings) are `locale.empty`.
- Duplicate keys inside one JSON object follow standard `json.loads` behavior (last wins). They are not reported separately.
- Line numbers in findings are found by matching the leaf key name in the raw file; keys written inline on one line with other keys may have no line number.

## Base locale

`--base <name>` picks the reference locale. When omitted: `en` if present, otherwise the first locale alphabetically. Every other locale is compared to the base.

## Placeholder syntax

Compared per key between the base string and the target string, counting occurrences:

| Syntax | Example | Token compared |
|---|---|---|
| Double curly (i18next, Handlebars, Mustache) | `Hello {{name}}` | `{{name}}` |
| Single curly (python-babel, .NET, ICU simple args) | `{count} items` | `{count}` |
| Dollar curly (template literals, shell-like) | `Total ${amount}` | `${amount}` |
| printf-style | `%s off %d days`, `%1$s` | `%s`, `%d`, `%1$s` |

- `placeholder.missing` — a token in the base string is absent or less frequent in the target.
- `placeholder.extra` — the target has a token the base does not.
- Order of tokens is not compared, only names and counts.
- ICU plural/select blocks (`{count, plural, one {...} other {...}}`) are not parsed; those keys are not flagged automatically. Review them by hand.
- Name characters allowed inside `{{ }}`, `{ }`, `${ }`: letters, digits, `_`, `.`, `-`.

## Code patterns

Scanned extensions: `.js .jsx .ts .tsx .mjs .cjs .vue .svelte .astro .html`.
Skipped directories: `.git`, `node_modules`, `dist`, `build`, `out`, `vendor`, `venv`, `.venv`, `__pycache__`, `.next`, `.nuxt`, `coverage`, `target`, `.dart_tool`, `.turbo`, `.cache`.

Translation calls recognized (single, double, or backtick quotes):

| Pattern | Example |
|---|---|
| `t(...)` | `t('nav.home')`, `t("cart.total")` |
| `$t(...)` (vue-i18n) | `$t('common.save')` |
| `i18n.t(...)` | `i18n.t('errors.notFound')` |
| `translate(...)` | `translate('home.title')` |

- Keys containing `${...}` in a template literal are treated as dynamic and skipped, as are calls with a non-string first argument (`t(keyVariable)`).
- Object property access with another receiver (`obj.t('x')`) is not treated as a translation call.
- String literals must be on one line.

### Namespaces

If a file contains `useTranslations('ns')`, `getTranslations('ns')`, `useTranslation('ns')`, or `withTranslation('ns')`, then for each call key `k`:

1. If `k` exists in the base locale as-is, it resolves to `k`.
2. Otherwise, if `ns.k` exists in the base locale, it resolves to `ns.k`.
3. Otherwise it is reported as `code.undefined` with the raw key.

A namespace with no matching key (`ns` or `ns.*`) in the base locale raises a `code.namespace` warning.

### Findings

| Code | Severity | Meaning |
|---|---|---|
| `code.undefined` | error | Used in code, absent from the base locale. |
| `code.unused` | warning | Present in the base locale, referenced nowhere in the scanned code (dynamic keys can cause false positives). |
| `code.namespace` | warning | `useTranslations('ns')` namespace not found in the base locale. |
| `code.nocalls` | info | No `t()`/`$t()` calls found in the scanned files. |
| `code.nosource` | info | No source files matched `--source`. |

## Subcommands and flags

```
i18n_audit.py check      [--locales PATH] [--base NAME] [--source PATH]...
                         [--sync] [--write] [--empty]
                         [--json] [--ci] [--strict] [--quiet]

i18n_audit.py scan-code  [--locales PATH] [--base NAME] [--source PATH]...
                         [--json] [--ci] [--strict] [--quiet]

i18n_audit.py sync       [--locales PATH] [--base NAME] [--locale NAME]...
                         [--write] [--empty]
                         [--json] [--ci] [--strict] [--quiet]
```

| Flag | Applies to | Effect |
|---|---|---|
| `--locales PATH` | all | Locale directory or single JSON file. Auto-discovered if omitted. |
| `--base NAME` | all | Base locale (default `en`, else first alphabetically). |
| `--source PATH` | `check`, `scan-code` | File or directory to scan; repeatable. `scan-code` defaults to `.`. `check` scans only when given. |
| `--locale NAME` | `sync` | Target locale; repeatable. Default: every locale except the base. |
| `--sync` | `check` | Also preview missing-key sync from the base locale. |
| `--write` | `sync`, `check --sync` | Apply sync, creating `<file>.bak-YYYYMMDD-HHMMSS` first. |
| `--empty` | `sync`, `check --sync` | Insert `""` placeholders instead of copying base strings. |
| `--json` | all | JSON report. |
| `--ci` | all | GitHub Actions annotations (`::error file=...,line=...::...`). |
| `--strict` | all | Warnings also fail the run (exit `1`). |
| `--quiet` | all | One summary line when there are no errors. |
| `--version` | top level | Print version. |

## Sync behavior

- Only keys present in the base locale and absent from the target are added. Existing values are never modified.
- Nested keys are inserted at their dotted position in the target JSON. If a path conflicts with an existing non-object value, that key is skipped.
- Output is rewritten as `json.dumps(data, ensure_ascii=False, indent=2)` plus a trailing newline.
- Sync supports single-file catalogs only; a locale split across multiple files exits `2`.
- `check --sync --write` also invokes sync for every non-base locale.

## JSON output

```json
{
  "ok": false,
  "version": "1.0.0",
  "base": "en",
  "locales": {"en": 42, "ko": 39},
  "counts": {"error": 3, "warning": 1, "info": 0},
  "findings": [
    {
      "severity": "error",
      "code": "locale.missing",
      "key": "nav.about",
      "locale": "ko",
      "file": "locales/ko.json",
      "line": null,
      "message": "'nav.about' is missing in ko (present in en)"
    }
  ],
  "sync": [],
  "written": []
}
```

- `locales` maps each locale name to its flattened key count.
- `sync` entries: `{"locale", "key", "value", "action"}` where `action` is `add` or `none`.
- `written` entries: `{"file", "backup", "added"}`.
- `sync` and `written` are present only for `sync` runs and `check --sync`.
- `ok` is true when there are no errors and (without `--strict`) warnings are allowed.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | No errors (warnings allowed unless `--strict`). |
| `1` | Errors found, or warnings found with `--strict`. |
| `2` | Usage problem: path missing, unreadable or invalid JSON, non-object top level, missing target locale, multi-file sync target. |
