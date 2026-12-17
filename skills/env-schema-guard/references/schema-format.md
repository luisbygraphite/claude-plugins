# envguard schema format

A schema is one JSON file (`envguard.json` by default) that declares every environment variable a project accepts. `scripts/envguard.py check` validates an env file against it, compares it with an example file, and scans code for variables it does not declare.

## Top level

```json
{
  "version": 1,
  "allow_extra": false,
  "vars": { }
}
```

| Field | Type | Default | Meaning |
|---|---|---|---|
| `version` | int | `1` | Schema format version. Keep at `1`. |
| `allow_extra` | bool | `false` | When `false`, a variable present in the env file but missing from `vars` is an **error**. When `true`, it is only a warning (still an error under `--strict-keys`). |
| `vars` | object | required | Map of variable name to its spec. |

## Variable spec

```json
"DATABASE_URL": {
  "type": "url",
  "required": true,
  "secret": true,
  "required_if": "STORAGE_DRIVER=s3",
  "enum": ["development", "test", "production"],
  "pattern": "^https://",
  "min_length": 32,
  "max_length": 4096,
  "min": 1,
  "max": 65535,
  "default": "3000"
}
```

| Key | Meaning |
|---|---|
| `type` | One of `string`, `int`, `float`, `bool`, `url`, `email`, `json`, `uuid`, `port`. Default `string`. |
| `required` | The variable must be present and non-empty in the env file. |
| `required_if` | `"OTHER=value"` makes this variable required when `OTHER` has that value; `"OTHER!=value"` makes it required otherwise. Evaluated before `required` is considered. |
| `default` | A fallback the application applies. When the variable is absent, `check` reports a note instead of a missing-variable error. Validation of the default itself is not performed. |
| `enum` (alias `values`, `one_of`) | Exact allowed values. Comparison is case-sensitive. |
| `pattern` | Python regular expression that must match somewhere in the value (`re.search`). |
| `min_length` / `max_length` | Character count bounds, evaluated on the parsed value. |
| `min` / `max` | Numeric bounds for `int` / `float` / `port` values. |
| `secret` | The value is sensitive. A concrete value in the example file becomes an **error** (example files get committed); a placeholder-looking value is accepted. |

## Type semantics

| Type | Accepted |
|---|---|
| `string` | Anything. |
| `int` | Base-10 integer, optional leading `-`. |
| `float` | Anything Python's `float()` accepts. |
| `bool` | `1/0`, `true/false`, `yes/no`, `on/off`, `y/n`, `t/f` (case-insensitive). Empty is rejected when required. |
| `url` | Has a scheme and a host or path, no spaces. `postgres://`, `redis://`, `https://` all pass. |
| `email` | `local@domain.tld` shape. |
| `json` | Parses with `json.loads`. |
| `uuid` | Canonical 8-4-4-4-12 hex UUID. |
| `port` | Integer 1-65535. |

## Env file parsing rules

- `KEY=VALUE`, optional `export ` prefix.
- `#` starts a comment on its own line; an inline `#` after a space ends the value.
- Single quotes keep the value literally. Double quotes allow `\n`, `\t`, `\r`, `\"`, `\\`.
- Blank values, placeholder values (`changeme`, `<your-key>`, `${VAR}`, `xxx`, `password`), and repeated keys are treated as described by the check.
- Multi-line quoted values are not supported; a continued value is read as a separate line.

## Code scanning

`--scan <path>` accepts a file or a directory. Directories skip `.git`, `node_modules`, `dist`, `build`, `out`, `vendor`, `venv`, `.venv`, `__pycache__`, `.next`, `.nuxt`, `coverage`, `target`, `.dart_tool`.

Recognized references:

| Language | Pattern |
|---|---|
| JavaScript / TypeScript | `process.env.NAME`, `process.env["NAME"]`, `import.meta.env.NAME`, `import.meta.env["NAME"]` |
| Python | `os.environ["NAME"]`, `os.environ.get("NAME")`, `os.getenv("NAME")` |
| Ruby | `ENV["NAME"]`, `ENV.fetch("NAME")` |
| Go | `os.Getenv("NAME")`, `os.LookupEnv("NAME")` |
| Deno / Bun | `Deno.env.get("NAME")` |
| PHP | `getenv("NAME")`, `$_ENV["NAME"]` |

Findings:

- `code.undeclared` (error) — read in code, absent from the schema. This is the drift that breaks production.
- `code.unset` (warning) — declared and read, but not set and without a default.
- `code.unused` (warning) — declared in the schema, never read in the scanned code. Usually a stale entry, sometimes a variable read through a dynamic key.

## CI usage

```yaml
- name: env schema
  run: python3 scripts/envguard.py check --schema envguard.json --env .env --example .env.example --scan src --ci
```

`--ci` prints `::error file=...,line=...::message` lines that GitHub Actions renders as annotations, then a one-line summary. Exit code `1` fails the job.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | No errors (warnings allowed unless `--strict`). |
| `1` | Errors found, or warnings found with `--strict`. |
| `2` | Usage problem: schema missing or unreadable, env file missing, example unreadable for `sync`. |
