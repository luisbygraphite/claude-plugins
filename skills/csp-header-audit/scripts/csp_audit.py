#!/usr/bin/env python3
"""csp_audit.py — static auditor for Content-Security-Policy and security HTTP headers.

Reads web project configuration files (_headers, vercel.json, netlify.toml,
next.config.*, nginx.conf/*.conf, *.html meta tags) or directly passed header /
CSP strings, then reports missing security headers and weak CSP directives by
severity, with safe alternatives and CI-friendly exit codes.

Usage:
    python3 csp_audit.py [_headers vercel.json ...] [--header "Name: Value"]
        [--csp "default-src 'self'; ..."] [--format text|json|markdown]
        [--ci] [--fail-on critical|high|medium|low|none] [--ignore CODE1,CODE2]

Exit codes:
    0  no finding at or above --fail-on (or --ci not given)
    1  --ci given and at least one finding at or above --fail-on
    2  usage / input / format / decoding error
"""

import argparse
import html as html_lib
import json
import re
import sys
from pathlib import Path

VERSION = "1.0.0"

SEVERITIES = ("critical", "high", "medium", "low")
SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "none": 0}

HEADER_NAME_RE = re.compile(r"^[A-Za-z0-9-]+$")

SCRIPT_DIRECTIVES = frozenset({"script-src", "script-src-elem", "script-src-attr"})
STYLE_DIRECTIVES = frozenset({"style-src", "style-src-elem", "style-src-attr"})
SENSITIVE_FETCH = frozenset(
    {
        "default-src",
        "script-src",
        "script-src-elem",
        "script-src-attr",
        "object-src",
    }
)
SOURCE_DIRECTIVES = frozenset(
    {
        "default-src",
        "script-src",
        "script-src-elem",
        "script-src-attr",
        "style-src",
        "style-src-elem",
        "style-src-attr",
        "img-src",
        "font-src",
        "connect-src",
        "media-src",
        "object-src",
        "frame-src",
        "child-src",
        "worker-src",
        "manifest-src",
        "prefetch-src",
        "base-uri",
        "form-action",
        "frame-ancestors",
        "navigate-to",
    }
)
CSP_KEYWORDS = frozenset(
    {
        "self",
        "none",
        "unsafe-inline",
        "unsafe-eval",
        "unsafe-hashes",
        "strict-dynamic",
        "report-sample",
        "wasm-unsafe-eval",
        "unsafe-allow-redirects",
        "inline-speculation-rules",
    }
)
KNOWN_REFERRER_POLICIES = frozenset(
    {
        "no-referrer",
        "no-referrer-when-downgrade",
        "origin",
        "origin-when-cross-origin",
        "same-origin",
        "strict-origin",
        "strict-origin-when-cross-origin",
        "unsafe-url",
    }
)
SENSITIVE_PERMISSIONS = frozenset(
    {
        "camera",
        "microphone",
        "geolocation",
        "payment",
        "usb",
        "serial",
        "hid",
        "bluetooth",
        "clipboard-read",
        "clipboard-write",
        "display-capture",
        "fullscreen",
        "screen-wake-lock",
        "accelerometer",
        "gyroscope",
        "magnetometer",
        "midi",
        "publickey-credentials-get",
    }
)
SUPPORTED_HEADER_NAMES = (
    "Content-Security-Policy",
    "Content-Security-Policy-Report-Only",
    "Strict-Transport-Security",
    "X-Content-Type-Options",
    "X-Frame-Options",
    "Referrer-Policy",
    "Permissions-Policy",
)


class AuditError(Exception):
    """Fatal input error (exit code 2)."""


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def unescape_double(value):
    return value.replace('\\"', '"').replace("\\\\", "\\")


def suggestion_for(code, directive=None):
    if code == "CSP_HEADER_MISSING":
        return (
            "Add a Content-Security-Policy header. Start from the baseline in references/header-rules.md: "
            "default-src 'self'; script-src 'self' 'nonce-<random>'; style-src 'self'; img-src 'self'; "
            "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
            "frame-ancestors 'none'; upgrade-insecure-requests. Roll it out as Report-Only first if the site is fragile."
        )
    if code == "META_CSP_MISSING":
        return (
            "Prefer sending Content-Security-Policy as an HTTP header (meta ignores frame-ancestors, "
            "report-uri and sandbox). If the site is static-only, add "
            "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'self'; object-src 'none'; "
            "base-uri 'self'; form-action 'self'\">."
        )
    if code == "CSP_EMPTY":
        return "Provide actual directives — an empty policy protects nothing."
    if code == "CSP_REPORT_ONLY":
        return (
            "Keep Report-Only while tuning, then send the same policy as the enforcing "
            "Content-Security-Policy header."
        )
    if code == "DEFAULT_SRC_MISSING":
        return "Add default-src 'self' as the fallback for every fetch directive you do not list explicitly."
    if code == "OBJECT_SRC_MISSING":
        return "Add object-src 'none' (and default-src 'self') to block <object>/<embed>/<applet> plugin content."
    if code == "BASE_URI_MISSING":
        return "Add base-uri 'self' (or 'none') — base-uri does not inherit from default-src."
    if code == "FORM_ACTION_MISSING":
        return "Add form-action 'self' — form-action does not inherit from default-src."
    if code == "FRAME_ANCESTORS_MISSING":
        return (
            "Add frame-ancestors 'none' (or 'self') to the CSP header; keep X-Frame-Options: DENY/SAMEORIGIN "
            "only for legacy browser support."
        )
    if code == "XFO_MISSING":
        return "Optionally add X-Frame-Options: DENY or SAMEORIGIN for legacy browser support."
    if code == "WILDCARD_SOURCE":
        return (
            "Replace * with explicit origins, or use nonce/hash-based script-src. Where a third party is "
            "needed, list its exact scheme and host."
        )
    if code == "INSECURE_HTTP_SOURCE":
        return "Use https:// sources only and add upgrade-insecure-requests; avoid plain http: sources."
    if code == "BROAD_SCHEME_SOURCE":
        return "List exact hosts instead of a bare scheme like https: so any origin cannot load content."
    if code == "DATA_URI_SOURCE":
        if directive == "img-src":
            return "data: in img-src is usually acceptable; keep data: out of script/default/object directives."
        return (
            "Remove data: from sensitive directives; serve assets from your origin or allow specific hashes. "
            "data: is usually only needed in img-src."
        )
    if code == "BLOB_URI_SOURCE":
        return "Restrict blob: to the directives that truly need it (e.g. media-src/worker-src) and prefer 'self'."
    if code == "UNSAFE_INLINE_SCRIPT":
        return (
            "Replace 'unsafe-inline' with per-response nonces ('nonce-…') or hashes ('sha256-…'), or add "
            "'strict-dynamic' with a nonce. Move inline event handlers to external scripts."
        )
    if code == "UNSAFE_INLINE_IGNORED":
        return (
            "Remove 'unsafe-inline'; when a nonce/hash or 'strict-dynamic' is present modern browsers already "
            "ignore it, and leaving it weakens older browsers."
        )
    if code == "UNSAFE_INLINE_STYLE":
        return (
            "Use style-src 'self' plus hashes/nonces for the few inline styles needed; consider "
            "style-src-attr 'none' once inline style attributes are removed."
        )
    if code == "UNSAFE_EVAL":
        return (
            "Remove 'unsafe-eval' and replace eval()/new Function()/string timers with direct code; enable "
            "require-trusted-types-for 'script' to prevent DOM XSS sinks."
        )
    if code == "UNQUOTED_KEYWORD":
        return (
            "Wrap CSP keywords in single quotes ('self', 'none', 'unsafe-inline'); unquoted words are parsed "
            "as hostnames and ignored."
        )
    if code == "NONE_WITH_OTHERS":
        return "Use either 'none' alone or the explicit sources; 'none' is ignored when combined with other sources."
    if code == "DUPLICATE_DIRECTIVE":
        return "Keep a single occurrence of each directive; browsers ignore all but the first."
    if code == "META_IGNORED_DIRECTIVE":
        return (
            "Remove it from the meta tag and set Content-Security-Policy as an HTTP header to enforce "
            "frame-ancestors / sandbox / report-uri."
        )
    if code == "HSTS_MISSING":
        return (
            "Add Strict-Transport-Security: max-age=31536000; includeSubDomains (add preload only after every "
            "subdomain is HTTPS)."
        )
    if code == "HSTS_MAX_AGE_ZERO":
        return "Remove max-age=0 or set Strict-Transport-Security: max-age=31536000; includeSubDomains."
    if code == "HSTS_MAX_AGE_SHORT":
        return "Use max-age=31536000 (1 year) with includeSubDomains; 180+ days (15552000) is the practical minimum."
    if code == "HSTS_INVALID":
        return "Set max-age in seconds, e.g. Strict-Transport-Security: max-age=31536000; includeSubDomains."
    if code == "XCTO_MISSING":
        return "Add X-Content-Type-Options: nosniff."
    if code == "XCTO_INVALID":
        return "Set X-Content-Type-Options to nosniff — it is the only standardized value."
    if code == "XFO_INVALID":
        return (
            "Use X-Frame-Options: DENY or SAMEORIGIN (ALLOW-FROM is obsolete and ignored by modern browsers; "
            "use CSP frame-ancestors instead)."
        )
    if code == "REFERRER_POLICY_MISSING":
        return "Add Referrer-Policy: strict-origin-when-cross-origin (or no-referrer / same-origin as fits)."
    if code == "REFERRER_POLICY_UNSAFE":
        return "Replace unsafe-url with strict-origin-when-cross-origin or no-referrer to stop leaking paths and query strings."
    if code == "REFERRER_POLICY_LEGACY":
        return "Prefer strict-origin-when-cross-origin over no-referrer-when-downgrade."
    if code == "REFERRER_POLICY_INVALID":
        return "Use a standard value such as strict-origin-when-cross-origin or no-referrer."
    if code == "PERMISSIONS_POLICY_MISSING":
        return (
            "Add Permissions-Policy: camera=(), microphone=(), geolocation=() and enable features only for "
            "the origins that need them."
        )
    if code == "PERMISSIONS_POLICY_WILDCARD":
        return "Restrict the feature to 'self' or an explicit origin list instead of *."
    return "Review the finding and apply the guidance in references/header-rules.md."


# ---------------------------------------------------------------------------
# Format parsers — each returns a list of scope dicts:
#   {"name", "line", "headers": {lower_name: {"name", "value", "line"}}}
# ---------------------------------------------------------------------------


def parse_netlify_headers(source):
    """Parse Netlify / Cloudflare Pages _headers syntax."""
    scopes = []
    cur = None
    for idx, raw in enumerate(source.splitlines(), 1):
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indented = bool(line) and line[0].isspace()
        if ":" in stripped:
            name_part, _, value_part = stripped.partition(":")
            name = name_part.strip()
            if HEADER_NAME_RE.match(name):
                if cur is None:
                    cur = {"name": "*", "line": idx, "headers": {}}
                    scopes.append(cur)
                cur["headers"][name.lower()] = {"name": name, "value": value_part.strip(), "line": idx}
                continue
        if not indented:
            cur = {"name": stripped, "line": idx, "headers": {}}
            scopes.append(cur)
    return [s for s in scopes if s["headers"]]


def _find_line(source, needle, start=0):
    idx = source.find(needle, start)
    if idx == -1:
        return 1, start
    return line_of(source, idx), idx + len(needle)


def parse_vercel_json(source):
    try:
        data = json.loads(source)
    except json.JSONDecodeError as exc:
        raise AuditError("invalid JSON in vercel.json: %s" % exc)
    if not isinstance(data, dict):
        raise AuditError("vercel.json must contain a JSON object")
    blocks = data.get("headers")
    if not isinstance(blocks, list):
        raise AuditError('no "headers" array found in vercel.json')
    scopes = []
    cursor = 0
    for block in blocks:
        if not isinstance(block, dict):
            continue
        src = block.get("source") or block.get("path") or "/(.*)"
        entries = block.get("headers")
        if not isinstance(entries, list):
            continue
        headers = {}
        src_line, _ = _find_line(source, str(src), cursor)
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            key = entry.get("key")
            val = entry.get("value")
            if not isinstance(key, str) or val is None:
                continue
            value = val if isinstance(val, str) else json.dumps(val)
            ln, cursor = _find_line(source, '"%s"' % key, cursor)
            if ln == 1 and source.find('"%s"' % key) == -1:
                ln = src_line
            headers[key.lower()] = {"name": key, "value": value, "line": ln}
        if headers:
            scopes.append({"name": str(src), "line": src_line, "headers": headers})
    return scopes


def parse_netlify_toml(source):
    scopes = []
    cur = None
    state = None  # "block" | "values"
    in_headers_block = False
    for idx, raw in enumerate(source.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if re.match(r"^\[\[\s*headers\s*\]\]", line):
            cur = {"name": "/*", "line": idx, "headers": {}}
            scopes.append(cur)
            state = "block"
            in_headers_block = True
            continue
        if re.match(r"^\[\s*headers\.values\s*\]", line):
            state = "values"
            continue
        if line.startswith("["):
            state = None
            in_headers_block = False
            continue
        if not in_headers_block or cur is None:
            continue
        if state == "block":
            m = re.match(r'^for\s*=\s*"([^"]*)"', line)
            if m:
                cur["name"] = m.group(1)
            continue
        if state == "values":
            m = re.match(
                r"^([A-Za-z0-9-]+)\s*=\s*(?:\"((?:\\.|[^\"\\])*)\"|'([^']*)')",
                line,
            )
            if m:
                key = m.group(1)
                val = m.group(2) if m.group(2) is not None else m.group(3)
                val = val.replace('\\"', '"').replace("\\\\", "\\")
                cur["headers"][key.lower()] = {"name": key, "value": val.strip(), "line": idx}
    return [s for s in scopes if s["headers"]]


def _js_unescape(value):
    return (
        value.replace("\\'", "'")
        .replace('\\"', '"')
        .replace("\\`", "`")
        .replace("\\\\", "\\")
        .replace("\\n", " ")
    )


def _scan_quoted(source, i):
    """Read a JS string literal starting at index i (quote char at i)."""
    if i >= len(source) or source[i] not in "'\"`":
        return None
    quote = source[i]
    j = i + 1
    buf = []
    while j < len(source):
        ch = source[j]
        if ch == "\\" and j + 1 < len(source):
            buf.append(source[j : j + 2])
            j += 2
            continue
        if ch == quote:
            return _js_unescape("".join(buf)), j + 1
        buf.append(ch)
        j += 1
    return None


def parse_next_config(source):
    """Best-effort static extraction of header key/value pairs from next.config.*."""
    found = {}  # (name_lower, offset) -> entry
    kv_re = re.compile(r"\bkey\s*:\s*(['\"`])", re.DOTALL)
    for m in kv_re.finditer(source):
        key_scan = _scan_quoted(source, m.start(1))
        if not key_scan:
            continue
        key, pos = key_scan
        rest = source[pos:]
        m2 = re.match(r"\s*,\s*value\s*:\s*(['\"`])", rest, re.DOTALL)
        if not m2:
            continue
        val_scan = _scan_quoted(source, pos + m2.end(1) - 1)
        if not val_scan:
            continue
        value, end = val_scan
        name = key.strip()
        if not HEADER_NAME_RE.match(name):
            continue
        found[(name.lower(), m.start())] = {"name": name, "value": value.strip(), "line": line_of(source, m.start())}

    names_alt = "|".join(
        [
            "Content-Security-Policy(?:-Report-Only)?",
            "Strict-Transport-Security",
            "X-Content-Type-Options",
            "X-Frame-Options",
            "Referrer-Policy",
            "Permissions-Policy",
        ]
    )
    map_re = re.compile(r"""(['"`]?)(%s)\1\s*:\s*(['"`])""" % names_alt, re.IGNORECASE)
    for m in map_re.finditer(source):
        quote = m.group(3)
        scan = _scan_quoted(source, m.end(3) - 1)
        if not scan:
            continue
        value, _ = scan
        name = m.group(2)
        key = (name.lower(), m.start())
        if key in found:
            continue
        # Skip matches that are actually inside a `key: '...'` object (already handled above)
        prefix = source[max(0, m.start() - 12) : m.start()]
        if re.search(r"key\s*:\s*$", prefix):
            continue
        found[key] = {"name": name, "value": value.strip(), "line": line_of(source, m.start())}

    headers = {}
    for (name_lower, _offset), entry in sorted(found.items(), key=lambda kv: kv[0][1]):
        headers[name_lower] = entry
    if not headers:
        return []
    return [{"name": "headers()", "line": 1, "headers": headers}]


NGINX_ADD_HEADER_RE = re.compile(
    r"""add_header\s+([A-Za-z0-9-]+)\s+(?:"((?:\\.|[^"\\])*)"|'([^']*)'|([^;\s]+))[^;]*;""",
    re.IGNORECASE,
)
NGINX_MORE_SET_RE = re.compile(
    r"""more_set_headers\s+["']([A-Za-z0-9-]+)\s*:\s*([^"']+)["']""",
    re.IGNORECASE,
)


def parse_nginx(source):
    headers = {}
    for m in NGINX_ADD_HEADER_RE.finditer(source):
        name = m.group(1)
        value = m.group(2) if m.group(2) is not None else (m.group(3) if m.group(3) is not None else m.group(4))
        value = unescape_double(value or "")
        headers[name.lower()] = {"name": name, "value": value.strip(), "line": line_of(source, m.start())}
    for m in NGINX_MORE_SET_RE.finditer(source):
        name = m.group(1)
        value = m.group(2).strip()
        headers[name.lower()] = {"name": name, "value": value, "line": line_of(source, m.start())}
    if not headers:
        return []
    return [{"name": "nginx", "line": 1, "headers": headers}]


META_RE = re.compile(r"<meta\b[^>]*>", re.IGNORECASE | re.DOTALL)
ATTR_RE = re.compile(
    r"""([A-Za-z_:][-A-Za-z0-9_:.]*)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+))"""
)


def parse_html(source):
    policy = None
    policy_line = 1
    for m in META_RE.finditer(source):
        attrs = {}
        for am in ATTR_RE.finditer(m.group(0)):
            name = am.group(1).lower()
            value = am.group(2) if am.group(2) is not None else (
                am.group(3) if am.group(3) is not None else am.group(4)
            )
            attrs[name] = html_lib.unescape(value or "")
        if attrs.get("http-equiv", "").strip().lower() == "content-security-policy":
            policy = attrs.get("content", "")
            policy_line = line_of(source, m.start())
            break
    headers = {}
    if policy is not None:
        headers["content-security-policy"] = {
            "name": "Content-Security-Policy",
            "value": policy.strip(),
            "line": policy_line,
        }
    return [{"name": "meta", "line": policy_line, "headers": headers}]


# ---------------------------------------------------------------------------
# CSP policy analysis
# ---------------------------------------------------------------------------


def parse_policy(policy):
    directives = {}
    order = []
    duplicates = []
    for part in policy.split(";"):
        part = part.strip()
        if not part:
            continue
        tokens = part.split()
        name = tokens[0].lower()
        if not re.match(r"^[a-z][a-z0-9-]*$", name):
            continue
        if name in directives:
            duplicates.append(name)
        directives[name] = tokens[1:]
        order.append(name)
    return directives, order, duplicates


def has_nonce_or_hash(tokens_lower):
    for t in tokens_lower:
        if t == "'strict-dynamic'":
            return True
        if t.startswith("'nonce-"):
            return True
        if t.startswith("'sha256-") or t.startswith("'sha384-") or t.startswith("'sha512-"):
            return True
    return False


def audit_scope(scope, findings):
    file = scope["file"]
    kind = scope["kind"]              # "headers" | "html" | "cli-csp"
    headers = scope["headers"]
    scope_name = scope.get("name") or "*"
    meta = kind == "html"
    header_scope = kind == "headers"

    def emit(code, severity, message, line, directive=None):
        findings.append(
            {
                "severity": severity,
                "code": code,
                "message": message,
                "file": file,
                "line": line or 1,
                "scope": scope_name,
                "directive": directive,
                "suggestion": suggestion_for(code, directive),
            }
        )

    csp_entry = headers.get("content-security-policy")
    report_only_entry = headers.get("content-security-policy-report-only")

    enforce_entry = csp_entry
    if header_scope and csp_entry is None and report_only_entry is not None:
        emit(
            "CSP_REPORT_ONLY",
            "medium",
            "Only Content-Security-Policy-Report-Only is set — violations are reported but nothing is blocked.",
            report_only_entry["line"],
            "content-security-policy",
        )
        enforce_entry = report_only_entry
    elif header_scope and csp_entry is None and report_only_entry is None:
        emit(
            "CSP_HEADER_MISSING",
            "critical",
            "No Content-Security-Policy header is configured in this scope.",
            scope.get("line", 1),
            "content-security-policy",
        )

    directives = None
    csp_line = scope.get("line", 1)

    if enforce_entry is not None:
        policy_text = enforce_entry["value"].strip()
        csp_line = enforce_entry["line"]
        if not policy_text:
            emit(
                "CSP_EMPTY",
                "critical",
                "Content-Security-Policy header is present but empty.",
                csp_line,
                "content-security-policy",
            )
            directives = {}
        else:
            directives, order, duplicates = parse_policy(policy_text)

            for dup in sorted(set(duplicates)):
                emit(
                    "DUPLICATE_DIRECTIVE",
                    "low",
                    "CSP directive '%s' appears more than once — browsers ignore later duplicates." % dup,
                    csp_line,
                    dup,
                )

            if meta:
                for d in ("frame-ancestors", "report-uri", "sandbox"):
                    if d in directives:
                        emit(
                            "META_IGNORED_DIRECTIVE",
                            "low",
                            "'%s' is ignored inside a <meta> Content-Security-Policy — set CSP as an HTTP header to enforce it." % d,
                            csp_line,
                            d,
                        )

            if "default-src" not in directives:
                emit(
                    "DEFAULT_SRC_MISSING",
                    "high",
                    "No default-src directive — directives you did not list fall back to allowing everything.",
                    csp_line,
                    "default-src",
                )
            if "object-src" not in directives and "default-src" not in directives:
                emit(
                    "OBJECT_SRC_MISSING",
                    "high",
                    "Neither object-src nor default-src is set — <object>/<embed> content is unrestricted.",
                    csp_line,
                    "object-src",
                )
            if "base-uri" not in directives:
                emit(
                    "BASE_URI_MISSING",
                    "medium",
                    "No base-uri directive — an injected <base> tag can redirect relative URLs (base-uri does not inherit from default-src).",
                    csp_line,
                    "base-uri",
                )
            if not meta and "form-action" not in directives:
                emit(
                    "FORM_ACTION_MISSING",
                    "low",
                    "No form-action directive — form submissions can be redirected to any origin (form-action does not inherit from default-src).",
                    csp_line,
                    "form-action",
                )

            for name in order:
                if name not in SOURCE_DIRECTIVES:
                    continue
                tokens = directives[name]
                if not tokens:
                    continue
                lowered = [t.lower() for t in tokens]
                script_ctx = name in SCRIPT_DIRECTIVES or (
                    name == "default-src"
                    and "script-src" not in directives
                    and "script-src-elem" not in directives
                )
                style_ctx = name in STYLE_DIRECTIVES or (
                    name == "default-src"
                    and "style-src" not in directives
                    and "style-src-elem" not in directives
                )
                sensitive = name in SENSITIVE_FETCH
                nonce_like = has_nonce_or_hash(lowered)

                for t in tokens:
                    low = t.lower()
                    if low in CSP_KEYWORDS and not (t.startswith("'") and t.endswith("'")):
                        emit(
                            "UNQUOTED_KEYWORD",
                            "medium",
                            "Keyword '%s' in %s is not quoted — CSP keywords must be wrapped in single quotes ('%s'); unquoted words are treated as hostnames and ignored."
                            % (t, name, low),
                            csp_line,
                            name,
                        )

                if "'none'" in lowered and len(lowered) > 1:
                    emit(
                        "NONE_WITH_OTHERS",
                        "low",
                        "%s mixes 'none' with other sources — browsers ignore 'none' when other sources are present." % name,
                        csp_line,
                        name,
                    )

                for t in tokens:
                    low = t.lower()
                    if low == "*":
                        sev = "high" if sensitive else "medium"
                        emit(
                            "WILDCARD_SOURCE",
                            sev,
                            "%s allows any origin (*)." % name,
                            csp_line,
                            name,
                        )
                    elif low == "http:" or low.startswith("http://"):
                        sev = "high" if (sensitive or name in ("connect-src", "form-action", "frame-src")) else "medium"
                        emit(
                            "INSECURE_HTTP_SOURCE",
                            sev,
                            "%s allows plain HTTP sources (%s) — content can be tampered on the wire." % (name, t),
                            csp_line,
                            name,
                        )
                    elif low in ("https:", "ws:", "wss:"):
                        sev = "high" if sensitive else "medium"
                        emit(
                            "BROAD_SCHEME_SOURCE",
                            sev,
                            "%s allows every host on scheme %s — any origin serving over that scheme is trusted." % (name, t),
                            csp_line,
                            name,
                        )
                    elif low == "data:":
                        if sensitive:
                            sev = "high"
                        elif name in ("img-src", "font-src", "media-src") or name in STYLE_DIRECTIVES:
                            sev = "low"
                        else:
                            sev = "medium"
                        emit(
                            "DATA_URI_SOURCE",
                            sev,
                            "%s allows data: URIs — inline payloads can bypass origin restrictions." % name,
                            csp_line,
                            name,
                        )
                    elif low == "blob:":
                        sev = "medium" if sensitive else "low"
                        emit(
                            "BLOB_URI_SOURCE",
                            sev,
                            "%s allows blob: URIs — script/DOM-created content from any origin can be loaded." % name,
                            csp_line,
                            name,
                        )
                    elif low == "'unsafe-inline'":
                        if script_ctx:
                            if nonce_like:
                                emit(
                                    "UNSAFE_INLINE_IGNORED",
                                    "low",
                                    "%s includes 'unsafe-inline' together with a nonce/hash or 'strict-dynamic' — modern browsers ignore it; remove it so legacy browsers are not left open." % name,
                                    csp_line,
                                    name,
                                )
                            else:
                                emit(
                                    "UNSAFE_INLINE_SCRIPT",
                                    "high",
                                    "%s allows 'unsafe-inline' — any injected inline script executes." % name,
                                    csp_line,
                                    name,
                                )
                        elif style_ctx:
                            emit(
                                "UNSAFE_INLINE_STYLE",
                                "medium",
                                "%s allows 'unsafe-inline' styles — style injection and CSS-based data exfiltration are possible." % name,
                                csp_line,
                                name,
                            )
                        # default-src with both script-src and style-src explicit: no effect
                    elif low == "'unsafe-eval'":
                        if script_ctx:
                            emit(
                                "UNSAFE_EVAL",
                                "high",
                                "%s allows 'unsafe-eval' — eval(), new Function() and string timers can turn text into code." % name,
                                csp_line,
                                name,
                            )

    # Clickjacking: X-Frame-Options vs CSP frame-ancestors
    fa_present = bool(directives) and "frame-ancestors" in directives
    xfo = headers.get("x-frame-options")
    fallback_line = csp_line if enforce_entry is not None else (scope.get("line", 1))
    if meta:
        pass  # frame-ancestors is ignored in meta CSP and cannot be set there
    elif xfo is None and not fa_present:
        emit(
            "FRAME_ANCESTORS_MISSING",
            "medium",
            "Neither X-Frame-Options nor CSP frame-ancestors is set — the page can be framed by any site.",
            fallback_line,
            "frame-ancestors",
        )
    elif xfo is not None and not fa_present:
        emit(
            "FRAME_ANCESTORS_MISSING",
            "low",
            "X-Frame-Options is set but CSP frame-ancestors is missing — add frame-ancestors 'none' (or 'self') as the modern standard.",
            xfo["line"],
            "frame-ancestors",
        )
    elif xfo is None and fa_present and header_scope:
        emit(
            "XFO_MISSING",
            "low",
            "CSP frame-ancestors is set; add X-Frame-Options: DENY or SAMEORIGIN for legacy browser support.",
            fallback_line,
            "x-frame-options",
        )

    if not header_scope:
        return

    # Strict-Transport-Security
    hsts = headers.get("strict-transport-security")
    if hsts is None:
        emit(
            "HSTS_MISSING",
            "medium",
            "No Strict-Transport-Security header — first visits over HTTP are open to downgrade/stripping.",
            scope.get("line", 1),
            "strict-transport-security",
        )
    else:
        m = re.search(r"max-age\s*=\s*\"?(\d+)\"?", hsts["value"], re.IGNORECASE)
        if not m:
            emit(
                "HSTS_INVALID",
                "medium",
                "Strict-Transport-Security has no valid max-age — browsers ignore the header.",
                hsts["line"],
                "strict-transport-security",
            )
        else:
            age = int(m.group(1))
            if age == 0:
                emit(
                    "HSTS_MAX_AGE_ZERO",
                    "high",
                    "Strict-Transport-Security max-age=0 disables HSTS.",
                    hsts["line"],
                    "strict-transport-security",
                )
            elif age < 15552000:
                emit(
                    "HSTS_MAX_AGE_SHORT",
                    "low",
                    "Strict-Transport-Security max-age=%d is shorter than 180 days (15552000) — use 31536000 (1 year) for browsers and preload lists." % age,
                    hsts["line"],
                    "strict-transport-security",
                )

    # X-Content-Type-Options
    xcto = headers.get("x-content-type-options")
    if xcto is None:
        emit(
            "XCTO_MISSING",
            "medium",
            "No X-Content-Type-Options header — browsers may MIME-sniff responses.",
            scope.get("line", 1),
            "x-content-type-options",
        )
    elif xcto["value"].strip().lower() != "nosniff":
        emit(
            "XCTO_INVALID",
            "medium",
            "X-Content-Type-Options is '%s' — only nosniff is valid." % xcto["value"].strip(),
            xcto["line"],
            "x-content-type-options",
        )

    # X-Frame-Options value
    if xfo is not None:
        val = xfo["value"].strip().upper()
        if val not in ("DENY", "SAMEORIGIN"):
            emit(
                "XFO_INVALID",
                "medium",
                "X-Frame-Options is '%s' — only DENY or SAMEORIGIN are valid (ALLOW-FROM is obsolete)." % xfo["value"].strip(),
                xfo["line"],
                "x-frame-options",
            )

    # Referrer-Policy
    rp = headers.get("referrer-policy")
    if rp is None:
        emit(
            "REFERRER_POLICY_MISSING",
            "low",
            "No Referrer-Policy header — full URLs may leak to other origins via the Referer header.",
            scope.get("line", 1),
            "referrer-policy",
        )
    else:
        tokens = [t.strip().lower() for t in rp["value"].split(",") if t.strip()]
        effective = tokens[-1] if tokens else ""
        if effective == "unsafe-url":
            emit(
                "REFERRER_POLICY_UNSAFE",
                "medium",
                "Referrer-Policy 'unsafe-url' sends full URLs (path and query) cross-origin.",
                rp["line"],
                "referrer-policy",
            )
        elif effective == "no-referrer-when-downgrade":
            emit(
                "REFERRER_POLICY_LEGACY",
                "low",
                "Referrer-Policy 'no-referrer-when-downgrade' is the legacy default — prefer strict-origin-when-cross-origin.",
                rp["line"],
                "referrer-policy",
            )
        elif effective not in KNOWN_REFERRER_POLICIES:
            emit(
                "REFERRER_POLICY_INVALID",
                "low",
                "Referrer-Policy '%s' is not a recognized policy value." % rp["value"].strip(),
                rp["line"],
                "referrer-policy",
            )

    # Permissions-Policy
    pp = headers.get("permissions-policy")
    if pp is None:
        emit(
            "PERMISSIONS_POLICY_MISSING",
            "low",
            "No Permissions-Policy header — browser features are left at default permissions.",
            scope.get("line", 1),
            "permissions-policy",
        )
    else:
        for item in pp["value"].split(","):
            if "=" not in item:
                continue
            feat, _, allow = item.partition("=")
            feat = feat.strip().lower()
            allow = allow.strip()
            if allow == "*" and feat in SENSITIVE_PERMISSIONS:
                emit(
                    "PERMISSIONS_POLICY_WILDCARD",
                    "low",
                    "Permissions-Policy allows '%s' for all origins (*)." % feat,
                    pp["line"],
                    "permissions-policy",
                )


# ---------------------------------------------------------------------------
# File / CLI input handling
# ---------------------------------------------------------------------------

KNOWN_EXACT_NAMES = frozenset({"_headers", "vercel.json", "netlify.toml", "nginx.conf"})


def is_supported_name(name):
    low = name.lower()
    if low in KNOWN_EXACT_NAMES:
        return True
    if low.startswith("next.config."):
        return True
    return low.endswith((".html", ".htm", ".conf", ".headers"))


def detect_format(path):
    low = Path(path).name.lower()
    if low == "_headers" or low.endswith(".headers"):
        return "headers"
    if low == "vercel.json":
        return "vercel.json"
    if low == "netlify.toml":
        return "netlify.toml"
    if low.startswith("next.config."):
        return "next.config"
    if low == "nginx.conf" or low.endswith(".conf"):
        return "nginx"
    if low.endswith((".html", ".htm")):
        return "html"
    return None


def collect_files(paths):
    files = []
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            raise AuditError("path not found: %s" % raw)
        if p.is_dir():
            found = sorted(str(x) for x in p.rglob("*") if x.is_file() and is_supported_name(x.name))
            if not found:
                raise AuditError(
                    "no supported header/HTML config files found in directory: %s "
                    "(expected _headers, vercel.json, netlify.toml, next.config.*, nginx.conf/*.conf, *.html)" % raw
                )
            files.extend(found)
        else:
            files.append(str(p))
    seen = set()
    out = []
    for f in files:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def analyze_file(path, findings, file_stats):
    try:
        source = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise AuditError("cannot read %s: %s" % (path, exc))

    fmt = detect_format(path)
    if fmt is None:
        raise AuditError(
            "unsupported file format: %s (expected _headers, vercel.json, netlify.toml, "
            "next.config.*, nginx.conf/*.conf, or *.html)" % path
        )

    if fmt == "headers":
        scopes, kind, label = parse_netlify_headers(source), "headers", "netlify _headers"
    elif fmt == "vercel.json":
        scopes, kind, label = parse_vercel_json(source), "headers", "vercel.json"
    elif fmt == "netlify.toml":
        scopes, kind, label = parse_netlify_toml(source), "headers", "netlify.toml"
    elif fmt == "next.config":
        scopes, kind, label = parse_next_config(source), "headers", "next.config"
    elif fmt == "nginx":
        scopes, kind, label = parse_nginx(source), "headers", "nginx"
    else:
        scopes, kind, label = parse_html(source), "html", "html"

    if fmt == "html":
        scope = scopes[0]
        scope["file"] = path
        scope["format"] = label
        scope["kind"] = "html"
        if not scope["headers"]:
            findings.append(
                {
                    "severity": "medium",
                    "code": "META_CSP_MISSING",
                    "message": "No <meta http-equiv=\"Content-Security-Policy\"> tag found in this HTML document.",
                    "file": path,
                    "line": 1,
                    "scope": "meta",
                    "directive": "content-security-policy",
                    "suggestion": suggestion_for("META_CSP_MISSING"),
                }
            )
            file_stats.append({"path": path, "format": label, "scopes": ["meta"]})
            return
        audit_scope(scope, findings)
        file_stats.append({"path": path, "format": label, "scopes": ["meta"]})
        return

    if not scopes:
        raise AuditError("no header definitions found in %s (%s)" % (path, label))

    for sc in scopes:
        sc["file"] = path
        sc["format"] = label
        sc["kind"] = kind
        audit_scope(sc, findings)
    file_stats.append({"path": path, "format": label, "scopes": [s["name"] for s in scopes]})


def build_cli_scopes(header_args, csp_args, findings, file_stats):
    headers = {}
    for raw in header_args:
        if ":" not in raw:
            raise AuditError("--header expects 'Name: Value', got: %s" % raw)
        name, _, value = raw.partition(":")
        name = name.strip()
        if not HEADER_NAME_RE.match(name):
            raise AuditError("invalid header name in --header: %s" % raw)
        headers[name.lower()] = {"name": name, "value": value.strip(), "line": 1}

    kind = "headers"
    if csp_args:
        if "content-security-policy" in headers:
            raise AuditError("Content-Security-Policy given via both --header and --csp")
        headers["content-security-policy"] = {
            "name": "Content-Security-Policy",
            "value": "; ".join(c.strip().rstrip(";") for c in csp_args if c.strip()),
            "line": 1,
        }
        if not header_args:
            kind = "cli-csp"

    if not headers:
        return

    scope = {"name": "*", "line": 1, "headers": headers, "file": "<cli>", "format": "cli", "kind": kind}
    audit_scope(scope, findings)
    file_stats.append({"path": "<cli>", "format": "cli", "scopes": ["*"]})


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
    scope_total = sum(len(fs["scopes"]) for fs in file_stats)
    lines.append("CSP Header Audit — %d source(s), %d scope(s)" % (len(file_stats), scope_total))
    for fs in file_stats:
        lines.append("  %s  [%s]  scopes: %s" % (fs["path"], fs["format"], ", ".join(fs["scopes"])))
    lines.append("")
    if findings:
        lines.append("FINDINGS (%d)" % len(findings))
        lines.append("")
        for f in findings:
            loc = "%s:%d" % (f["file"], f["line"])
            extra = ""
            if f.get("scope"):
                extra += " scope=%s" % f["scope"]
            if f.get("directive"):
                extra += " directive=%s" % f["directive"]
            lines.append("[%s] %-28s %s%s" % (f["severity"], f["code"], loc, extra))
            lines.append("  risk: %s" % f["message"])
            lines.append("  fix: %s" % f["suggestion"])
            lines.append("")
    else:
        lines.append("No CSP or security header issues found.")
        lines.append("")
    result = "PASS" if passed else "FAIL"
    lines.append(
        "csp-header-audit: %d critical, %d high, %d medium, %d low — result: %s (fail-on: %s)"
        % (counts["critical"], counts["high"], counts["medium"], counts["low"], result, fail_on)
    )
    return "\n".join(lines) + "\n"


def md_escape(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_markdown(findings, counts, file_stats, fail_on, passed):
    result = "PASS" if passed else "FAIL"
    scope_total = sum(len(fs["scopes"]) for fs in file_stats)
    lines = []
    lines.append("# CSP Header Audit Report")
    lines.append("")
    lines.append(
        "**Result:** %s (fail-on: %s) — %d critical, %d high, %d medium, %d low"
        % (result, fail_on, counts["critical"], counts["high"], counts["medium"], counts["low"])
    )
    lines.append("")
    lines.append("**Sources:** %d · **Scopes:** %d" % (len(file_stats), scope_total))
    lines.append("")
    if file_stats:
        lines.append("| Source | Format | Scopes |")
        lines.append("|---|---|---|")
        for fs in file_stats:
            lines.append("| `%s` | %s | %s |" % (md_escape(fs["path"]), fs["format"], md_escape(", ".join(fs["scopes"]))))
        lines.append("")
    lines.append("## Findings (%d)" % len(findings))
    lines.append("")
    if findings:
        lines.append("| Severity | Code | Location | Scope | Directive | Risk | Fix |")
        lines.append("|---|---|---|---|---|---|---|")
        for f in findings:
            lines.append(
                "| %s | `%s` | `%s:%d` | %s | %s | %s | %s |"
                % (
                    f["severity"],
                    f["code"],
                    md_escape(f["file"]),
                    f["line"],
                    md_escape(f.get("scope") or "—"),
                    ("`%s`" % md_escape(f["directive"])) if f.get("directive") else "—",
                    md_escape(f["message"]),
                    md_escape(f["suggestion"]),
                )
            )
    else:
        lines.append("No CSP or security header issues found.")
    lines.append("")
    return "\n".join(lines)


def render_json(findings, counts, file_stats, fail_on, passed):
    payload = {
        "ok": passed,
        "version": VERSION,
        "fail_on": fail_on,
        "sources": file_stats,
        "counts": counts,
        "findings": findings,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="csp_audit.py",
        description="Static auditor for Content-Security-Policy and security HTTP headers (zero dependencies).",
    )
    p.add_argument("paths", nargs="*", help="header config files or directories (_headers, vercel.json, netlify.toml, next.config.*, nginx.conf/*.conf, *.html)")
    p.add_argument("--header", action="append", default=[], metavar="'Name: Value'", help="direct header value (repeatable)")
    p.add_argument("--csp", action="append", default=[], metavar="POLICY", help="direct CSP policy string (repeatable, joined with ';')")
    p.add_argument("--format", choices=("text", "json", "markdown"), default="text", help="output format (default: text)")
    p.add_argument("--ci", action="store_true", help="exit 1 when a finding at or above --fail-on is found")
    p.add_argument(
        "--fail-on",
        choices=("critical", "high", "medium", "low", "none"),
        default="high",
        help="lowest severity that fails --ci (default: high)",
    )
    p.add_argument("--ignore", action="append", default=[], metavar="CODES", help="comma-separated rule codes to suppress (repeatable)")
    p.add_argument("--version", action="version", version="csp-header-audit " + VERSION)
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    def fatal(message):
        sys.stderr.write("csp-header-audit: error: %s\n" % message)
        if args.format == "json":
            sys.stdout.write(
                json.dumps({"ok": False, "version": VERSION, "error": str(message)}, ensure_ascii=False) + "\n"
            )
        return 2

    if not args.paths and not args.header and not args.csp:
        return fatal("no input provided — pass file paths, --header, or --csp")

    ignored = set()
    for item in args.ignore:
        for code in item.split(","):
            code = code.strip().upper()
            if code:
                ignored.add(code)

    try:
        findings = []
        file_stats = []
        if args.paths or args.header or args.csp:
            if args.paths:
                for path in collect_files(args.paths):
                    analyze_file(path, findings, file_stats)
            if args.header or args.csp:
                build_cli_scopes(args.header, args.csp, findings, file_stats)
    except AuditError as exc:
        return fatal(str(exc))

    findings = [f for f in findings if f["code"].upper() not in ignored]
    findings.sort(
        key=lambda f: (
            f["file"],
            f["line"],
            -SEVERITY_RANK[f["severity"]],
            f["code"],
            f.get("scope") or "",
            f.get("directive") or "",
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
