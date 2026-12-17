#!/usr/bin/env python3
import argparse
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

FENCE = re.compile(r"^\s*(```|~~~)")
PARENT = re.compile(r"^- \[([ x])\] (.*)$")
CHILD = re.compile(r"^  - \[([ x])\] (.*)$")
DEEP = re.compile(r"^ {4,}- \[[ x]\] ")
BT = re.compile(r"`([^`\n]+)`")
HEX40 = re.compile(r"\b[0-9a-f]{40}\b")
MODELS = ("haiku", "sonnet", "opus", "fable", "inherit")
PASS_MARK = re.compile(r"exit[= ]0\b|fail(?:ed)? 0\b|\b0 fail(?:ed)?\b|\b0 errors?\b|\b0 violations?\b|0건|종료코드 `?0`?")
FAIL_MARK = re.compile(r"exit[= ][1-9]|\b[1-9]\d* (?:failed|fail|errors?)\b|fail(?:ed)?[ =:]+[1-9]")
COMMIT_ITEM = re.compile(r"\bgit (?:add|commit)\b|(?:^|\s|`)/commit\b")
VAGUE = re.compile(r"적절히|필요 시|필요하면|알맞게|적당히|가능하면|알아서|상황에 따라|필요에 따라|대략|등등|추후|\bTBD\b")
EDIT_VERB = re.compile(r"추가|수정|바꿉|바꾸|교체|삭제|지웁|제거|생성|만듭|만들|작성|넣습|넣고|옮깁|이동|치환|갱신|등록|고칩|고쳐|덧붙|붙입|씁니다|재생성|적용합|구현|정의합|선언합")
READ_ONLY = re.compile(r"Read 로|읽어|읽고|읽습|수정하지 않|변경 없음|건드리지 않|편집하지 않")
VERIFY_STEP = re.compile(r"exit=|echo \$\?|fail 0|0 failed|--check|git status|git diff|git log|/commit|git add|git commit")
DECLARE = re.compile(r"신규(?:\s+[가-힣A-Za-z]{1,6})?\s+`([^`\n]+)`")
ANCHOR = re.compile(r"앵커 `([^`\n]+)`")
LINEREF = re.compile(r"^(.+?\.[A-Za-z0-9]{1,8}):(\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*)$")
EXT = re.compile(r"\.[A-Za-z0-9]{1,8}$")
IDENT_TOKEN = re.compile(r"^([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)(\(.*\))?;?$")
COUNT_WORD = re.compile(r"(?<![\w.])(?:[2-9]|[1-9]\d+)\s?(?:개|건|곳|종|가지)(?![가-힣])|(?:^|\s)(?:두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s?(?:개|건|곳|종|가지)(?![가-힣])")
V2_SECTIONS = ["목표와 완료 조건", "실행 규칙", "오케스트레이션", "시스템 맥락", "설계 상수", "인터페이스 계약", "추가 항목", "참고"]
V2_CONTEXT = ["구성요소", "호출 흐름", "실행 환경", "명령", "규약과 제약"]
V2_NOTES = ["지시서 결함", "실측 기록", "개입 기록"]
V2_CONSTS = ["실측 기준", "분기 기준", "작업 브랜치", "커밋", "푸시", "배포", "증거 디렉터리", "셸 변수"]
NOTE_SECTIONS = ("추가 항목", "참고", "테스트 및 검증 결과")
RUNNERS = {
    "npm", "pnpm", "yarn", "npx", "node", "python3", "python", "cargo", "swift", "make", "go", "bun", "deno",
    "git", "bash", "sh", "jq", "rg", "grep", "osascript", "cliclick", "screencapture", "curl", "tsc", "vitest",
    "jest", "eslint", "biome", "trash", "find", "cat", "wc", "sed", "awk", "diff", "xcrun", "xcodebuild", "open",
    "defaults", "plutil", "lsof", "ps", "pgrep", "docker", "ssh", "gh", "uv", "pytest", "ruff", "gradle", "mvn",
    "/usr/bin/grep", "/bin/ls", "/usr/bin/find", "ls", "test", "sqlite3", "psql", "mysql", "rsync", "scp",
}
BUILTINS = {
    "cd", "echo", "test", "[", "[[", "export", "for", "if", "then", "fi", "do", "done", "while", "set", "printf",
    "true", "false", "wait", "sleep", "trap", "source", ".", "exit", "time", "env", "unset", "read", "local",
    "return", "case", "esac", "in", "else", "elif", "shift", "eval", "exec", "command", "nohup", "sudo", "!", "{", "}",
}
PNPM_BUILTIN = {
    "install", "i", "add", "remove", "rm", "exec", "dlx", "why", "list", "ls", "outdated", "update", "up", "store",
    "config", "audit", "init", "import", "link", "unlink", "prune", "rebuild", "root", "bin", "create", "env",
    "fetch", "patch", "patch-commit", "publish", "pack", "deploy", "licenses", "setup", "approve-builds", "ci",
    "install-test", "dedupe", "self-update", "server", "doctor",
}
GENERIC_STEM = {"index", "main", "types", "utils", "util", "helpers", "constants", "config", "styles", "readme",
                "package", "mod", "lib", "test", "tests", "setup", "app", "api", "store", "common"}


def cells(line):
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    out, cur, tick, prev = [], [], False, ""
    for ch in s:
        if ch == "`":
            tick = not tick
        if ch == "|" and not tick and prev != "\\":
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
        prev = ch
    out.append("".join(cur).strip())
    return out


def has_glob(g):
    return any(ch in g for ch in "*?{[")


def glob_re(g):
    i, out = 0, []
    while i < len(g):
        c = g[i]
        if g.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if g.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if c == "*":
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        elif c == "{" and g.find("}", i) > 0:
            j = g.find("}", i)
            out.append("(?:" + "|".join(re.escape(x) for x in g[i + 1:j].split(",")) + ")")
            i = j + 1
            continue
        else:
            out.append(re.escape(c))
        i += 1
    return re.compile("^" + "".join(out) + "$")


def path_in(path, globs):
    for g in globs:
        if has_glob(g):
            if glob_re(g).match(path):
                return True
        else:
            g2 = g.rstrip("/")
            if path == g2 or path.startswith(g2 + "/"):
                return True
    return False


def glob_prefix(g):
    if not has_glob(g):
        return g.rstrip("/")
    head = re.split(r"[*?{\[]", g, maxsplit=1)[0]
    return head[:head.rfind("/")] if "/" in head else ""


def overlap(a, b):
    if not has_glob(a) and not has_glob(b):
        x, y = a.rstrip("/"), b.rstrip("/")
        return x == y or x.startswith(y + "/") or y.startswith(x + "/")
    if not has_glob(a):
        return path_in(a, [b]) or glob_prefix(b).startswith(a.rstrip("/") + "/")
    if not has_glob(b):
        return overlap(b, a)
    pa, pb = glob_prefix(a), glob_prefix(b)
    if not pa or not pb:
        return True
    return pa == pb or pa.startswith(pb + "/") or pb.startswith(pa + "/")


def strip_ticks(s):
    return BT.sub("", s)


def split_segments(cmd):
    out, cur, q, i = [], [], None, 0
    while i < len(cmd):
        c = cmd[i]
        if q:
            cur.append(c)
            if c == "\\" and q == '"' and i + 1 < len(cmd):
                cur.append(cmd[i + 1])
                i += 2
                continue
            if c == q:
                q = None
        elif c in "'\"":
            q = c
            cur.append(c)
        elif cmd.startswith("&&", i) or cmd.startswith("||", i):
            out.append("".join(cur))
            cur = []
            i += 2
            continue
        elif c == "&" and (cmd[i - 1:i] in (">", "<") or cmd[i + 1:i + 2] == ">"):
            cur.append(c)
        elif c in ";|&\n":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    out.append("".join(cur))
    return [s.strip() for s in out if s.strip()]


def pipe_before(cmd, needle):
    q, i = None, 0
    cut = cmd.find(needle)
    while 0 <= i < (cut if cut >= 0 else len(cmd)):
        c = cmd[i]
        if q:
            if c == q:
                q = None
        elif c in "'\"":
            q = c
        elif c == "|" and not cmd.startswith("||", i) and (i == 0 or cmd[i - 1] != "|"):
            return True
        i += 1
    return False


class Doc:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        with io.open(self.path, encoding="utf-8") as f:
            self.lines = f.read().split("\n")
        self.rescan()

    def rescan(self):
        self.in_fence, fence = [], False
        for line in self.lines:
            if FENCE.match(line):
                self.in_fence.append(True)
                fence = not fence
                continue
            self.in_fence.append(fence)
        heads = [(i, l[3:].strip()) for i, l in enumerate(self.lines) if l.startswith("## ") and not self.in_fence[i]]
        self.sections = []
        for k, (i, t) in enumerate(heads):
            j = heads[k + 1][0] if k + 1 < len(heads) else len(self.lines)
            self.sections.append((t, i, j))

    def save(self):
        d = os.path.dirname(self.path)
        fd, tmp = tempfile.mkstemp(dir=d, prefix=".wl-", suffix=".tmp")
        with io.open(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lines))
        os.replace(tmp, self.path)

    def section(self, title):
        for t, i, j in self.sections:
            if t == title:
                return i, j
        return None

    def phases(self):
        return [(t, i, j) for t, i, j in self.sections if t.startswith("Phase ")]

    def body_ranges(self):
        return [(t, i, j) for t, i, j in self.sections if not t.startswith(NOTE_SECTIONS)]

    def subsections(self, i, j):
        heads = [(k, self.lines[k][4:].strip()) for k in range(i, j)
                 if self.lines[k].startswith("### ") and not self.in_fence[k]]
        out = []
        for n, (k, t) in enumerate(heads):
            e = heads[n + 1][0] if n + 1 < len(heads) else j
            out.append((t, k, e))
        return out

    def subsection(self, title, sub):
        sec = self.section(title)
        if not sec:
            return None
        for t, a, b in self.subsections(*sec):
            if t == sub:
                return a, b
        return None

    def tables(self, i, j):
        out, k = [], i
        while k < j:
            if self.in_fence[k] or not self.lines[k].lstrip().startswith("|"):
                k += 1
                continue
            block = []
            while k < j and not self.in_fence[k] and self.lines[k].lstrip().startswith("|"):
                block.append(k)
                k += 1
            if len(block) >= 2 and re.match(r"^\s*\|[\s:|-]+\|?\s*$", self.lines[block[1]]):
                hdr = [c.strip("` ") for c in cells(self.lines[block[0]])]
                out.append((hdr, [(cells(self.lines[x]), x) for x in block[2:]]))
        return out

    def table_by_header(self, title, first, sub=None):
        rng = self.subsection(title, sub) if sub else self.section(title)
        if not rng:
            return None
        for hdr, rows in self.tables(*rng):
            if hdr and hdr[0] == first:
                return hdr, rows
        return None

    def items(self, i, j, nid):
        out, p, c = [], 0, 0
        for k in range(i, j):
            if self.in_fence[k]:
                continue
            line = self.lines[k]
            m = PARENT.match(line)
            if m:
                p, c = p + 1, 0
                out.append({"kind": "parent", "idx": k, "done": m.group(1) == "x", "text": m.group(2),
                            "p": p, "c": 0, "coord": f"{nid}:{p}", "kids": 0})
                continue
            m = CHILD.match(line)
            if m and p:
                c += 1
                out.append({"kind": "child", "idx": k, "done": m.group(1) == "x", "text": m.group(2),
                            "p": p, "c": c, "coord": f"{nid}:{p}.{c}", "kids": 0})
        parents = {x["p"]: x for x in out if x["kind"] == "parent"}
        for x in out:
            if x["kind"] == "child":
                parents[x["p"]]["kids"] += 1
        return out

    def consts(self):
        t = self.table_by_header("설계 상수", "항목")
        rows = {}
        if t:
            for cs, idx in t[1]:
                if len(cs) >= 2:
                    rows[cs[0]] = (cs[1], idx)
        return rows

    def const(self, label):
        for k, (v, idx) in self.consts().items():
            if strip_ticks(k).strip() == label or k.startswith(label):
                return v
        return None

    def aliases(self):
        out = {}
        for k, (v, _) in self.consts().items():
            m = re.search(r"`\$(\w+)`", k)
            toks = BT.findall(v)
            if m and toks:
                out[m.group(1)] = toks[0]
        sh = self.const("셸 변수")
        if sh:
            for tok in BT.findall(sh):
                for name, val in re.findall(r"(\w+)=(\"[^\"]*\"|'[^']*'|[^\s;]+)", tok):
                    out.setdefault(name, val.strip("\"'"))
        return out

    def expand(self, s, root=None):
        al = self.aliases()
        s2 = re.sub(r"\$\{?(\w+)\}?", lambda m: al.get(m.group(1), m.group(0)), s)
        s2 = os.path.expanduser(s2) if s2.startswith("~") else s2
        if root and s2.startswith(root.rstrip("/") + "/"):
            s2 = s2[len(root.rstrip("/")) + 1:]
        return s2

    def nodes(self):
        sec = self.section("오케스트레이션")
        res = {}
        if sec:
            for hdr, rows in self.tables(*sec):
                if len(hdr) >= 4 and hdr[0].lower() == "id" and hdr[1] == "Phase":
                    col = {h: n for n, h in enumerate(hdr)}
                    for cs, idx in rows:
                        if not cs or not cs[0].strip("` "):
                            continue
                        get = lambda name: cs[col[name]] if name in col and col[name] < len(cs) else ""
                        lock_cell = get("잠금")
                        model = get("모델").strip("` ").lower() or None
                        res[cs[0].strip("` ")] = {
                            "phase": get("Phase").strip(),
                            "deps": re.findall(r"`(P[\w.]+)`", get("선행")),
                            "paths": [p for p in BT.findall(get("쓰기 경로"))],
                            "locks": [] if lock_cell.strip() in ("", "없음") else BT.findall(lock_cell),
                            "model": model, "row": idx, "synth": False,
                        }
                    break
        if res:
            return res
        prev = None
        for t, i, j in self.phases():
            m = re.match(r"Phase (\w+)\.", t)
            nid = "P" + (m.group(1) if m else str(len(res)))
            res[nid] = {"phase": t, "deps": [prev] if prev else [], "paths": [], "locks": [], "model": None,
                        "row": i, "synth": True}
            prev = nid
        return res

    def node_range(self, node):
        return self.section(node["phase"])

    def leaves(self, nid, node=None):
        node = node or self.nodes().get(nid)
        rng = self.node_range(node) if node else None
        if not rng:
            return []
        its = self.items(*rng, nid)
        return [x for x in its if x["kind"] == "child" or x["kids"] == 0]

    def gate(self, nid, node=None):
        lv = [x for x in self.leaves(nid, node) if not COMMIT_ITEM.search(x["text"])]
        return lv[-1] if lv else None

    def add_items(self):
        sec = self.section("추가 항목")
        return self.items(*sec, "ADD") if sec else []

    def set_box(self, idx, done):
        line = self.lines[idx]
        mark = "[x]" if done else "[ ]"
        self.lines[idx] = re.sub(r"^(\s*- )\[[ x]\]", lambda m: m.group(1) + mark, line, count=1)

    def rollup(self, i, j):
        k = i
        while k < j:
            m = PARENT.match(self.lines[k]) if not self.in_fence[k] else None
            if not m:
                k += 1
                continue
            kids, t = [], k + 1
            while t < j and CHILD.match(self.lines[t]):
                kids.append(CHILD.match(self.lines[t]).group(1) == "x")
                t += 1
            if kids:
                self.lines[k] = ("- [x] " if all(kids) else "- [ ] ") + m.group(2)
            k = t

    def rollup_all(self):
        for t, i, j in self.sections:
            if t.startswith("Phase ") or t == "추가 항목":
                self.rollup(i, j)

    def _insert_end(self, a, b, new):
        k = b
        while k - 1 > a and self.lines[k - 1].strip() == "":
            k -= 1
        block = list(new)
        if k == a + 1:
            block = [""] + block
        if k == b:
            block.append("")
        self.lines[k:k] = block
        self.rescan()

    def append(self, title, new, sub=None):
        if not new:
            return
        sec = self.section(title)
        if not sec:
            tail = self.section("테스트 및 검증 결과")
            at = tail[0] if tail else len(self.lines)
            self.lines[at:at] = [f"## {title}", ""]
            self.rescan()
            sec = self.section(title)
        if sub:
            rng = self.subsection(title, sub)
            if not rng:
                self._insert_end(sec[0], sec[1], [f"### {sub}", ""])
                rng = self.subsection(title, sub)
            self._insert_end(rng[0], rng[1], new)
        else:
            self._insert_end(sec[0], sec[1], new)

    def has_line(self, text):
        return text in self.lines


class Repo:
    def __init__(self, start):
        r = subprocess.run(["git", "-C", start, "rev-parse", "--show-toplevel"], capture_output=True, text=True)
        self.root = r.stdout.strip() if r.returncode == 0 else os.path.abspath(start)
        self.is_git = r.returncode == 0
        self._files, self._show, self._pkgs = {}, {}, None

    def git(self, *a, inp=None):
        if not self.is_git:
            return None
        r = subprocess.run(["git", "-C", self.root, *a], capture_output=True, text=True, input=inp,
                           encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else None

    def resolve(self, rev):
        if not rev:
            return None
        out = self.git("rev-parse", "--verify", "--quiet", rev + "^{commit}")
        return out.strip() if out else None

    def files(self, rev):
        if rev not in self._files:
            out = self.git("ls-tree", "-r", "--name-only", "-z", rev) if rev else None
            if out is None:
                out = self.git("ls-files", "-z", "--cached", "--others", "--exclude-standard") or ""
            fs = set(x for x in out.split("\0") if x)
            ds = set()
            for f in fs:
                p = f
                while "/" in p:
                    p = p[:p.rfind("/")]
                    ds.add(p)
            self._files[rev] = (fs, ds)
        return self._files[rev]

    def exists(self, rev, path):
        fs, ds = self.files(rev)
        p = path.rstrip("/")
        return p in fs or p in ds or os.path.exists(os.path.join(self.root, p))

    def show(self, rev, path):
        key = (rev, path)
        if key not in self._show:
            out = self.git("show", f"{rev}:{path}") if rev else None
            if out is None:
                p = os.path.join(self.root, path)
                out = io.open(p, encoding="utf-8", errors="replace").read() if os.path.isfile(p) else None
            self._show[key] = out
        return self._show[key]

    def packages(self, rev):
        if self._pkgs is None:
            self._pkgs = {}
            fs, _ = self.files(rev)
            for f in fs:
                if f.endswith("package.json") and "node_modules/" not in f and os.path.basename(f) == "package.json":
                    try:
                        d = json.loads(self.show(rev, f) or "{}")
                    except ValueError:
                        continue
                    self._pkgs[os.path.dirname(f)] = (d.get("name"), set((d.get("scripts") or {}).keys()))
        return self._pkgs


def dag_info(nodes):
    deps = {k: [d for d in v["deps"] if d in nodes] for k, v in nodes.items()}
    indeg = {k: len(v) for k, v in deps.items()}
    q = [k for k, d in indeg.items() if d == 0]
    order = []
    while q:
        k = q.pop(0)
        order.append(k)
        for n2, v in deps.items():
            if k in v:
                indeg[n2] -= 1
                if indeg[n2] == 0:
                    q.append(n2)
    cyc = sorted(set(nodes) - set(order))
    anc = {}

    def ancestors(k, seen=None):
        if k in anc:
            return anc[k]
        seen = seen or set()
        out = set()
        for d in deps.get(k, []):
            if d in seen:
                continue
            out.add(d)
            out |= ancestors(d, seen | {k})
        anc[k] = out
        return out

    for k in nodes:
        ancestors(k)
    level = {}
    for k in order:
        level[k] = 1 + max([level[d] for d in deps[k] if d in level] or [0])
    width = {}
    for k, lv in level.items():
        width[lv] = width.get(lv, 0) + 1
    return {"order": order, "cycle": cyc, "anc": anc, "level": level, "width": max(width.values() or [0])}


def unordered(anc, a, b):
    return a not in anc.get(b, set()) and b not in anc.get(a, set())


def cmd_tokens(doc):
    out = []
    for t, i, j in doc.body_ranges():
        for k in range(i, j):
            if doc.in_fence[k]:
                continue
            for tok in BT.findall(doc.lines[k]):
                w = tok.split()
                first = w[0] if w else ""
                if (len(w) >= 2 and first in RUNNERS) or "exit=$?" in tok or "echo $?" in tok:
                    out.append((k, tok))
    return out


def hook_check(literals):
    hook = os.path.expanduser("~/.claude/hooks/comment-style.mjs")
    node = shutil.which("node")
    res = {}
    if not (os.path.isfile(hook) and node):
        return res
    for lit in literals:
        slash = lit.startswith("//")
        fp = "/tmp/wl-lint/x.ts" if slash else "/tmp/wl-lint/x.py"
        body = lit + "\n" + ("const x = 1;" if slash else "x = 1") + "\n"
        payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": fp, "content": body}})
        r = subprocess.run([node, hook], input=payload, capture_output=True, text=True)
        if "deny" in r.stdout:
            try:
                reason = json.loads(r.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
            except (ValueError, KeyError, TypeError):
                reason = r.stdout
            first = [x for x in reason.split("\n") if x.startswith("- ")]
            res[lit] = first[0][2:] if first else reason[:80]
    return res


def lint(path):
    doc = Doc(path)
    repo = Repo(os.path.dirname(doc.path))
    root = repo.root
    F = []

    def err(k, code, msg):
        F.append(("오류", k + 1 if k is not None else 0, code, msg))

    def warn(k, code, msg):
        F.append(("경고", k + 1 if k is not None else 0, code, msg))

    v2 = doc.section("시스템 맥락") is not None
    nodes = doc.nodes()
    phases = doc.phases()
    rel_self = os.path.relpath(doc.path, root)

    if v2:
        for s in V2_SECTIONS:
            if not doc.section(s):
                err(None, "구조", f"`## {s}` 절 없음")
        for s in V2_CONTEXT:
            if not doc.subsection("시스템 맥락", s):
                err(None, "구조", f"`## 시스템 맥락` 아래 `### {s}` 없음")
        for s in V2_NOTES:
            if not doc.subsection("참고", s):
                err(None, "구조", f"`## 참고` 아래 `### {s}` 없음")
        for s in V2_CONSTS:
            if doc.const(s) is None:
                err(None, "설계상수", f"`## 설계 상수` 에 `{s}` 행 없음")
    else:
        warn(None, "구조", "`## 시스템 맥락` 이 없는 구형 지시서. v2 전용 검사 생략")
    if not any(t.startswith("Phase 0.") for t, _, _ in phases):
        err(None, "구조", "`## Phase 0.` 절 없음")

    base_val = doc.const("분기 기준") or doc.const("실측 기준") or ""
    m = HEX40.search(base_val) or re.search(r"\b[0-9a-f]{7,40}\b", base_val)
    rev = repo.resolve(m.group(0)) if m else None
    if m and not rev:
        err(None, "설계상수", f"분기 기준 `{m.group(0)}` 이 이 저장소에서 해석되지 않음")
    if v2 and not HEX40.search(base_val):
        err(None, "설계상수", "분기 기준에 40자 커밋 해시 없음")
    rev = rev or repo.resolve("HEAD")

    if v2:
        t = doc.table_by_header("목표와 완료 조건", "id")
        if not t or not t[1]:
            err(None, "목표", "`## 목표와 완료 조건` 표가 비어 있음")
        else:
            for cs, idx in t[1]:
                if len(cs) < 4 or not BT.search(cs[2]):
                    err(idx, "목표", "판정 명령 열에 백틱 명령 없음")
                elif not any(d in nodes for d in re.findall(r"`(P[\w.]+)`", cs[3])):
                    err(idx, "목표", f"담당 `{cs[3]}` 이 노드 표에 없음")

    if not nodes or next(iter(nodes.values()))["synth"]:
        (err if v2 else warn)(None, "노드", "`## 오케스트레이션` 노드 표 없음. Phase 순서대로 직렬 실행으로 간주")
    info = dag_info(nodes)
    heads = [t for t, _, _ in phases]
    if len(nodes) != len(heads):
        err(None, "노드", f"노드 {len(nodes)} / Phase 헤더 {len(heads)} 불일치")
    for k, v in nodes.items():
        if v["phase"] not in heads:
            err(v["row"], "노드", f"`{k}` 의 Phase 열 `{v['phase']}` 과 같은 헤더 없음")
        for d in v["deps"]:
            if d not in nodes:
                err(v["row"], "노드", f"`{k}` 의 선행 `{d}` 미정의")
        if v2 and not v["synth"]:
            if v["model"] not in MODELS:
                err(v["row"], "노드", f"`{k}` 모델 `{v['model']}` 은 {'/'.join(MODELS)} 중 하나여야 함")
    if info["cycle"]:
        err(None, "노드", f"순환 {info['cycle']}")
    anc = info["anc"]
    ks = list(nodes)
    gate_cmds = {}
    for k in ks:
        g = doc.gate(k, nodes[k])
        gate_cmds[k] = " ".join(BT.findall(g["text"])) if g else ""
    for a_i, a in enumerate(ks):
        for b in ks[a_i + 1:]:
            if not unordered(anc, a, b):
                continue
            hits = [f"{x} ~ {y}" for x in nodes[a]["paths"] for y in nodes[b]["paths"] if overlap(x, y)]
            if hits:
                err(nodes[b]["row"], "병렬", f"`{a}`·`{b}` 선후 없음 + 쓰기 경로 겹침 {hits[0]}")
            locks = set(nodes[a]["locks"]) & set(nodes[b]["locks"])
            if locks:
                warn(nodes[b]["row"], "병렬", f"`{a}`·`{b}` 잠금 `{sorted(locks)[0]}` 공유로 직렬 실행됨")
            ga, gb = gate_cmds[a], gate_cmds[b]
            if ga and ga == gb and not locks:
                err(nodes[b]["row"], "병렬", f"`{a}`·`{b}` 가 같은 게이트 `{ga[:60]}` 를 병렬로 돌림. 공통 잠금 또는 범위 축소 필요")

    declared = set()
    for t, i, j in doc.body_ranges():
        for k in range(i, j):
            for tok in DECLARE.findall(doc.lines[k]):
                declared.add(doc.expand(tok, root))
    ct = doc.table_by_header("인터페이스 계약", "산출물")
    if ct:
        for cs, idx in ct[1]:
            for tok in BT.findall(cs[0]):
                declared.add(tok)
    declared_names = set()
    for d in declared:
        declared_names.update(ident_names(d))
        mm = re.match(r"^([A-Za-z_$][\w$]*)\(", d)
        if mm:
            declared_names.add(mm.group(1))

    all_paths = [p for v in nodes.values() for p in v["paths"]]
    stats = {"parents": 0, "children": 0, "tick": 0, "first": 0, "body": 0, "short": 0}
    for nid, v in nodes.items():
        rng = doc.node_range(v)
        if not rng:
            continue
        its = doc.items(*rng, nid)
        for k in range(*rng):
            if DEEP.match(doc.lines[k]) and not doc.in_fence[k]:
                err(k, "항목", "3단 이상 중첩")
        prefixes = {}
        for x in its:
            txt = x["text"]
            stats["parents" if x["kind"] == "parent" else "children"] += 1
            stats["tick"] += "`" in txt
            stats["first"] += txt.startswith("`")
            if x["kind"] == "parent":
                if x["kids"] == 1:
                    err(x["idx"], "항목", f"`{x['coord']}` 하위가 1개뿐인 부모")
                key = txt[:30]
                if key in prefixes:
                    warn(x["idx"], "항목", f"`{x['coord']}` 첫 30자가 `{prefixes[key]}` 와 같음")
                prefixes[key] = x["coord"]
            elif not VERIFY_STEP.search(txt):
                stats["body"] += 1
                stats["short"] += len(txt) < 100
            if VAGUE.search(strip_ticks(txt)):
                err(x["idx"], "항목", f"`{x['coord']}` 판단 위임 표현 `{VAGUE.search(strip_ticks(txt)).group(0)}`")
            if v2 and COMMIT_ITEM.search(txt):
                err(x["idx"], "항목", f"`{x['coord']}` 커밋·스테이징 항목. 커밋은 메인이 `orch.py commit` 으로 함")
            toks = BT.findall(txt)
            if toks and txt.startswith("`") and v["paths"] is not None:
                p0 = doc.expand(toks[0].split(":")[0], root)
                if (EXT.search(p0) or p0.endswith("/")) and " " not in p0 and not p0.startswith(("/", "$", "~")):
                    if EDIT_VERB.search(strip_ticks(txt)) and not READ_ONLY.search(txt) and not path_in(p0, v["paths"]):
                        if not v["synth"]:
                            err(x["idx"], "쓰기범위", f"`{x['coord']}` 가 `{p0}` 를 편집하나 `{nid}` 쓰기 경로 밖")
        gate = doc.gate(nid, v)
        if not gate:
            err(rng[0], "게이트", f"`{v['phase'][:30]}` 항목 없음")
        elif not (PASS_MARK.search(gate["text"]) and BT.search(gate["text"])):
            err(gate["idx"], "게이트", f"`{gate['coord']}` 마지막 항목에 명령과 `exit=0`·`fail 0`·`0 failed`·`0건` 문구 없음")

    for k, tok in cmd_tokens(doc):
        line = doc.lines[k]
        if ("$?" in tok) and pipe_before(tok, "$?") and "pipefail" not in tok and "PIPESTATUS" not in tok:
            err(k, "파이프", f"`{tok[:70]}` 는 파이프 마지막 명령의 종료코드를 읽음. 로그 리다이렉트 형태로 바꿈")
        mm = re.search(r"\bgit (stash|clean|reset --hard|checkout|rebase|push (?:-f|--force))\b", tok)
        if mm:
            err(k, "git", f"`git {mm.group(1)}` 금지. 지시서·타 세션 변경을 지울 수 있음")
        if re.search(r"\bgit status\b", tok) and (re.search(r"wc -l", tok) or re.search(r"0건|0줄|비어", line)) \
                and not re.search(r":\(exclude\)|:!|\s--\s", tok):
            err(k, "git", "`git status` 0건 판정에 지시서 제외 pathspec 없음. `-- . ':(exclude)<지시서>'` 추가")
        if re.search(r"\bgit log\b.*\|\s*wc -l", tok):
            warn(k, "git", "커밋 수 판정은 병렬·후속 커밋으로 어긋남")
        if re.search(r"\bgrep\b", tok) and re.search(r"\{\\?\"", tok):
            warn(k, "grep", "JSON 을 문자열로 매칭함. 키 순서·표기에 취약하므로 `python3 -c` 로 파싱해 판정")
        if re.search(r"\b(?:grep|rg)\b[^|]*(?:-c\b|\|\s*wc -l)", tok) and not re.search(r"\s-\w*[wx]\w*\s|\\b|\(\^\||--word", tok):
            warn(k, "grep", "개수 판정 grep 에 단어 경계 없음. 부분일치 오탐 가능")
        for msg in check_command(tok, doc, repo, rev, declared):
            err(k, "명령", msg)

    literals = {}
    idents = {}
    for t, i, j in doc.body_ranges():
        for k in range(i, j):
            if doc.in_fence[k]:
                continue
            line = doc.lines[k]
            toks = BT.findall(line)
            anchors = ANCHOR.findall(line)
            refs = []
            for tok in toks:
                if tok in anchors:
                    continue
                mref = LINEREF.match(doc.expand(tok, root))
                if mref and not mref.group(1).startswith(("/", "http")):
                    refs.append((mref.group(1), mref.group(2)))
            for n, (p, spec) in enumerate(refs):
                if n >= len(anchors):
                    err(k, "앵커", f"`{p}:{spec}` 에 같은 줄 `앵커 \\`...\\`` 없음")
                    continue
                check_anchor(err, k, repo, rev, p, spec, anchors[n], declared)
            for tok in toks:
                e = doc.expand(tok, root)
                if re.match(r"^(//|#) \S", tok):
                    literals.setdefault(tok, k)
                    continue
                if tok in anchors or " " in e or e.startswith(("/", "$", "~", "@", "http", "-", "..")) or has_glob(e):
                    pass
                elif "/" in e and (EXT.search(e.split(":")[0]) or e.endswith("/")) and "(" not in e:
                    pth = e.split(":")[0]
                    if repo.exists(rev, pth.split("/")[0]) and not repo.exists(rev, pth) and pth not in declared and pth.rstrip("/") not in declared:
                        err(k, "경로", f"`{pth}` 가 분기 기준에 없고 `신규` 표기도 없음")
                for name in ident_names(tok):
                    if name not in declared_names:
                        idents.setdefault(name, k)
    found = set()
    if idents:
        fd, pat = tempfile.mkstemp(suffix=".txt")
        with io.open(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(idents))
        args = ["grep", "-I", "-F", "-w", "-o", "-h", "-f", pat]
        out = repo.git(*args, rev) if rev else repo.git(*args, "--untracked")
        os.unlink(pat)
        for l in (out or "").splitlines():
            found.add(l.split(":")[-1])
    for name, k in sorted(idents.items(), key=lambda x: x[1]):
        if name not in found:
            err(k, "식별자", f"`{name}` 이 분기 기준에 없음. 오기면 grep 결과로 고치고 새로 만들면 `신규 \\`{name}\\`` 표기")

    for lit, why in hook_check(sorted(literals)).items():
        err(literals[lit], "주석", f"`{lit[:60]}` 은 comment-style 훅에 막힘: {why}")

    if ct:
        for cs, idx in ct[1]:
            if len(cs) < 3:
                err(idx, "계약", "산출물·생산·소비 3열 필요")
                continue
            prod = re.findall(r"`(P[\w.]+)`", cs[1])
            cons = re.findall(r"`(P[\w.]+)`", cs[2])
            if not prod:
                err(idx, "계약", "생산 노드 없음")
            for c in cons:
                if prod and not any(p in anc.get(c, set()) for p in prod):
                    err(idx, "계약", f"`{c}` 가 `{prod[0]}` 산출물을 쓰지만 선행에 `{prod[0]}` 없음. 엣지 누락")
            names = [n for tok in BT.findall(cs[0]) for n in (ident_names(tok) or [tok])]
            for p in prod:
                if p in nodes and names:
                    rng = doc.node_range(nodes[p])
                    seg = "\n".join(doc.lines[rng[0]:rng[1]]) if rng else ""
                    if not any(n in seg for n in names[:1]):
                        err(idx, "계약", f"생산 `{p}` 절이 `{names[0]}` 를 만들지 않음")

    for t, i, j in doc.body_ranges():
        for k in range(i, j):
            if doc.in_fence[k]:
                continue
            mc = COUNT_WORD.search(strip_ticks(doc.lines[k]))
            if mc and not doc.lines[k].startswith("|"):
                warn(k, "개수", f"개수 `{mc.group(0).strip()}` 표기. 열거와 어긋나기 쉬움")

    if rev and v2:
        refs_warn(warn, doc, repo, rev, nodes, all_paths, rel_self)

    body = max(stats["body"], 1)
    total = max(stats["parents"] + stats["children"], 1)
    first_ratio = stats["first"] / total
    if stats["tick"] < total:
        err(None, "항목", f"백틱 없는 항목 {total - stats['tick']}건")
    if first_ratio < 0.85:
        err(None, "항목", f"첫 글자 백틱 {first_ratio:.0%} < 85%")
    if stats["short"] / body > 0.10:
        err(None, "항목", f"하위 본문 100자 미만 {stats['short']}/{stats['body']} > 10%")

    cap = int(os.environ.get("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS") or 20)
    errs = [f for f in F if f[0] == "오류"]
    warns = [f for f in F if f[0] == "경고"]
    print(f"작업지시서 린트 · {'v2' if v2 else '구형'} · {doc.path}")
    print(f"기준 revision `{(rev or '없음')[:12]}` · 부모 {stats['parents']} · 하위 {stats['children']} · "
          f"첫 글자 백틱 {first_ratio:.0%} · 100자 미만 {stats['short']}/{stats['body']}")
    print(f"노드 {len(nodes)} · Phase 헤더 {len(heads)} · 순환 {info['cycle'] or '없음'} · "
          f"최대 병렬 폭 {info['width']} · 권장 --slots {max(1, min(info['width'], cap))}")
    print(f"오류 {len(errs)} · 경고 {len(warns)}")
    for lvl, group in (("오류", errs), ("경고", warns)):
        if group:
            print(lvl)
            per = {}
            for _, ln, code, msg in sorted(group, key=lambda f: (f[2], f[1])):
                per.setdefault(code, []).append((ln, msg))
            for code, rows in per.items():
                for ln, msg in rows[:15]:
                    print(f"  L{ln:<5} {code:<6} {msg}")
                if len(rows) > 15:
                    print(f"  {'':6} {code:<6} 외 {len(rows) - 15}건")
    return 1 if errs else 0


def ident_names(tok):
    m = IDENT_TOKEN.match(tok)
    if not m:
        return []
    last = m.group(1).split(".")[-1]
    return [last] if interesting(last) else []


def interesting(w):
    if len(w) < 4 or w.isupper() or w.startswith("$"):
        return False
    if "_" in w.strip("_") and w.lower() == w:
        return True
    return bool(re.search(r"[a-z][A-Z]", w))


def check_anchor(err, k, repo, rev, path, spec, anchor, declared):
    text = repo.show(rev, path)
    if text is None:
        if path not in declared:
            err(k, "경로", f"`{path}` 가 분기 기준에 없음")
        return
    lines = text.split("\n")
    hits = [n + 1 for n, l in enumerate(lines) if anchor in l]
    if not hits:
        err(k, "앵커", f"`{path}` 에 앵커 `{anchor[:50]}` 없음")
        return
    ranges = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        ranges.append((int(a), int(b or a)))
    if not any(a <= h <= b for h in hits for a, b in ranges):
        err(k, "앵커", f"`{path}:{spec}` 범위 밖. 앵커 실제 행 {','.join(map(str, hits[:3]))}")


def check_command(tok, doc, repo, rev, declared):
    out = []
    for seg in split_segments(tok):
        seg = re.sub(r"\s\d?>>?\s?\S+|\s<\s?\S+|\s2>&1", " ", " " + seg).strip()
        try:
            w = shlex.split(seg)
        except ValueError:
            w = seg.split()
        while w and (re.match(r"^\w+=", w[0]) or w[0] in ("time", "env", "command", "nohup", "sudo", "exec")):
            w = w[1:]
        if not w:
            continue
        w0 = w[0]
        if "$" in w0 or w0 in BUILTINS or w0.startswith(("(", "{")):
            continue
        if w0 in ("npm", "pnpm", "yarn"):
            msg = check_script(w, repo, rev)
            if msg:
                out.append(msg)
        elif w0 in ("node", "python3", "python", "bash", "sh", "zsh", "tsx", "bun", "deno"):
            if any(a in ("-e", "-c", "-p", "--eval", "-m", "--print") for a in w[1:]):
                continue
            for a in w[1:]:
                if a.startswith("-") or "$" in a or has_glob(a) or not EXT.search(a):
                    continue
                p = doc.expand(a, repo.root)
                if not p.startswith("/") and not repo.exists(rev, p) and p not in declared:
                    out.append(f"`{w0} {a}` 대상 파일이 분기 기준에 없고 `신규` 표기도 없음")
                break
        elif w0 == "make" and len(w) > 1 and not w[1].startswith("-"):
            mk = repo.show(rev, "Makefile") or ""
            if not re.search(rf"^{re.escape(w[1])}\s*:", mk, re.M):
                out.append(f"`make {w[1]}` 타깃이 Makefile 에 없음")
        elif w0.startswith("/"):
            if not os.path.exists(w0):
                out.append(f"`{w0}` 실행 파일 없음")
        elif "/" in w0:
            p = doc.expand(w0, repo.root).lstrip("./")
            if not repo.exists(rev, p) and p not in declared:
                out.append(f"`{w0}` 스크립트가 분기 기준에 없음")
        elif not shutil.which(w0):
            out.append(f"`{w0}` 명령이 이 머신에 없음")
    return out


def check_script(w, repo, rev):
    pm, a = w[0], w[1:]
    pkgs = repo.packages(rev)
    target, recursive, name = "", False, None
    i = 0
    while i < len(a):
        x = a[i]
        if x in ("--filter", "-F", "-C", "--dir", "--prefix", "-w", "--workspace") and i + 1 < len(a):
            if x in ("-C", "--dir", "--prefix"):
                target = a[i + 1].strip("./")
            else:
                name = a[i + 1]
            i += 2
            continue
        if x.startswith("--filter="):
            name = x.split("=", 1)[1]
        elif x in ("-r", "--recursive"):
            recursive = True
        elif not x.startswith("-"):
            break
        i += 1
    rest = a[i:]
    if not rest:
        return None
    if pm == "npm":
        if rest[0] in ("run", "run-script") and len(rest) > 1:
            script = rest[1]
        elif rest[0] in ("test", "start", "t"):
            script = "test" if rest[0] == "t" else rest[0]
        else:
            return None
    else:
        if rest[0] == "run" and len(rest) > 1:
            script = rest[1]
        elif pm == "pnpm" and rest[0] in PNPM_BUILTIN:
            return None
        elif pm == "yarn" and rest[0] in ("install", "add", "remove", "dlx", "exec", "workspace", "workspaces", "why", "up", "set", "config", "node", "bin"):
            return None
        else:
            script = rest[0]
    if name and re.search(r"[*{}\[\]!^]|\.\.\.", name):
        return None
    if recursive and not name:
        if not any(script in s for _, s in pkgs.values()):
            return f"`{' '.join(w[:6])}` 스크립트 `{script}` 를 가진 패키지 없음"
        return None
    if name:
        cands = [d for d, (n, _) in pkgs.items() if n == name or d == name.strip("./")]
        if not cands:
            return f"`{pm}` 필터 `{name}` 에 해당하는 패키지 없음"
        if not any(script in pkgs[d][1] for d in cands):
            return f"`{name}` 패키지에 스크립트 `{script}` 없음"
        return None
    d = target or ""
    if d in pkgs and script not in pkgs[d][1]:
        return f"`{(d or '루트') + '/package.json'}` 에 스크립트 `{script}` 없음"
    return None


def refs_warn(warn, doc, repo, rev, nodes, all_paths, rel_self):
    stems = {}
    for v in nodes.values():
        for p in v["paths"]:
            if has_glob(p) or not repo.exists(rev, p) or not EXT.search(p):
                continue
            base = os.path.splitext(p)[0]
            stems.setdefault(base, set()).add(p)
            b = os.path.basename(base)
            if len(b) >= 6 and b.lower() not in GENERIC_STEM:
                stems.setdefault(b, set()).add(p)
    if not stems:
        return
    fd, pat = tempfile.mkstemp(suffix=".txt")
    with io.open(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(stems))
    out = repo.git("grep", "-I", "-F", "-o", "-f", pat, rev) or ""
    os.unlink(pat)
    hits = {}
    for l in out.splitlines():
        rest = l[len(rev) + 1:] if l.startswith(rev + ":") else l
        if ":" not in rest:
            continue
        fpath, match = rest.rsplit(":", 1)
        for p in stems.get(match, ()):
            if fpath == p or path_in(fpath, all_paths) or "worklist" in fpath or fpath == rel_self:
                continue
            if re.search(r"(^|/)(pnpm-lock\.yaml|package-lock\.json|yarn\.lock|CHANGELOG[^/]*)$|(^|/)(dist|build)/", fpath):
                continue
            hits.setdefault(p, set()).add(fpath)
    shown = 0
    for p, fs in sorted(hits.items()):
        if shown >= 40:
            break
        warn(None, "역참조", f"`{p}` 를 참조하는 쓰기 경로 밖 파일: {', '.join(sorted(fs)[:5])}{' 외' if len(fs) > 5 else ''}")
        shown += 1


def main():
    ap = argparse.ArgumentParser(prog="wl.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("lint")
    s.add_argument("path")
    a = ap.parse_args()
    if a.cmd == "lint":
        sys.exit(lint(a.path))


if __name__ == "__main__":
    main()
