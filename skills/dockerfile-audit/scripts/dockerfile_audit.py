#!/usr/bin/env python3
"""dockerfile_audit.py — static security, reproducibility, cache and size auditor for Dockerfiles.

Parses a Dockerfile (multi-stage aware) and reports issues by severity with
safe fixes and CI-friendly exit codes. Zero third-party dependencies.

Usage:
    python3 dockerfile_audit.py [Dockerfile|dir ...] [--format text|json|markdown]
        [--ci] [--fail-on critical|high|medium|low|none] [--ignore CODE1,CODE2]

Exit codes:
    0  no finding at or above --fail-on (or --ci not given)
    1  --ci given and at least one finding at or above --fail-on
    2  usage / input / decoding error
"""

import argparse
import json
import re
import shlex
import sys
from pathlib import Path

VERSION = "1.0.0"

SEVERITIES = ("critical", "high", "medium", "low")
SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "none": 0}

DOCKERFILE_NAME_RE = re.compile(r"^(?:dockerfile(?:\..+)?|.+\.dockerfile)$", re.IGNORECASE)
SKIP_DIRS = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__"})

# ---------------------------------------------------------------------------
# Rule patterns
# ---------------------------------------------------------------------------

SECRET_KEY_RE = re.compile(
    r"(?:^|[_-])("
    r"password|passwd|pass|secret|token|api[_-]?key|apikey|"
    r"access[_-]?key|private[_-]?key|secret[_-]?key|"
    r"credential|credentials|client[_-]?secret|auth"
    r")(?:$|[_-])",
    re.IGNORECASE,
)

SECRET_VALUE_RE = re.compile(
    r"(?:://[^/\s:@]+:[^/\s@]+@)"
    r"|(?:AKIA[0-9A-Z]{16})"
    r"|(?:\bgh[pousr]_[A-Za-z0-9]{20,})"
    r"|(?:\bgithub_pat_[A-Za-z0-9_]{20,})"
    r"|(?:\bsk-[A-Za-z0-9_-]{20,})"
    r"|(?:\bxox[baprs]-[A-Za-z0-9-]{10,})"
    r"|(?:-----BEGIN [A-Z ]*PRIVATE KEY-----)"
    r"|(?:\bAIza[0-9A-Za-z_-]{35}\b)"
)

ENV_TEMPLATE_NAMES = frozenset(
    {".env.example", ".env.sample", ".env.template", ".env.dist", ".env.defaults"}
)

SECRET_FILE_RE = re.compile(
    r"(?i)(?:^|/)(?:"
    r"\.env(?:\.[^/]*)?\*?"
    r"|.+\.(?:pem|key|p12|pfx|jks|keystore|kdbx)"
    r"|id_(?:rsa|dsa|ecdsa|ed25519)"
    r"|\.npmrc|\.netrc|\.pypirc|\.git-credentials"
    r"|credentials(?:\.json)?"
    r"|secrets?(?:\.[^/]+)?"
    r"|service[-_]?account[^/]*\.json"
    r")$"
)

# curl ... | sh / wget ... | bash / curl ... | sudo -E bash
CURL_PIPE_RE = re.compile(
    r"(?i)\b(?:curl|wget)\b[^|;\n]*\|\s*"
    r"(?:sudo\s+)?"
    r"(?:(?:-\S+|env|/usr/bin/env|/bin/env)\s+)*"
    r"(?:[A-Za-z0-9_./-]*/)?"
    r"(?:ba|z|da|k|mk|fi)?sh\b"
)
# sh <(curl ...) / sh -c "$(curl ...)"
CURL_SUBST_RE = re.compile(
    r"(?i)\b(?:ba|z|da|k|mk|fi)?sh\b[^\n]*(?:<\(\s*|\$\(\s*)(?:curl|wget)\b"
)

RUN_CD_RE = re.compile(r"(?:^|[(&]\s*|&&\s*|\|\|\s*|[;|]\s*)cd\s+[^\s;&|)]+")

APT_UPDATE_RE = re.compile(r"(?i)\bapt(?:-get)?\b[^&;|\n]*\bupdate\b")
APT_INSTALL_RE = re.compile(r"(?i)\bapt(?:-get)?\b[^&;|\n]*\binstall\b")
APT_UPGRADE_RE = re.compile(
    r"(?i)\bapt(?:-get)?\b[^&;|\n]*\b(?:upgrade|dist-upgrade|full-upgrade)\b"
)
APT_CLEAN_RE = re.compile(r"(?i)\brm\s+(?:-[A-Za-z]+\s+)*['\"]?/var/lib/apt/lists")

APK_ADD_RE = re.compile(r"(?i)\bapk\b[^&;|\n]*\badd\b")
PIP_INSTALL_RE = re.compile(
    r"(?i)\b(?:pip3?(?:\.\d+)?|python3?(?:\.\d+)?\s+-m\s+pip)\s+install\b"
)
NPM_INSTALL_RE = re.compile(r"(?:^|\s|\()npm\s+(?:install|i)\b")
NPM_GLOBAL_RE = re.compile(r"(?:^|\s)(?:-g|--global)(?:\s|$)")

DEP_INSTALL_RE = re.compile(
    r"(?i)\b(?:npm\s+(?:ci|install|i)|yarn\s+(?:install|add)|pnpm\s+(?:install|i)|"
    r"pip3?(?:\.\d+)?\s+install|python3?(?:\.\d+)?\s+-m\s+pip\s+install|"
    r"poetry\s+install|bundle\s+install|go\s+mod\s+download|composer\s+install|"
    r"apt(?:-get)?\s+install|apk\s+add)\b"
)

REMOTE_URL_RE = re.compile(r"(?i)^(?:https?|ftp)://|^git@|^github\.com/")
ARCHIVE_RE = re.compile(
    r"(?i)\.(?:tar|tar\.gz|tgz|tar\.bz2|tbz2|tar\.xz|txz|tar\.zst|tar\.lz4)$"
)

HEREDOC_RE = re.compile(r"<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
ENV_KV_RE = re.compile(
    r"""([A-Za-z_][A-Za-z0-9_.-]*)\s*=\s*("(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[^\s]*)"""
)


class AuditError(Exception):
    """Fatal input error (exit code 2)."""


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def strip_quotes(value):
    v = value.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
        return v[1:-1]
    return v


def unquote_value(value):
    return strip_quotes(value)


def split_flags(rest):
    """Pull leading --flag / --flag=value tokens off an instruction body."""
    flags = {}
    s = rest.lstrip()
    while s.startswith("--"):
        m = re.match(r"(--\S+)(?:\s+|$)", s)
        if not m:
            break
        token = m.group(1)
        s = s[m.end():]
        name, sep, val = token[2:].partition("=")
        flags[name.lower()] = val if sep else True
    return flags, s


def parse_instructions(text):
    """Join line continuations and heredocs into logical Dockerfile instructions."""
    raw_lines = text.splitlines()
    escape = "\\"

    # Parser directives (# escape=`, # syntax=...) appear before the first instruction.
    for raw in raw_lines:
        stripped = raw.strip()
        if not stripped.startswith("#"):
            break
        m = re.match(r"#\s*escape\s*=\s*(\S)\s*$", stripped, re.IGNORECASE)
        if m and m.group(1) in ("\\", "`"):
            escape = m.group(1)

    instructions = []
    n = len(raw_lines)
    i = 0
    while i < n:
        line = raw_lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        start_line = i + 1
        buf = ""
        cur = line
        while True:
            r = cur.rstrip(" \t\r")
            trailing = len(r) - len(r.rstrip(escape))
            if trailing % 2 == 1:
                buf += r[:-1]
                i += 1
                # Comment lines inside a continuation are ignored by Docker.
                while i < n and raw_lines[i].lstrip().startswith("#"):
                    i += 1
                if i >= n:
                    break
                cur = raw_lines[i]
                continue
            buf += cur.rstrip("\r")
            i += 1
            break

        # BuildKit heredocs: consume body lines up to each delimiter.
        delims = [(m.group(1) == "-", m.group(3)) for m in HEREDOC_RE.finditer(buf)]
        body_parts = []
        for strip_tabs, delim in delims:
            body_lines = []
            while i < n:
                t = raw_lines[i]
                check = t.lstrip("\t") if strip_tabs else t
                i += 1
                if check.strip() == delim:
                    break
                body_lines.append(t)
            body_parts.append("\n".join(body_lines))
        if body_parts:
            buf = buf + "\n" + "\n".join(body_parts)

        m = re.match(r"\s*([A-Za-z]+)(?:\s+(.*))?$", buf, re.DOTALL)
        if not m:
            continue
        keyword = m.group(1).upper()
        args = (m.group(2) or "").strip()
        instructions.append({"line": start_line, "keyword": keyword, "args": args, "raw": buf})
    return instructions


def parse_paths(rest):
    """Parse COPY/ADD path arguments (JSON array or shell words)."""
    s = rest.strip()
    if s.startswith("["):
        first = s.split("\n", 1)[0] if "\n" in s else s
        try:
            val = json.loads(first)
            if isinstance(val, list) and all(isinstance(x, str) for x in val):
                return val
        except ValueError:
            pass
    if "\n" in s:
        s = s.split("\n", 1)[0]
    try:
        return shlex.split(s)
    except ValueError:
        return s.split()


def parse_env_pairs(rest):
    """Parse ENV into (key, value) pairs for both key=value and legacy key value forms."""
    pairs = []
    first = rest.split(None, 1)
    if not first:
        return pairs
    if "=" in first[0]:
        for m in ENV_KV_RE.finditer(rest):
            pairs.append((m.group(1), unquote_value(m.group(2))))
    else:
        if len(first) == 2:
            pairs.append((first[0], unquote_value(first[1].strip())))
        else:
            pairs.append((first[0], ""))
    return pairs


def parse_arg(rest):
    s = rest.strip()
    if "=" in s:
        name, _, default = s.partition("=")
        return name.strip(), unquote_value(default.strip())
    token = s.split()[0] if s.split() else ""
    return token, None


def is_exec_form(rest):
    s = rest.strip()
    if not s.startswith("["):
        return False
    try:
        val = json.loads(s)
    except ValueError:
        return False
    return isinstance(val, list) and len(val) > 0 and all(isinstance(x, str) for x in val)


def is_dot_source(src):
    s = strip_quotes(src).strip()
    return s in (".", "./", "./.", ".//", "*", "./*", "./**")


def key_looks_secret(key):
    k = key.strip()
    if not k:
        return False
    up = k.upper()
    # Docker secrets convention: DB_PASSWORD_FILE=/run/secrets/db_password
    if up.endswith("_FILE"):
        return False
    if up in ("PWD", "OLDPWD"):
        return False
    return bool(SECRET_KEY_RE.search(k))


def value_looks_secret(value):
    v = strip_quotes(value)
    if not v or v == "$":
        return False
    return bool(SECRET_VALUE_RE.search(v))


def user_is_root(value):
    v = strip_quotes(value)
    if not v:
        return False
    first = re.split(r"[:\s]", v, maxsplit=1)[0].strip().lower()
    return first in ("root", "0")


def stage_label(stage):
    if stage is None:
        return "-"
    return stage["name"] or ("stage%d" % stage["index"])


def npm_install_without_ci(cmd):
    for seg in re.split(r"&&|\|\||[;|\n]", cmd):
        seg = seg.strip()
        if not NPM_INSTALL_RE.search(seg):
            continue
        if NPM_GLOBAL_RE.search(seg):
            continue
        return True
    return False


def dockerignore_excludes_env(text):
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        if ".env" in line:
            return True
    return False


# ---------------------------------------------------------------------------
# Rule checks
# ---------------------------------------------------------------------------


def add(findings, severity, code, message, file, line, stage, instruction, suggestion):
    findings.append(
        {
            "severity": severity,
            "code": code,
            "message": message,
            "file": file,
            "line": line,
            "stage": stage,
            "instruction": instruction,
            "suggestion": suggestion,
        }
    )


def check_base_image(stage, path, findings):
    image = stage["base"]
    line = stage["from_line"]
    label = stage_label(stage)
    if image.lower() == "scratch" or stage.get("base_is_stage"):
        return
    if "$" in image or "@" in image:
        # Dynamic ARG-based image or digest-pinned image: nothing static to flag.
        return
    last = image.rsplit("/", 1)[-1]
    tag = None
    if ":" in last:
        tag = last.rsplit(":", 1)[1]
    if tag is None or tag == "":
        add(
            findings,
            "medium",
            "BASE_IMAGE_UNPINNED",
            "Base image %s has no tag or digest - it resolves to :latest and breaks reproducible builds." % image,
            str(path),
            line,
            label,
            "FROM",
            "Pin an explicit version tag and preferably a digest: FROM <image>:<version>@sha256:<digest>.",
        )
    elif tag.lower() == "latest":
        add(
            findings,
            "high",
            "BASE_IMAGE_LATEST",
            "Base image %s uses the mutable :latest tag - builds are not reproducible." % image,
            str(path),
            line,
            label,
            "FROM",
            "Pin an explicit version tag and preferably a digest: FROM <image>:<version>@sha256:<digest>.",
        )


def check_env(ins, path, stage, findings):
    for key, value in parse_env_pairs(ins["args"]):
        v = value.strip()
        if not v:
            continue
        if key_looks_secret(key) or value_looks_secret(v):
            add(
                findings,
                "critical",
                "SECRET_IN_ENV",
                "ENV %s embeds a secret-like value - it is persisted in image config and layer history." % key,
                str(path),
                ins["line"],
                stage_label(stage),
                "ENV",
                "Remove the literal value. Inject secrets at runtime, or use BuildKit RUN --mount=type=secret,id=...,dst=/run/secrets/... instead of ENV.",
            )


def check_arg(ins, path, stage, findings):
    name, default = parse_arg(ins["args"])
    if default is None:
        return
    v = default.strip()
    if not v:
        return
    if key_looks_secret(name) or value_looks_secret(v):
        add(
            findings,
            "high",
            "SECRET_IN_ARG",
            "ARG %s provides a secret-like default - build-arg values and defaults are recorded in image history/metadata." % (name or "<arg>"),
            str(path),
            ins["line"],
            stage_label(stage),
            "ARG",
            "Drop the default value and pass secrets via BuildKit RUN --mount=type=secret or runtime injection; never bake tokens into ARG defaults.",
        )


def check_secret_sources(kw, srcs, ins, path, stage, findings):
    hits = []
    for src in srcs:
        cleaned = src.replace("\\", "/").strip()
        if not cleaned or is_dot_source(cleaned) or cleaned.startswith("<<"):
            continue
        trimmed = cleaned.rstrip("/")
        base = trimmed.rsplit("/", 1)[-1].lower()
        if base in ENV_TEMPLATE_NAMES:
            continue
        if SECRET_FILE_RE.search(trimmed):
            hits.append(src)
    if hits:
        add(
            findings,
            "high",
            "SECRET_FILE_COPY",
            "%s includes sensitive file(s): %s - secrets become part of the image layer." % (kw, ", ".join(hits)),
            str(path),
            ins["line"],
            stage_label(stage),
            kw,
            "Exclude the path in .dockerignore and mount the secret at runtime (or use RUN --mount=type=secret) instead of copying it into the image.",
        )


def check_copy(ins, path, stage, findings):
    _, rest = split_flags(ins["args"])
    paths = parse_paths(rest)
    if len(paths) < 2:
        return False
    srcs = paths[:-1]
    check_secret_sources("COPY", srcs, ins, path, stage, findings)
    return any(is_dot_source(s) for s in srcs)


def check_add(ins, path, stage, findings):
    flags, rest = split_flags(ins["args"])
    paths = parse_paths(rest)
    if len(paths) < 2:
        return
    srcs = paths[:-1]
    check_secret_sources("ADD", srcs, ins, path, stage, findings)

    remote = [s for s in srcs if REMOTE_URL_RE.match(s)]
    if remote:
        if "checksum" not in flags:
            add(
                findings,
                "medium",
                "ADD_REMOTE_URL",
                "ADD downloads a remote URL (%s) without integrity verification." % remote[0],
                str(path),
                ins["line"],
                stage_label(stage),
                "ADD",
                "Prefer RUN curl -fsSLo file <url> && echo \"<sha256>  file\" | sha256sum -c - && tar -xzf file, or pass ADD --checksum=sha256:<hash>.",
            )
        return

    if any(s.startswith("<<") or "$" in s or ARCHIVE_RE.search(s) for s in srcs):
        return
    add(
        findings,
        "low",
        "ADD_UNNECESSARY",
        "ADD is used for local files that COPY can handle - ADD has implicit remote-URL and tar-extraction magic.",
        str(path),
        ins["line"],
        stage_label(stage),
        "ADD",
        "Use COPY for local files unless you specifically need ADD's local tar auto-extraction.",
    )


def check_run(ins, path, stage, findings):
    _, cmd = split_flags(ins["args"])
    line = ins["line"]
    label = stage_label(stage)
    fp = str(path)

    if CURL_PIPE_RE.search(cmd) or CURL_SUBST_RE.search(cmd):
        add(
            findings,
            "critical",
            "CURL_PIPE_SHELL",
            "Piping curl/wget output straight into a shell executes unverified remote code during the build.",
            fp,
            line,
            label,
            "RUN",
            "Download to a file, verify a pinned checksum/signature, then execute; or install from a package manager, or COPY --from a multi-stage build instead.",
        )

    if RUN_CD_RE.search(cmd):
        add(
            findings,
            "low",
            "RUN_CD_INSTEAD_OF_WORKDIR",
            "RUN uses cd - each RUN starts in the previous WORKDIR, so the directory change does not persist.",
            fp,
            line,
            label,
            "RUN",
            "Use WORKDIR <path> instead of cd inside RUN.",
        )

    has_update = bool(APT_UPDATE_RE.search(cmd))
    has_install = bool(APT_INSTALL_RE.search(cmd))
    has_upgrade = bool(APT_UPGRADE_RE.search(cmd))
    if has_update and not has_install and not has_upgrade:
        add(
            findings,
            "medium",
            "APT_UPDATE_SEPARATE",
            "apt-get update runs in a RUN without apt-get install - cached layers make package lists stale.",
            fp,
            line,
            label,
            "RUN",
            "Combine in one RUN: RUN apt-get update && apt-get install -y --no-install-recommends <pkgs> && rm -rf /var/lib/apt/lists/*.",
        )
    if has_install:
        if not has_update:
            add(
                findings,
                "medium",
                "APT_INSTALL_WITHOUT_UPDATE",
                "apt-get install runs without apt-get update in the same RUN - the package index may be missing or stale.",
                fp,
                line,
                label,
                "RUN",
                "Start the same RUN with apt-get update: RUN apt-get update && apt-get install -y --no-install-recommends <pkgs> && rm -rf /var/lib/apt/lists/*.",
            )
        if "--no-install-recommends" not in cmd:
            add(
                findings,
                "low",
                "APT_NO_INSTALL_RECOMMENDS",
                "apt-get install without --no-install-recommends pulls extra unused packages.",
                fp,
                line,
                label,
                "RUN",
                "Add --no-install-recommends (and -y for non-interactive builds).",
            )
        if not APT_CLEAN_RE.search(cmd):
            add(
                findings,
                "medium",
                "APT_LISTS_NOT_CLEANED",
                "apt-get install leaves /var/lib/apt/lists/* in the layer, bloating the image.",
                fp,
                line,
                label,
                "RUN",
                "Append && rm -rf /var/lib/apt/lists/* to the same RUN that runs apt-get install.",
            )

    if APK_ADD_RE.search(cmd) and "--no-cache" not in cmd:
        add(
            findings,
            "medium",
            "APK_NO_CACHE",
            "apk add without --no-cache leaves the APK index in the image layer.",
            fp,
            line,
            label,
            "RUN",
            "Use apk add --no-cache <pkgs>.",
        )

    if PIP_INSTALL_RE.search(cmd) and "--no-cache-dir" not in cmd:
        add(
            findings,
            "low",
            "PIP_NO_CACHE_DIR",
            "pip install without --no-cache-dir leaves the wheel cache in the image.",
            fp,
            line,
            label,
            "RUN",
            "Use pip install --no-cache-dir ... (or pass PIP_NO_CACHE_DIR=1 for this RUN only).",
        )

    if npm_install_without_ci(cmd):
        add(
            findings,
            "medium",
            "NPM_INSTALL_NOT_CI",
            "npm install in the Dockerfile is not deterministic and ignores package-lock.json guarantees.",
            fp,
            line,
            label,
            "RUN",
            "Copy package*.json first and run npm ci (npm ci --omit=dev for runtime stages) for reproducible installs.",
        )


def check_copy_before_deps(stage, path, findings):
    ins_list = stage["instructions"]
    for idx, ins in enumerate(ins_list):
        if ins["keyword"] != "COPY" or not ins.get("_copy_dot"):
            continue
        for later in ins_list[idx + 1:]:
            if later["keyword"] != "RUN":
                continue
            _, cmd = split_flags(later["args"])
            if DEP_INSTALL_RE.search(cmd):
                add(
                    findings,
                    "medium",
                    "COPY_BEFORE_DEPS",
                    "COPY of the whole build context happens before dependency installation - every source change invalidates the dependency cache layer.",
                    str(path),
                    ins["line"],
                    stage_label(stage),
                    "COPY",
                    "Copy only the dependency manifest(s) first (e.g. COPY package*.json ./), run the install, then COPY the rest of the source.",
                )
                break


def chain_stages(final_stage, stages):
    by_name = {s["name"].lower(): s for s in stages if s["name"]}
    chain = [final_stage]
    cur = final_stage
    seen = {cur["index"]}
    while cur.get("base_is_stage") and cur["base"].lower() in by_name:
        parent = by_name[cur["base"].lower()]
        if parent["index"] in seen:
            break
        seen.add(parent["index"])
        chain.append(parent)
        cur = parent
    return chain


def effective_instruction(chain, keyword):
    for stage in chain:
        found = None
        for ins in stage["instructions"]:
            if ins["keyword"] == keyword:
                found = ins
        if found is not None:
            return found, stage
    return None, None


def check_final_config(chain, final_stage, path, findings):
    fp = str(path)
    label = stage_label(final_stage)

    user_ins, user_stage = effective_instruction(chain, "USER")
    if user_ins is None:
        add(
            findings,
            "high",
            "USER_MISSING",
            "Final stage sets no USER - the container runs as root (uid 0).",
            fp,
            final_stage["from_line"],
            label,
            "FROM",
            "Create a dedicated user (adduser/addgroup or useradd) and switch with USER <name> or USER 10001:10001 before the final CMD/ENTRYPOINT.",
        )
    elif user_is_root(user_ins["args"]):
        add(
            findings,
            "high",
            "USER_ROOT",
            "Final stage sets USER %s - the container runs as root (uid 0)." % user_ins["args"].strip(),
            fp,
            user_ins["line"],
            stage_label(user_stage),
            "USER",
            "Use a non-root user (e.g. USER 10001:10001 or USER app) in the final stage.",
        )

    hc_ins, _ = effective_instruction(chain, "HEALTHCHECK")
    if hc_ins is None or hc_ins["args"].strip().upper().startswith("NONE"):
        add(
            findings,
            "low",
            "HEALTHCHECK_MISSING",
            "Final stage defines no HEALTHCHECK - orchestrators cannot detect an unhealthy container.",
            fp,
            final_stage["from_line"],
            label,
            "FROM",
            "Add HEALTHCHECK --interval=30s --timeout=5s CMD <probe> (e.g. curl -f http://localhost:PORT/health || exit 1).",
        )

    cmd_ins, cmd_stage = effective_instruction(chain, "CMD")
    if cmd_ins is not None and not is_exec_form(cmd_ins["args"]):
        add(
            findings,
            "medium",
            "SHELL_FORM_CMD",
            "CMD uses shell form - it runs via /bin/sh -c, so the process may not receive SIGTERM as PID 1.",
            fp,
            cmd_ins["line"],
            stage_label(cmd_stage),
            "CMD",
            'Use exec (JSON array) form: CMD ["executable", "arg1", "arg2"].',
        )

    ep_ins, ep_stage = effective_instruction(chain, "ENTRYPOINT")
    if ep_ins is not None and not is_exec_form(ep_ins["args"]):
        add(
            findings,
            "medium",
            "SHELL_FORM_ENTRYPOINT",
            "ENTRYPOINT uses shell form - it runs via /bin/sh -c, so the process may not receive SIGTERM as PID 1.",
            fp,
            ep_ins["line"],
            stage_label(ep_stage),
            "ENTRYPOINT",
            'Use exec (JSON array) form: ENTRYPOINT ["executable", "arg1"].',
        )


# ---------------------------------------------------------------------------
# File collection and analysis
# ---------------------------------------------------------------------------


def read_text_file(path):
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise AuditError("cannot read %s: %s" % (path, exc))
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AuditError("cannot decode %s as UTF-8: %s" % (path, exc))


def collect_files(inputs):
    files = []
    seen = set()
    for raw in inputs:
        p = Path(raw)
        if not p.exists():
            raise AuditError("path not found: %s" % raw)
        if p.is_file():
            rp = str(p)
            if rp not in seen:
                seen.add(rp)
                files.append(p)
            continue
        if p.is_dir():
            found_any = False
            for child in sorted(p.rglob("*")):
                if not child.is_file():
                    continue
                rel_parts = child.relative_to(p).parts
                if any(part in SKIP_DIRS for part in rel_parts[:-1]):
                    continue
                if DOCKERFILE_NAME_RE.match(child.name):
                    found_any = True
                    rp = str(child)
                    if rp not in seen:
                        seen.add(rp)
                        files.append(child)
            if not found_any:
                raise AuditError("no Dockerfile found in directory: %s" % raw)
            continue
        raise AuditError("not a regular file or directory: %s" % raw)
    if not files:
        raise AuditError("no Dockerfile inputs found")
    return sorted(files, key=lambda x: str(x))


def analyze_file(path, findings, file_stats):
    text = read_text_file(path)
    instructions = parse_instructions(text)

    stages = []
    stage_names = {}
    current = None
    for ins in instructions:
        kw = ins["keyword"]
        if kw == "FROM":
            _, rest = split_flags(ins["args"])
            tokens = rest.split()
            if not tokens:
                raise AuditError("%s:%d: FROM instruction has no image" % (path, ins["line"]))
            image = tokens[0]
            name = None
            if len(tokens) >= 3 and tokens[1].lower() == "as":
                name = tokens[2]
            stage = {
                "index": len(stages) + 1,
                "name": name,
                "base": image,
                "base_is_stage": image.lower() in stage_names,
                "from_line": ins["line"],
                "instructions": [],
                "from_ins": ins,
            }
            ins["stage"] = stage
            stages.append(stage)
            if name:
                stage_names[name.lower()] = stage
            current = stage
        else:
            ins["stage"] = current
            if current is not None:
                current["instructions"].append(ins)

    if not stages:
        raise AuditError("%s: no FROM instruction found" % path)

    for stage in stages:
        check_base_image(stage, path, findings)

    for ins in instructions:
        st = ins.get("stage")
        kw = ins["keyword"]
        if kw == "MAINTAINER":
            add(
                findings,
                "low",
                "MAINTAINER_DEPRECATED",
                "MAINTAINER is deprecated.",
                str(path),
                ins["line"],
                stage_label(st),
                "MAINTAINER",
                'Replace with LABEL org.opencontainers.image.authors="Name <email>".',
            )
        elif kw == "ARG":
            check_arg(ins, path, st, findings)
        elif kw == "ENV":
            check_env(ins, path, st, findings)
        elif kw == "RUN" and st is not None:
            check_run(ins, path, st, findings)
        elif kw == "COPY" and st is not None:
            ins["_copy_dot"] = check_copy(ins, path, st, findings)
        elif kw == "ADD" and st is not None:
            check_add(ins, path, st, findings)

    for stage in stages:
        check_copy_before_deps(stage, path, findings)

    dot_copies = [ins for ins in instructions if ins.get("_copy_dot")]
    dockerignore_state = "not-needed"
    if dot_copies:
        di_path = path.parent / ".dockerignore"
        if di_path.is_file():
            dockerignore_state = "found"
            try:
                di_text = di_path.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                di_text = ""
            if not dockerignore_excludes_env(di_text):
                add(
                    findings,
                    "low",
                    "DOCKERIGNORE_ENV_NOT_EXCLUDED",
                    "A .dockerignore exists but does not exclude .env files while COPY . is used.",
                    str(path),
                    dot_copies[0]["line"],
                    stage_label(dot_copies[0].get("stage")),
                    "COPY",
                    "Add .env and .env.* (except .env.example) patterns to .dockerignore.",
                )
        else:
            dockerignore_state = "missing"
            add(
                findings,
                "low",
                "DOCKERIGNORE_MISSING",
                "COPY . is used but no .dockerignore exists next to the Dockerfile - the build context includes .git, .env, node_modules, etc.",
                str(path),
                dot_copies[0]["line"],
                stage_label(dot_copies[0].get("stage")),
                "COPY",
                "Add a .dockerignore excluding .git, .env*, node_modules, secrets (*.pem, *.key) and build artifacts.",
            )

    final_stage = stages[-1]
    chain = chain_stages(final_stage, stages)
    check_final_config(chain, final_stage, path, findings)

    file_stats.append(
        {
            "path": str(path),
            "final_stage": stage_label(final_stage),
            "dockerignore": dockerignore_state,
            "stages": [
                {
                    "index": s["index"],
                    "name": s["name"],
                    "base": s["base"],
                    "final": idx == len(stages) - 1,
                    "from_line": s["from_line"],
                }
                for idx, s in enumerate(stages)
            ],
        }
    )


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


def render_text(findings, counts, file_stats, fail_on, passed):
    lines = []
    stage_total = sum(len(fs["stages"]) for fs in file_stats)
    lines.append("Dockerfile Audit - %d file(s), %d stage(s)" % (len(file_stats), stage_total))
    for fs in file_stats:
        stage_desc = ", ".join(
            "%s(%s)" % (s["name"] or ("stage%d" % s["index"]), s["base"]) for s in fs["stages"]
        )
        lines.append("  %s  final=%s  stages: %s" % (fs["path"], fs["final_stage"], stage_desc))
    lines.append("")
    if findings:
        lines.append("FINDINGS (%d)" % len(findings))
        lines.append("")
        for f in findings:
            loc = "%s:%d" % (f["file"], f["line"])
            lines.append(
                "[%s] %-28s %s stage=%s instruction=%s"
                % (f["severity"], f["code"], loc, f["stage"], f["instruction"])
            )
            lines.append("  risk: %s" % f["message"])
            lines.append("  fix: %s" % f["suggestion"])
            lines.append("")
    else:
        lines.append("No Dockerfile issues found.")
        lines.append("")
    result = "PASS" if passed else "FAIL"
    lines.append(
        "dockerfile-audit: %d critical, %d high, %d medium, %d low - result: %s (fail-on: %s)"
        % (counts["critical"], counts["high"], counts["medium"], counts["low"], result, fail_on)
    )
    return "\n".join(lines) + "\n"


def md_escape(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_markdown(findings, counts, file_stats, fail_on, passed):
    result = "PASS" if passed else "FAIL"
    lines = []
    lines.append("# Dockerfile Audit Report")
    lines.append("")
    lines.append(
        "**Result:** %s (fail-on: %s) - %d critical, %d high, %d medium, %d low"
        % (result, fail_on, counts["critical"], counts["high"], counts["medium"], counts["low"])
    )
    lines.append("")
    lines.append("**Files:** %d" % len(file_stats))
    lines.append("")
    if file_stats:
        lines.append("| Dockerfile | Final stage | Stages | .dockerignore |")
        lines.append("|---|---|---|---|")
        for fs in file_stats:
            lines.append(
                "| `%s` | %s | %d | %s |"
                % (
                    md_escape(fs["path"]),
                    md_escape(fs["final_stage"]),
                    len(fs["stages"]),
                    fs["dockerignore"],
                )
            )
        lines.append("")
    lines.append("## Findings (%d)" % len(findings))
    lines.append("")
    if findings:
        lines.append("| Severity | Code | Location | Stage | Instruction | Risk | Fix |")
        lines.append("|---|---|---|---|---|---|---|")
        for f in findings:
            lines.append(
                "| %s | `%s` | `%s:%d` | %s | %s | %s | %s |"
                % (
                    f["severity"],
                    f["code"],
                    md_escape(f["file"]),
                    f["line"],
                    md_escape(f["stage"]),
                    md_escape(f["instruction"]),
                    md_escape(f["message"]),
                    md_escape(f["suggestion"]),
                )
            )
    else:
        lines.append("No Dockerfile issues found.")
    lines.append("")
    return "\n".join(lines)


def render_json(findings, counts, file_stats, fail_on, passed):
    payload = {
        "ok": passed,
        "version": VERSION,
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
        prog="dockerfile_audit.py",
        description="Static auditor for Dockerfile security, reproducibility, cache and size (zero dependencies).",
    )
    p.add_argument(
        "paths",
        nargs="*",
        help="Dockerfile path(s) or directories to scan recursively (Dockerfile, Dockerfile.*, *.dockerfile)",
    )
    p.add_argument("--format", choices=("text", "json", "markdown"), default="text", help="output format (default: text)")
    p.add_argument("--ci", action="store_true", help="exit 1 when a finding at or above --fail-on is found")
    p.add_argument(
        "--fail-on",
        choices=("critical", "high", "medium", "low", "none"),
        default="high",
        help="lowest severity that fails --ci (default: high)",
    )
    p.add_argument("--ignore", action="append", default=[], metavar="CODES", help="comma-separated rule codes to suppress (repeatable)")
    p.add_argument("--version", action="version", version="dockerfile-audit " + VERSION)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    def fatal(message):
        sys.stderr.write("dockerfile-audit: error: %s\n" % message)
        if args.format == "json":
            sys.stdout.write(
                json.dumps({"ok": False, "version": VERSION, "error": str(message)}, ensure_ascii=False) + "\n"
            )
        return 2

    if not args.paths:
        return fatal("no input provided - pass one or more Dockerfile paths or directories")

    ignored = set()
    for item in args.ignore:
        for code in item.split(","):
            code = code.strip().upper()
            if code:
                ignored.add(code)

    try:
        findings = []
        file_stats = []
        for path in collect_files(args.paths):
            analyze_file(path, findings, file_stats)
    except AuditError as exc:
        return fatal(str(exc))

    findings = [f for f in findings if f["code"].upper() not in ignored]
    findings.sort(
        key=lambda f: (
            f["file"],
            f["line"],
            -SEVERITY_RANK[f["severity"]],
            f["code"],
            f["stage"] or "",
            f["instruction"] or "",
        )
    )

    counts = count_severities(findings)
    failed_flag = failed(counts, args.fail_on)
    passed = not failed_flag

    if args.format == "json":
        out = render_json(findings, counts, file_stats, args.fail_on, passed)
    elif args.format == "markdown":
        out = render_markdown(findings, counts, file_stats, args.fail_on, passed)
    else:
        out = render_text(findings, counts, file_stats, args.fail_on, passed)
    sys.stdout.write(out)

    if args.ci and failed_flag:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
