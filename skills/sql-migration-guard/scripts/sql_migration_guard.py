#!/usr/bin/env python3
"""sql_migration_guard.py — static risk analyzer for SQL migrations (zero dependencies).

Scans .sql migration files for destructive or locking DDL/DML — DROP TABLE,
DROP COLUMN, TRUNCATE, ADD COLUMN ... NOT NULL without DEFAULT, non-concurrent
index builds, UPDATE/DELETE without WHERE, LOCK TABLE, and more — and prints
text, JSON, or Markdown reports with CI-friendly exit codes.

Usage:
    python3 sql_migration_guard.py path/to/migrations [more.sql ...]
        [--dialect postgres|mysql|sqlite] [--format text|json|markdown]
        [--ci] [--fail-on critical|high|medium|low|none]
        [--ignore CODE1,CODE2] [--assume-transaction]

Exit codes:
    0  no finding at or above --fail-on (or --ci not given)
    1  --ci given and at least one finding at or above --fail-on
    2  usage / file / decoding error
"""

import argparse
import json
import re
import sys
from pathlib import Path

VERSION = "1.0.0"

SEVERITIES = ("critical", "high", "medium", "low")
SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "none": 0}

DIALECTS = ("postgres", "mysql", "sqlite")

DOLLAR_TAG_RE = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$")
MAX_SNIPPET = 160

# ---------------------------------------------------------------------------
# Tokenizer / statement splitter
# ---------------------------------------------------------------------------


class Token:
    __slots__ = ("kind", "text", "upper", "line")

    def __init__(self, kind, text, upper, line):
        self.kind = kind      # word | ident | string | number | symbol
        self.text = text
        self.upper = upper
        self.line = line


def scan_statements(source, dialect):
    """Split SQL source into statements, each a list of Token objects."""
    statements = []
    tokens = []
    stmt_line = None

    def flush():
        nonlocal tokens, stmt_line
        if tokens:
            statements.append({"tokens": tokens, "line": stmt_line})
        tokens = []
        stmt_line = None

    n = len(source)
    i = 0
    line = 1
    bol = True  # at beginning of line (only whitespace so far)

    while i < n:
        ch = source[i]

        if ch == "\n":
            line += 1
            bol = True
            i += 1
            continue
        if ch in " \t\r\f\v":
            i += 1
            continue

        # -- line comment
        if ch == "-" and source.startswith("--", i):
            j = source.find("\n", i)
            if j == -1:
                break
            i = j
            continue

        # # line comment (MySQL, or at start of a line)
        if ch == "#" and (dialect == "mysql" or bol):
            j = source.find("\n", i)
            if j == -1:
                break
            i = j
            continue

        # /* block comment */ (nested)
        if ch == "/" and source.startswith("/*", i):
            depth = 1
            i += 2
            while i < n and depth:
                if source.startswith("/*", i):
                    depth += 1
                    i += 2
                elif source.startswith("*/", i):
                    depth -= 1
                    i += 2
                else:
                    if source[i] == "\n":
                        line += 1
                        bol = True
                    i += 1
            continue

        bol = False

        # $tag$ dollar-quoted string (PostgreSQL)
        if ch == "$" and dialect != "mysql":
            m = DOLLAR_TAG_RE.match(source, i)
            if m:
                tag = m.group(0)
                end = source.find(tag, m.end())
                end = n if end == -1 else end + len(tag)
                seg = source[i:end]
                if stmt_line is None:
                    stmt_line = line
                tokens.append(Token("string", seg, "$STR", line))
                line += seg.count("\n")
                bol = seg.endswith("\n")
                i = end
                continue

        # 'string literal'
        if ch == "'":
            start_line = line
            j = i + 1
            while j < n:
                c = source[j]
                if c == "\\" and dialect == "mysql" and j + 1 < n:
                    if source[j + 1] == "\n":
                        line += 1
                    j += 2
                    continue
                if c == "'":
                    if j + 1 < n and source[j + 1] == "'":
                        j += 2
                        continue
                    j += 1
                    break
                if c == "\n":
                    line += 1
                j += 1
            if stmt_line is None:
                stmt_line = start_line
            text = source[i:j]
            tokens.append(Token("string", text, text, start_line))
            i = j
            continue

        # "quoted" or `quoted` identifier
        if ch in ('"', "`"):
            quote = ch
            start_line = line
            j = i + 1
            while j < n:
                c = source[j]
                if c == quote:
                    if j + 1 < n and source[j + 1] == quote:
                        j += 2
                        continue
                    j += 1
                    break
                if c == "\n":
                    line += 1
                j += 1
            text = source[i:j]
            inner = text[1:-1] if len(text) >= 2 else text
            if stmt_line is None:
                stmt_line = start_line
            tokens.append(Token("ident", text, inner.upper(), start_line))
            i = j
            continue

        # statement separator
        if ch == ";":
            flush()
            i += 1
            continue

        # word / keyword / unquoted identifier
        if ch.isalnum() or ch == "_" or ord(ch) > 127:
            j = i + 1
            while j < n and (
                source[j].isalnum() or source[j] in "_$" or ord(source[j]) > 127
            ):
                j += 1
            text = source[i:j]
            if stmt_line is None:
                stmt_line = line
            tokens.append(Token("word", text, text.upper(), line))
            i = j
            continue

        # symbol / operator
        if stmt_line is None:
            stmt_line = line
        tokens.append(Token("symbol", ch, ch, line))
        i += 1

    flush()
    return statements


# ---------------------------------------------------------------------------
# Token helpers
# ---------------------------------------------------------------------------


def depths(tokens):
    """Paren depth *before* each token (closing paren reports its inner depth)."""
    d = 0
    out = []
    for t in tokens:
        if t.kind == "symbol" and t.text == "(":
            out.append(d)
            d += 1
        elif t.kind == "symbol" and t.text == ")":
            d = max(0, d - 1)
            out.append(d)
        else:
            out.append(d)
    return out


def split_top_level(tokens):
    """Split a token list on top-level commas."""
    parts = []
    cur = []
    d = 0
    for t in tokens:
        if t.kind == "symbol":
            if t.text == "(":
                d += 1
            elif t.text == ")":
                d = max(0, d - 1)
            elif t.text == "," and d == 0:
                if cur:
                    parts.append(cur)
                cur = []
                continue
        cur.append(t)
    if cur:
        parts.append(cur)
    return parts


def words_of(tokens):
    return [t.upper for t in tokens if t.kind == "word"]


def has_seq(words, seq):
    n = len(seq)
    for i in range(len(words) - n + 1):
        if words[i : i + n] == list(seq):
            return True
    return False


def word_at(tokens, i):
    if 0 <= i < len(tokens) and tokens[i].kind == "word":
        return tokens[i].upper
    return None


def next_word_index(tokens, start=0):
    for i in range(start, len(tokens)):
        if tokens[i].kind == "word":
            return i
    return -1


def read_name(tokens, i, stop_words=frozenset()):
    """Read a possibly dotted/schema-qualified identifier starting at i."""
    while i < len(tokens) and word_at(tokens, i) in (
        "IF",
        "EXISTS",
        "COLUMN",
        "CONCURRENTLY",
        "ONLY",
        "TABLE",
    ):
        i += 1
    parts = []
    while i < len(tokens):
        t = tokens[i]
        if t.kind in ("word", "ident"):
            if parts and t.kind == "word" and t.upper in stop_words:
                break
            if parts and t.kind == "word" and t.upper in (
                "ADD", "DROP", "ALTER", "RENAME", "SET", "MODIFY", "CHANGE",
                "ON", "TO", "TYPE", "USING", "WHERE", "FROM", "VALUES",
                "CASCADE", "RESTRICT", "DEFAULT", "NULL", "NOT", "CONSTRAINT",
                "PRIMARY", "FOREIGN", "UNIQUE", "CHECK", "REFERENCES", "AS",
                "BEGIN", "COMMIT",
            ):
                break
            parts.append(t.text if t.kind == "word" else t.text.strip('"`'))
            i += 1
        elif t.kind == "symbol" and t.text == ".":
            parts.append(".")
            i += 1
        else:
            break
    return "".join(parts) if parts else None


def read_column_name(tokens, i, skip=("COLUMN", "IF", "EXISTS")):
    """Read a single column identifier (no type, no dotted qualifier)."""
    while i < len(tokens) and word_at(tokens, i) in skip:
        i += 1
    if i < len(tokens) and tokens[i].kind in ("word", "ident"):
        t = tokens[i]
        return t.text if t.kind == "word" else t.text.strip('"`')
    return None


def snippet(tokens, limit=MAX_SNIPPET):
    text = " ".join(t.text for t in tokens)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    return text


def has_top_level_word(tokens, word):
    d = depths(tokens)
    for idx, t in enumerate(tokens):
        if d[idx] == 0 and t.kind == "word" and t.upper == word:
            return idx
    return -1


def tautological_where(tokens, where_idx):
    """Return True when the WHERE clause is a bare always-true predicate."""
    sig = []
    for t in tokens[where_idx + 1 :]:
        if t.kind == "word":
            sig.append(t.upper)
        elif t.kind == "string":
            sig.append(t.text.upper().replace(" ", ""))
        elif t.kind == "number":
            sig.append(t.text)
        elif t.kind == "symbol" and t.text in "=()<>!":
            sig.append(t.text)
        else:
            return False
        if len(sig) > 8:
            return False
    return tuple(sig) in {("1", "=", "1"), ("TRUE",), ("'1'", "=", "'1'")}


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------

VOLATILE_FUNC_NAMES = frozenset(
    {
        "RANDOM",
        "GEN_RANDOM_UUID",
        "UUID_GENERATE_V1",
        "UUID_GENERATE_V4",
        "UUID",
        "NEXTVAL",
        "CLOCK_TIMESTAMP",
        "TIMEOFDAY",
    }
)

ALTER_ACTIONS = frozenset(
    {
        "ADD", "DROP", "ALTER", "RENAME", "MODIFY", "CHANGE", "SET", "RESET",
        "LOCK", "ENABLE", "DISABLE", "VALIDATE", "CLUSTER", "INHERIT", "NO",
        "FORCE", "OWNER", "ATTACH", "DETACH", "REPLICA", "IDENTITY", "ENABLE",
    }
)


def suggestion_for(code, dialect):
    other = "PostgreSQL" if dialect != "postgres" else "MySQL 8"
    if code == "DROP_TABLE":
        return (
            "Confirm a recent backup/PITR exists and that no code still references the table. "
            "Prefer a two-step release: stop reads/writes first, rename to *_deprecated, and drop "
            "only after a retention window."
        )
    if code == "DROP_COLUMN":
        return (
            "Deploy app code that no longer reads the column first; drop the column in a later "
            "migration after a backup. Consider deprecating the column instead of dropping it immediately."
        )
    if code == "TRUNCATE_TABLE":
        return (
            "Delete in batches with DELETE ... WHERE in chunks, or swap in a new empty table/partition. "
            "TRUNCATE removes every row at once and cannot be rolled back on some engines."
        )
    if code in ("DROP_SCHEMA", "DROP_DATABASE"):
        return (
            "This removes every object inside the schema/database. Double-check the target and take "
            "a backup; prefer dropping individual objects one by one."
        )
    if code == "ADD_COLUMN_NOT_NULL_NO_DEFAULT":
        return (
            "Add the column as nullable first, backfill in batches, then SET DEFAULT (or add a default) "
            "and SET NOT NULL after the backfill. Adding NOT NULL without DEFAULT fails on non-empty tables."
        )
    if code == "ADD_COLUMN_NOT_NULL_WITH_DEFAULT":
        return (
            "Safe on modern engines (PostgreSQL 11+, MySQL 8) for constant defaults, but older PostgreSQL "
            "and large MySQL tables may rewrite/lock the table. Consider nullable + backfill on huge tables."
        )
    if code == "ADD_COLUMN_VOLATILE_DEFAULT":
        return (
            "A volatile default (random(), gen_random_uuid(), nextval(), clock_timestamp()) forces a "
            "full table rewrite on PostgreSQL. Add the column nullable, backfill in batches, then set the default."
        )
    if code == "ALTER_COLUMN_TYPE":
        return (
            "Changing a column type usually rewrites the table under an ACCESS EXCLUSIVE lock and can "
            "truncate data. Use a new column + backfill + swap, or verify the USING cast and run in a low-traffic window."
        )
    if code == "SET_NOT_NULL":
        return (
            "Clean up NULLs, then on PostgreSQL add CHECK (col IS NOT NULL) NOT VALID, VALIDATE CONSTRAINT, "
            "and finally SET NOT NULL (no long ACCESS EXCLUSIVE scan)."
        )
    if code == "CREATE_INDEX_NON_CONCURRENTLY":
        if dialect == "postgres":
            return (
                "Use CREATE INDEX CONCURRENTLY (outside a transaction block) so writes are not blocked "
                "while the index builds; set statement_timeout/lock_timeout for the wait."
            )
        if dialect == "mysql":
            return (
                "MySQL 8 online DDL: add ALGORITHM=INPLACE, LOCK=NONE where the operation supports it, or "
                "use a tool like gh-ost / pt-online-schema-change for very large tables."
            )
        return (
            "SQLite has no CONCURRENTLY: the build blocks the entire database. Run it in a low-traffic "
            "window or build the index before loading bulk data."
        )
    if code == "CONCURRENTLY_IN_TRANSACTION":
        return (
            "CREATE INDEX CONCURRENTLY cannot run inside a transaction block. Run it as its own migration "
            "outside BEGIN/COMMIT (disable per-migration transaction wrapping in your migration tool)."
        )
    if code == "DROP_INDEX_NON_CONCURRENTLY":
        if dialect == "postgres":
            return "Use DROP INDEX CONCURRENTLY (outside a transaction block) to avoid blocking writes."
        if dialect == "mysql":
            return "Use ALTER TABLE ... DROP INDEX ... ALGORITHM=INPLACE, LOCK=NONE where supported."
        return "Run in a low-traffic window; SQLite locks the whole database during DDL."
    if code == "LOCK_TABLE":
        return (
            "Explicit LOCK TABLE blocks other sessions. Avoid it in migrations; if truly needed use the "
            "weakest mode (ROW EXCLUSIVE) and a short lock_timeout."
        )
    if code == "DELETE_WITHOUT_WHERE":
        return (
            "A DELETE without WHERE removes every row. Add a WHERE clause, or if intentional take a backup "
            "and consider TRUNCATE (still destructive)."
        )
    if code == "UPDATE_WITHOUT_WHERE":
        return (
            "An UPDATE without WHERE rewrites every row (and can lock the table for a long time). "
            "Add a WHERE clause or split the rewrite into batched updates."
        )
    if code == "TAUTOLOGICAL_WHERE":
        return (
            "The WHERE clause always evaluates to true (1=1 / TRUE), so it matches every row — same as "
            "no WHERE. Replace it with a real condition."
        )
    if code == "ADD_UNIQUE_CONSTRAINT" or code == "ADD_PRIMARY_KEY":
        if dialect == "postgres":
            return (
                "Build the index first with CREATE UNIQUE INDEX CONCURRENTLY, then attach it with "
                "ALTER TABLE ... ADD CONSTRAINT ... UNIQUE USING INDEX ... (no long lock)."
            )
        return (
            "Building a UNIQUE/PRIMARY KEY index locks the table while it scans. Use online DDL "
            "(ALGORITHM=INPLACE, LOCK=NONE) where supported or gh-ost / pt-online-schema-change."
        )
    if code == "ADD_FOREIGN_KEY":
        if dialect == "postgres":
            return (
                "Add the constraint with NOT VALID, then run VALIDATE CONSTRAINT separately — that avoids "
                "scanning the whole table under an exclusive lock."
            )
        return (
            "Verify existing rows satisfy the key first; use online DDL or gh-ost/pt-online-schema-change "
            "on large tables. MySQL still locks while validating the FK."
        )
    if code == "ADD_CHECK_CONSTRAINT":
        if dialect == "postgres":
            return (
                "Add the CHECK constraint with NOT VALID and run VALIDATE CONSTRAINT in a separate "
                "statement to avoid a long ACCESS EXCLUSIVE scan."
            )
        return "Verify existing rows pass the check first; use online DDL on large tables."
    if code == "DROP_CONSTRAINT":
        return (
            "Dropping a constraint silently removes an invariant. Confirm app code and data still satisfy "
            "it, and keep a schema backup."
        )
    if code in ("RENAME_COLUMN", "RENAME_TABLE"):
        return (
            "Renaming breaks running app code mid-deploy. Prefer add-new / dual-write / backfill / "
            "remove-old, or ship the rename with a coordinated deploy and a compatibility view."
        )
    return "Review the statement and apply the safe alternative described in references/danger-rules.md."


def make_finding(code, severity, message, stmt, tokens, table=None, line=None):
    return {
        "severity": severity,
        "code": code,
        "message": message,
        "file": stmt["file"],
        "line": stmt["line"] if line is None else line,
        "table": table,
        "statement": snippet(tokens),
        "suggestion": suggestion_for(code, stmt["dialect"]),
    }


def has_volatile_default(action_tokens):
    d = depths(action_tokens)
    for idx, t in enumerate(action_tokens):
        if t.kind == "word" and t.upper == "DEFAULT" and d[idx] == 0:
            rest = action_tokens[idx + 1 :]
            for k, rt in enumerate(rest):
                if rt.kind != "word":
                    continue
                if rt.upper in VOLATILE_FUNC_NAMES:
                    if k + 1 < len(rest) and rest[k + 1].kind == "symbol" and rest[k + 1].text == "(":
                        return rt.upper
                    if rt.upper in ("CURRENT_TIMESTAMP",):
                        return rt.upper
            return None
    return None


def is_not_null(words):
    return has_seq(words, ("NOT", "NULL"))


def has_word(words, w):
    return w in words


def analyze_alter_action(action, table, stmt, findings):
    if not action:
        return
    w0 = word_at(action, 0)
    words = words_of(action)
    dialect = stmt["dialect"]
    line = action[0].line

    def emit(code, severity, message):
        findings.append(make_finding(code, severity, message, stmt, action, table, line))

    if w0 == "DROP":
        i = 1
        while i < len(action) and word_at(action, i) in ("IF", "EXISTS"):
            i += 1
        if i >= len(action):
            return
        kw = word_at(action, i)
        if kw == "DEFAULT" or kw == "NOT":
            return  # DROP DEFAULT / DROP NOT NULL — not dangerous
        if kw == "CONSTRAINT":
            name = read_name(action, i + 1)
            emit(
                "DROP_CONSTRAINT", "medium",
                "Drops constraint%s — removes an invariant immediately."
                % ((" " + name) if name else ""),
            )
            return
        if kw == "INDEX":
            name = read_name(action, i + 1)
            emit(
                "DROP_INDEX_NON_CONCURRENTLY", "medium",
                "Drops index%s under a table lock." % ((" " + name) if name else ""),
            )
            return
        if kw in ("PRIMARY", "FOREIGN", "UNIQUE", "CHECK", "KEY"):
            emit(
                "DROP_CONSTRAINT", "medium",
                "Drops %s constraint — removes an invariant immediately." % kw,
            )
            return
        # DROP [COLUMN] [IF EXISTS] col  (or short form: DROP col)
        col = read_column_name(action, i, skip=("COLUMN", "IF", "EXISTS"))
        emit(
            "DROP_COLUMN", "critical",
            "Drops column%s — the data is permanently lost."
            % ((" " + col) if col else ""),
        )
        return

    if w0 == "RENAME":
        if has_word(words, "INDEX") or has_word(words, "CONSTRAINT"):
            return
        if has_word(words, "COLUMN"):
            col = read_column_name(action, 2)
            emit(
                "RENAME_COLUMN", "medium",
                "Renames column%s — breaks queries/deployments still using the old name."
                % ((" " + col) if col else ""),
            )
            return
        if has_word(words, "TO"):
            new_name = None
            for idx, t in enumerate(action):
                if t.kind == "word" and t.upper == "TO":
                    new_name = read_name(action, idx + 1)
                    break
            emit(
                "RENAME_TABLE", "medium",
                "Renames table%s — breaks queries/deployments still using the old name."
                % ((" to " + new_name) if new_name else ""),
            )
            return
        return

    if w0 == "ADD":
        # Constraint additions
        is_constraint = any(
            word_at(action, i) == "CONSTRAINT" for i in range(min(len(action), 4))
        ) or (word_at(action, 1) in ("PRIMARY", "UNIQUE", "FOREIGN", "CHECK", "EXCLUDE"))
        if is_constraint or has_word(words, "REFERENCES"):
            if has_word(words, "PRIMARY") and has_word(words, "KEY"):
                if dialect == "postgres" and has_seq(words, ("USING", "INDEX")):
                    return  # attaches an existing index — safe pattern
                emit(
                    "ADD_PRIMARY_KEY", "medium",
                    "Adds a PRIMARY KEY constraint — builds a unique index while locking the table.",
                )
                return
            if has_word(words, "UNIQUE"):
                if dialect == "postgres" and has_seq(words, ("USING", "INDEX")):
                    return  # attaches an existing index — safe pattern
                emit(
                    "ADD_UNIQUE_CONSTRAINT", "medium",
                    "Adds a UNIQUE constraint — builds a unique index while locking the table.",
                )
                return
            if has_word(words, "FOREIGN") or has_word(words, "REFERENCES"):
                if dialect == "postgres" and has_seq(words, ("NOT", "VALID")):
                    return  # safe two-step pattern
                emit(
                    "ADD_FOREIGN_KEY", "medium",
                    "Adds a FOREIGN KEY constraint — validates every existing row under a lock.",
                )
                return
            if has_word(words, "CHECK"):
                if dialect == "postgres" and has_seq(words, ("NOT", "VALID")):
                    return
                emit(
                    "ADD_CHECK_CONSTRAINT", "low",
                    "Adds a CHECK constraint — scans every existing row before it takes effect.",
                )
                return
            return

        # MySQL inline index: ALTER TABLE t ADD INDEX idx (col) / ADD KEY ...
        idx_kw = word_at(action, 1)
        idx_pos = None
        if idx_kw == "INDEX" or idx_kw == "KEY":
            idx_pos = 1
        elif word_at(action, 2) in ("INDEX", "KEY"):
            idx_pos = 2
        if idx_pos is not None:
            name = read_name(action, idx_pos + 1, stop_words={"ON", "USING"})
            sev = "medium" if dialect == "sqlite" else "high"
            emit(
                "CREATE_INDEX_NON_CONCURRENTLY", sev,
                "Adds index%s inside ALTER TABLE — blocks writes for the whole index build."
                % ((" " + name) if name else ""),
            )
            return

        # Column definition: ADD [COLUMN] [IF NOT EXISTS] name type ...
        col = read_column_name(action, 1, skip=("COLUMN", "IF", "EXISTS"))

        # Inline UNIQUE / PRIMARY KEY / REFERENCES on a column
        if has_word(words, "PRIMARY") and has_word(words, "KEY"):
            emit(
                "ADD_PRIMARY_KEY", "medium",
                "Adds column%s with PRIMARY KEY — builds a unique index while locking the table."
                % ((" " + col) if col else ""),
            )
        elif has_word(words, "UNIQUE"):
            emit(
                "ADD_UNIQUE_CONSTRAINT", "medium",
                "Adds column%s with UNIQUE — builds a unique index while locking the table."
                % ((" " + col) if col else ""),
            )
        elif has_word(words, "REFERENCES"):
            if not (dialect == "postgres" and has_seq(words, ("NOT", "VALID"))):
                emit(
                    "ADD_FOREIGN_KEY", "medium",
                    "Adds column%s with REFERENCES — validates the foreign key while locking the table."
                    % ((" " + col) if col else ""),
                )

        nn = is_not_null(words)
        has_default = has_word(words, "DEFAULT")
        volatile = has_volatile_default(action)
        col_label = (" " + col) if col else ""

        if volatile:
            emit(
                "ADD_COLUMN_VOLATILE_DEFAULT", "medium",
                "Adds column%s with volatile DEFAULT %s() — forces a full table rewrite on PostgreSQL."
                % (col_label, volatile),
            )
        elif nn and not has_default:
            emit(
                "ADD_COLUMN_NOT_NULL_NO_DEFAULT", "high",
                "Adds column%s as NOT NULL without DEFAULT — fails on any table that already has rows."
                % col_label,
            )
        elif nn and has_default:
            emit(
                "ADD_COLUMN_NOT_NULL_WITH_DEFAULT", "low",
                "Adds column%s as NOT NULL with DEFAULT — fine on modern engines; older PostgreSQL/MySQL may rewrite the table."
                % col_label,
            )
        return

    if w0 in ("MODIFY", "CHANGE"):
        col = read_column_name(action, 1)
        emit(
            "ALTER_COLUMN_TYPE", "high",
            "Changes definition of column%s (MySQL %s) — usually rewrites the table under a lock and can truncate data."
            % (((" " + col) if col else ""), w0),
        )
        return

    if w0 == "ALTER":
        # ALTER [COLUMN] name TYPE ... | SET NOT NULL | SET/DROP DEFAULT
        if has_word(words, "TYPE"):
            col = read_column_name(action, 1)
            emit(
                "ALTER_COLUMN_TYPE", "high",
                "Changes type of column%s — rewrites the table under an ACCESS EXCLUSIVE lock and can truncate data."
                % ((" " + col) if col else ""),
            )
            return
        if has_seq(words, ("SET", "NOT", "NULL")):
            col = read_column_name(action, 1)
            emit(
                "SET_NOT_NULL", "medium",
                "Sets column%s NOT NULL — scans the whole table while holding an ACCESS EXCLUSIVE lock."
                % ((" " + col) if col else ""),
            )
            return
        return


def analyze_statement(tokens, stmt, findings):
    if not tokens:
        return
    w0 = word_at(tokens, 0)
    dialect = stmt["dialect"]

    # DROP ...
    if w0 == "DROP":
        w1 = word_at(tokens, 1)
        if w1 == "TABLE":
            name = read_name(tokens, 2)
            findings.append(
                make_finding(
                    "DROP_TABLE", "critical",
                    "Drops table%s — all rows are permanently removed."
                    % ((" " + name) if name else ""),
                    stmt, tokens, name,
                )
            )
            return
        if w1 == "SCHEMA":
            name = read_name(tokens, 2)
            findings.append(
                make_finding(
                    "DROP_SCHEMA", "critical",
                    "Drops schema%s — every object inside it is removed."
                    % ((" " + name) if name else ""),
                    stmt, tokens, name,
                )
            )
            return
        if w1 == "DATABASE":
            name = read_name(tokens, 2)
            findings.append(
                make_finding(
                    "DROP_DATABASE", "critical",
                    "Drops database%s — every schema, table, and row is removed."
                    % ((" " + name) if name else ""),
                    stmt, tokens, name,
                )
            )
            return
        if w1 == "INDEX":
            words = words_of(tokens)
            if dialect == "postgres" and has_word(words, "CONCURRENTLY"):
                return
            name = read_name(tokens, 2)
            findings.append(
                make_finding(
                    "DROP_INDEX_NON_CONCURRENTLY", "medium",
                    "Drops index%s with a blocking lock." % ((" " + name) if name else ""),
                    stmt, tokens, None,
                )
            )
            return
        return

    if w0 == "TRUNCATE":
        name = read_name(tokens, 1)
        findings.append(
            make_finding(
                "TRUNCATE_TABLE", "critical",
                "TRUNCATE%s — removes every row at once with no WHERE possible."
                % ((" " + name) if name else ""),
                stmt, tokens, name,
            )
        )
        return

    if w0 == "ALTER":
        w1 = word_at(tokens, 1)
        if w1 == "TABLE":
            i = 2
            while i < len(tokens) and word_at(tokens, i) in ("IF", "EXISTS", "ONLY"):
                i += 1
            table = read_name(tokens, i)
            # Walk past the table name to find the action list
            j = i
            while j < len(tokens):
                t = tokens[j]
                if t.kind in ("word", "ident") or (
                    t.kind == "symbol" and t.text in (".", "*")
                ):
                    if j > i and t.kind == "word" and t.upper in ALTER_ACTIONS:
                        break
                    j += 1
                else:
                    break
            actions = split_top_level(tokens[j:])
            for action in actions:
                analyze_alter_action(action, table, stmt, findings)
            return
        if w1 == "SYSTEM":
            return
        return

    if w0 == "CREATE":
        words = words_of(tokens)
        # CREATE [UNIQUE] INDEX
        index_pos = -1
        for k in range(min(len(tokens), 5)):
            if word_at(tokens, k) == "INDEX":
                index_pos = k
                break
        if index_pos != -1 and word_at(tokens, 0) == "CREATE" and word_at(tokens, 1) != "TABLE":
            has_concurrently = False
            for k in range(index_pos + 1, min(len(tokens), index_pos + 5)):
                if word_at(tokens, k) == "CONCURRENTLY":
                    has_concurrently = True
                    break
            name = read_name(tokens, index_pos + 1)
            if has_concurrently:
                if stmt["in_transaction"]:
                    findings.append(
                        make_finding(
                            "CONCURRENTLY_IN_TRANSACTION", "high",
                            "CREATE INDEX CONCURRENTLY runs inside a transaction block (BEGIN/COMMIT) and will fail.",
                            stmt, tokens, None,
                        )
                    )
                return
            sev = "medium" if dialect == "sqlite" else "high"
            findings.append(
                make_finding(
                    "CREATE_INDEX_NON_CONCURRENTLY", sev,
                    "Creates index%s without CONCURRENTLY — blocks writes for the whole index build."
                    % ((" " + name) if name else ""),
                    stmt, tokens, None,
                )
            )
            return
        return

    if w0 == "LOCK":
        words = words_of(tokens)
        if has_word(words, "TABLE") or has_word(words, "TABLES"):
            findings.append(
                make_finding(
                    "LOCK_TABLE", "high",
                    "Explicit LOCK TABLE blocks other sessions for the rest of the transaction.",
                    stmt, tokens, None,
                )
            )
        return

    if w0 == "DELETE":
        where_idx = has_top_level_word(tokens, "WHERE")
        name = read_name(tokens, 2 if word_at(tokens, 1) == "FROM" else 1)
        if where_idx == -1:
            findings.append(
                make_finding(
                    "DELETE_WITHOUT_WHERE", "critical",
                    "DELETE without WHERE%s — removes every row in the table."
                    % ((" on " + name) if name else ""),
                    stmt, tokens, name,
                )
            )
        elif tautological_where(tokens, where_idx):
            findings.append(
                make_finding(
                    "TAUTOLOGICAL_WHERE", "high",
                    "DELETE with an always-true WHERE clause (1=1 / TRUE) — removes every row"
                    "%s." % ((" in " + name) if name else ""),
                    stmt, tokens, name,
                )
            )
        return

    if w0 == "UPDATE":
        where_idx = has_top_level_word(tokens, "WHERE")
        name = read_name(tokens, 1)
        if where_idx == -1:
            findings.append(
                make_finding(
                    "UPDATE_WITHOUT_WHERE", "critical",
                    "UPDATE without WHERE%s — rewrites every row in the table."
                    % ((" on " + name) if name else ""),
                    stmt, tokens, name,
                )
            )
        elif tautological_where(tokens, where_idx):
            findings.append(
                make_finding(
                    "TAUTOLOGICAL_WHERE", "high",
                    "UPDATE with an always-true WHERE clause (1=1 / TRUE) — rewrites every row"
                    "%s." % ((" in " + name) if name else ""),
                    stmt, tokens, name,
                )
            )
        return


# ---------------------------------------------------------------------------
# File analysis
# ---------------------------------------------------------------------------


class GuardError(Exception):
    """Fatal input error (exit code 2)."""


def collect_files(paths):
    files = []
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            raise GuardError("file not found: %s" % raw)
        if p.is_dir():
            found = sorted(str(x) for x in p.rglob("*.sql") if x.is_file())
            if not found:
                raise GuardError("no .sql files found in directory: %s" % raw)
            files.extend(found)
        else:
            files.append(str(p))
    # dedupe, keep order
    seen = set()
    out = []
    for f in files:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def analyze_file(path, dialect, assume_transaction, findings):
    try:
        source = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise GuardError("cannot read %s: %s" % (path, exc))
    statements = scan_statements(source, dialect)

    in_tx = bool(assume_transaction)
    for st in statements:
        tokens = st["tokens"]
        w0 = word_at(tokens, 0)
        words = words_of(tokens)

        if w0 == "BEGIN" or (w0 == "START" and has_word(words, "TRANSACTION")):
            in_tx = True
            continue
        if w0 in ("COMMIT", "ROLLBACK"):
            in_tx = False
            continue
        if w0 == "END" and len(tokens) == 1:
            in_tx = False
            continue

        stmt = {
            "file": path,
            "line": st["line"],
            "dialect": dialect,
            "in_transaction": in_tx,
        }
        analyze_statement(tokens, stmt, findings)
    return len(statements)


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def count_severities(findings):
    counts = {s: 0 for s in SEVERITIES}
    for f in findings:
        counts[f["severity"]] += 1
    counts["total"] = len(findings)
    return counts


def failed(counts, fail_on):
    threshold = SEVERITY_RANK[fail_on]
    if threshold == 0:
        return False
    for sev in SEVERITIES:
        if SEVERITY_RANK[sev] >= threshold and counts[sev] > 0:
            return True
    return False


def render_text(findings, counts, file_stats, dialect, fail_on, passed):
    lines = []
    lines.append(
        "SQL Migration Guard — %d file(s), %d statement(s), dialect: %s"
        % (len(file_stats), sum(fs["statements"] for fs in file_stats), dialect)
    )
    lines.append("")
    if findings:
        lines.append("MIGRATION FINDINGS (%d)" % len(findings))
        lines.append("")
        for f in findings:
            loc = "%s:%d" % (f["file"], f["line"])
            extra = (" table=%s" % f["table"]) if f.get("table") else ""
            lines.append(
                "[%s] %-34s %s%s" % (f["severity"], f["code"], loc, extra)
            )
            lines.append("  statement: %s" % f["statement"])
            lines.append("  risk: %s" % f["message"])
            lines.append("  fix: %s" % f["suggestion"])
            lines.append("")
    else:
        lines.append("No dangerous migration patterns found.")
        lines.append("")
    result = "PASS" if passed else "FAIL"
    lines.append(
        "sql-migration-guard: %d critical, %d high, %d medium, %d low — result: %s (fail-on: %s)"
        % (
            counts["critical"],
            counts["high"],
            counts["medium"],
            counts["low"],
            result,
            fail_on,
        )
    )
    return "\n".join(lines) + "\n"


def md_escape(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_markdown(findings, counts, file_stats, dialect, fail_on, passed):
    result = "PASS" if passed else "FAIL"
    lines = []
    lines.append("# SQL Migration Guard Report")
    lines.append("")
    lines.append(
        "**Result:** %s (fail-on: %s) — %d critical, %d high, %d medium, %d low"
        % (
            result,
            fail_on,
            counts["critical"],
            counts["high"],
            counts["medium"],
            counts["low"],
        )
    )
    lines.append("")
    lines.append(
        "**Dialect:** %s · %d file(s), %d statement(s)"
        % (dialect, len(file_stats), sum(fs["statements"] for fs in file_stats))
    )
    lines.append("")
    lines.append("## Findings (%d)" % len(findings))
    lines.append("")
    if findings:
        lines.append("| Severity | Code | Location | Table | Risk | Safe alternative |")
        lines.append("|---|---|---|---|---|---|")
        for f in findings:
            lines.append(
                "| %s | `%s` | `%s:%d` | %s | %s | %s |"
                % (
                    f["severity"],
                    f["code"],
                    md_escape(f["file"]),
                    f["line"],
                    ("`%s`" % md_escape(f["table"])) if f.get("table") else "—",
                    md_escape(f["message"]),
                    md_escape(f["suggestion"]),
                )
            )
    else:
        lines.append("No dangerous migration patterns found.")
    lines.append("")
    return "\n".join(lines)


def render_json(findings, counts, file_stats, dialect, fail_on, passed):
    payload = {
        "ok": passed,
        "version": VERSION,
        "dialect": dialect,
        "fail_on": fail_on,
        "files": file_stats,
        "counts": counts,
        "findings": findings,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="sql_migration_guard.py",
        description="Static risk analyzer for SQL migrations (zero dependencies).",
    )
    p.add_argument("paths", nargs="+", help="SQL migration file(s) or directories")
    p.add_argument(
        "--dialect",
        choices=DIALECTS,
        default="postgres",
        help="SQL dialect for suggestions/rules (default: postgres)",
    )
    p.add_argument(
        "--format",
        choices=("text", "json", "markdown"),
        default="text",
        help="output format (default: text)",
    )
    p.add_argument(
        "--ci",
        action="store_true",
        help="exit 1 when a finding at or above --fail-on is found",
    )
    p.add_argument(
        "--fail-on",
        choices=("critical", "high", "medium", "low", "none"),
        default="high",
        help="lowest severity that fails --ci (default: high)",
    )
    p.add_argument(
        "--ignore",
        action="append",
        default=[],
        metavar="CODES",
        help="comma-separated rule codes to suppress (repeatable)",
    )
    p.add_argument(
        "--assume-transaction",
        action="store_true",
        help="treat every statement as running inside a transaction (flags CONCURRENTLY)",
    )
    p.add_argument("--version", action="version", version="sql-migration-guard " + VERSION)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    ignored = set()
    for item in args.ignore:
        for code in item.split(","):
            code = code.strip().upper()
            if code:
                ignored.add(code)

    try:
        files = collect_files(args.paths)
        findings = []
        file_stats = []
        for path in files:
            n = analyze_file(path, args.dialect, args.assume_transaction, findings)
            file_stats.append({"path": path, "statements": n})
    except GuardError as exc:
        sys.stderr.write("sql-migration-guard: error: %s\n" % exc)
        if args.format == "json":
            sys.stdout.write(
                json.dumps({"ok": False, "version": VERSION, "error": str(exc)}, ensure_ascii=False)
                + "\n"
            )
        return 2

    findings = [f for f in findings if f["code"] not in ignored]
    findings.sort(
        key=lambda f: (f["file"], f["line"], -SEVERITY_RANK[f["severity"]], f["code"])
    )

    counts = count_severities(findings)
    failed_flag = failed(counts, args.fail_on)
    passed = not failed_flag

    if args.format == "json":
        out = render_json(findings, counts, file_stats, args.dialect, args.fail_on, passed)
    elif args.format == "markdown":
        out = render_markdown(findings, counts, file_stats, args.dialect, args.fail_on, passed)
    else:
        out = render_text(findings, counts, file_stats, args.dialect, args.fail_on, passed)
    sys.stdout.write(out)

    if args.ci and failed_flag:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
