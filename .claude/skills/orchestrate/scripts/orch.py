#!/usr/bin/env python3
import argparse
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.expanduser("~/.claude/skills/write/modes/write-worklist/scripts"))
import wl  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PROTOCOL = os.path.join(HERE, "..", "references", "agent-protocol.md")
KINDS = ("완료", "보류", "위임", "막힘", "추가항목", "결함", "실측", "결과")
NO_VALUE = ("안 함", "없음", "하지 않", "미수행", "해당 없음")


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


class Ctx:
    def __init__(self, path):
        self.doc = wl.Doc(path)
        self.repo = wl.Repo(os.path.dirname(self.doc.path))
        self.root = self.repo.root
        self.nodes = self.doc.nodes()
        self.rel = os.path.relpath(self.doc.path, self.root)
        self.E = self.evidence_dir()
        for d in ("briefs", "reports", "logs"):
            os.makedirs(os.path.join(self.E, d), exist_ok=True)
        self.state_path = os.path.join(self.E, "state.json")
        self.state = {"worklist": self.doc.path, "slots": 3, "default_model": "inherit", "running": {},
                      "blocked": [], "deferred": {}, "delegated": [], "applied": {}, "commits": {},
                      "attempts": {}, "add_paths": []}
        if os.path.isfile(self.state_path):
            with io.open(self.state_path, encoding="utf-8") as f:
                self.state.update(json.load(f))

    def evidence_dir(self):
        v = self.doc.const("증거 디렉터리")
        toks = wl.BT.findall(v or "")
        if toks:
            p = self.doc.expand(toks[0])
            return os.path.expanduser(re.sub(r"^\$E$", "", p) or p)
        stem = os.path.splitext(os.path.basename(self.doc.path))[0]
        return os.path.expanduser(f"~/.cache/worklist/{stem}")

    def save(self):
        with io.open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False, indent=1)

    def reload(self):
        self.doc = wl.Doc(self.doc.path)
        self.nodes = self.doc.nodes()

    def shell_prep(self):
        parts = [f"cd '{self.root}'"]
        sh = [t for t in wl.BT.findall(self.doc.const("셸 변수") or "") if t.startswith("export ")]
        if not any(re.search(r"\bE=", t) for t in sh):
            parts.append(f"export E='{self.E}'")
        parts += sh
        return "; ".join(parts)

    def slots(self):
        cap = int(os.environ.get("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS") or 20)
        return max(1, min(int(self.state.get("slots") or 3), cap)), cap


def git_changed(ctx):
    out = ctx.repo.git("status", "--porcelain=v1", "-z", "-uall") or ""
    parts, res, i = out.split("\0"), [], 0
    while i < len(parts):
        e = parts[i]
        if len(e) < 4:
            i += 1
            continue
        xy, p = e[:2], e[3:]
        res.append(p)
        if xy[0] in "RC" and i + 1 < len(parts):
            res.append(parts[i + 1])
            i += 1
        i += 1
    return sorted(set(res))


def status_of(ctx, nid):
    v = ctx.nodes[nid]
    if not ctx.doc.node_range(v):
        return "절없음", 0, 0
    lv = ctx.doc.leaves(nid, v)
    gate = ctx.doc.gate(nid, v)
    left = [x for x in lv if not x["done"]]
    held = set(ctx.state["blocked"]) | set(ctx.state["deferred"]) | set(ctx.state["delegated"])
    if gate and gate["done"]:
        st = "완료"
    elif nid in ctx.state["running"]:
        st = "가동"
    elif left and all(x["coord"] in held for x in left):
        st = "막힘" if any(x["coord"] in ctx.state["blocked"] for x in left) else "보류"
    elif any(x["done"] for x in lv):
        st = "진행"
    else:
        st = "대기"
    return st, len(left), len(lv)


def priorities(ctx, st):
    kids = {k: [n for n, v in ctx.nodes.items() if k in v["deps"]] for k in ctx.nodes}
    memo = {}

    def f(k, seen):
        if k in memo:
            return memo[k]
        w = 0 if st[k][0] == "완료" else max(st[k][1], 1)
        memo[k] = w + max([f(c, seen | {k}) for c in kids[k] if c not in seen] or [0])
        return memo[k]

    return {k: f(k, frozenset()) for k in ctx.nodes}


def compute_ready(ctx):
    st = {k: status_of(ctx, k) for k in ctx.nodes}
    pr = priorities(ctx, st)
    slots, _ = ctx.slots()
    running = ctx.state["running"]
    free = slots - len(running)
    held_coords = set(ctx.state["blocked"]) | set(ctx.state["deferred"]) | set(ctx.state["delegated"])
    cands = []
    for k, v in ctx.nodes.items():
        if st[k][0] in ("완료", "가동", "절없음", "막힘", "보류"):
            continue
        if not all(st.get(d, ("?",))[0] == "완료" for d in v["deps"] if d in ctx.nodes):
            continue
        if not [x for x in ctx.doc.leaves(k, v) if not x["done"] and x["coord"] not in held_coords]:
            continue
        cands.append(k)
    cands.sort(key=lambda k: -pr[k])
    picked, held = [], []
    for k in cands:
        why = None
        others = [r for r in running if r in ctx.nodes] + picked
        for r in others:
            hp = [f"{x} ~ {y}" for x in ctx.nodes[k]["paths"] for y in ctx.nodes[r]["paths"] if wl.overlap(x, y)]
            hl = sorted(set(ctx.nodes[k]["locks"]) & set(ctx.nodes[r]["locks"]))
            if hp or hl:
                why = f"{r} 와 {'쓰기 경로 ' + hp[0] if hp else '잠금 ' + hl[0]}"
                break
        if why:
            held.append((k, why))
        elif len(picked) >= free:
            held.append((k, "슬롯 없음"))
        else:
            picked.append(k)
    return picked, held, st, pr


def progress_line(ctx, st):
    done_n = sum(1 for s in st.values() if s[0] == "완료")
    run = " ".join(ctx.state["running"]) or "없음"
    leaves = sum(s[2] for s in st.values())
    left = sum(s[1] for s in st.values())
    adds = ctx.doc.add_items()
    add_open = sum(1 for x in adds if not x["done"] and (x["kind"] == "child" or x["kids"] == 0))
    return f"노드 {done_n}/{len(st)} 완료 · 가동 {run} · 하위 {leaves - left}/{leaves} · 추가 항목 미완 {add_open}"


def print_ready(ctx):
    picked, held, st, pr = compute_ready(ctx)
    slots, _ = ctx.slots()
    print(progress_line(ctx, st))
    print(f"투입 가능 {' '.join(picked) or '없음'} · 슬롯 {len(ctx.state['running'])}/{slots}")
    for k, why in held:
        print(f"  대기 {k}: {why}")
    if ctx.state["deferred"] and not any(n in ctx.state["running"] for n in {c.split(':')[0] for c in ctx.state["deferred"]}):
        print(f"  공유 파일 보류 {len(ctx.state['deferred'])}건 → `brief <지시서> SHARED`")
    blocked = ctx.state["blocked"]
    if blocked:
        print(f"  막힘 {' '.join(blocked[:12])}{' 외' if len(blocked) > 12 else ''} → 원인 해소 뒤 `unblock`")
    if not picked and not ctx.state["running"]:
        adds = [x for x in ctx.doc.add_items() if not x["done"] and not x["text"].startswith("`P") and not x["text"].startswith("`G")]
        if adds:
            print(f"  추가 항목 {len(adds)}건 실행 가능 → `brief <지시서> ADD`")
    return picked


def open_dag_pane(path):
    # Windows 와 macOS 는 tmux 없이 dag-pane.mjs 가 터미널 앱 분할이나 새 창으로 여는 경로 기준
    if os.environ.get("FEMC_DAG_PANE") == "0" or (not os.environ.get("TMUX") and sys.platform not in ("win32", "darwin")):
        return
    home = os.environ.get("FEMC_HOME") or os.path.expanduser("~/.femc")
    script = os.environ.get("FEMC_DAG_PANE_SCRIPT") or os.path.join(home, "scripts", "dag-pane.mjs")
    if not os.path.isfile(script):
        return
    try:
        r = subprocess.run(["node", script, "open", path], capture_output=True, text=True, timeout=70)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"DAG pane | 건너뜀 · {e}")
        return
    out = (r.stdout or r.stderr).strip().splitlines()
    print(f"DAG pane | {out[0] if out else f'종료 코드 {r.returncode}'}")


def cmd_init(a):
    ctx = Ctx(a.worklist)
    if a.slots:
        ctx.state["slots"] = a.slots
    if a.model:
        ctx.state["default_model"] = a.model
    ctx.save()
    slots, cap = ctx.slots()
    print(f"지시서 {ctx.doc.path}")
    print(f"증거 디렉터리 {ctx.E}")
    print(f"실효 슬롯 {slots} (요청 {ctx.state['slots']}, 환경 상한 {cap})")
    open_dag_pane(ctx.doc.path)
    if next(iter(ctx.nodes.values()), {}).get("synth"):
        print("결함 후보 | 노드 표 없음. Phase 순서대로 직렬 실행")
    heads = [t for t, _, _ in ctx.doc.phases()]
    for k, v in ctx.nodes.items():
        if v["phase"] not in heads:
            print(f"결함 후보 | `{k}` Phase 열 `{v['phase']}` 과 같은 헤더 없음. 투입 불가")
    files = set(ctx.repo.git("ls-files") .split("\n")) if ctx.repo.is_git else set()
    for k, v in ctx.nodes.items():
        for p in v["paths"]:
            if wl.has_glob(p) or os.path.exists(os.path.join(ctx.root, p)):
                continue
            parent = os.path.dirname(p)
            if parent and os.path.isdir(os.path.join(ctx.root, parent)):
                continue
            base = os.path.basename(p)
            moved = [f for f in files if f.endswith("/" + base) or f == base]
            print(f"부재 | `{k}` `{p}`{' → 후보 ' + ', '.join(moved[:3]) if moved else ''}")
    base = ctx.doc.const("실측 기준") or ""
    m = wl.HEX40.search(base) or re.search(r"\b[0-9a-f]{7,40}\b", base)
    if m and ctx.repo.is_git:
        cnt = (ctx.repo.git("rev-list", "--left-right", "--count", f"{m.group(0)}...HEAD") or "").split()
        if cnt:
            print(f"revision | 실측 기준에만 {cnt[0]}커밋 · HEAD 에만 {cnt[1]}커밋")
    branch = (ctx.repo.git("branch", "--show-current") or "").strip()
    want = wl.BT.findall(ctx.doc.const("작업 브랜치") or "")
    if want and branch and want[0] != branch:
        print(f"브랜치 | 현재 `{branch}` · 지시서 `{want[0]}`")
    for k, r in ctx.state["running"].items():
        rp = os.path.join(ctx.E, "reports", f"{k}.txt")
        n = sum(1 for _ in io.open(rp, encoding="utf-8")) if os.path.isfile(rp) else 0
        print(f"이전 가동 | `{k}` 보고 {n}줄 · 적용 {ctx.state['applied'].get(k, 0)}줄 → apply 후 release·재투입")
    print_ready(ctx)
    print("goal 문구:")
    print(f"/goal {ctx.doc.path} 를 /orchestrate 규칙으로 끝까지 실행. 메인은 orch.py 의 init·brief·apply·commit·finish 와 "
          f"Agent 투입만 함. 지시서 쓰기는 orch.py 가 함. 종료 조건은 finish 가 판정을 기록한 것.")


def cmd_ready(a):
    print_ready(Ctx(a.worklist))


def section_lines(doc, title):
    rng = doc.section(title)
    return doc.lines[rng[0]:rng[1]] if rng else []


def render_node(doc, nid, node):
    rng = doc.node_range(node)
    its = {x["idx"]: x for x in doc.items(*rng, nid)}
    out = []
    for k in range(rng[0] + 1, rng[1]):
        if k in its:
            x = its[k]
            ind = "  " if x["kind"] == "child" else ""
            out.append(f"{ind}- [{'x' if x['done'] else ' '}] 〔{x['coord']}〕 {x['text']}")
        else:
            out.append(doc.lines[k])
    return out


def contract_rows(doc, nid):
    t = doc.table_by_header("인터페이스 계약", "산출물")
    if not t:
        return []
    rng = doc.section("인터페이스 계약")
    hdr = doc.lines[rng[0] + 1:rng[1]]
    head = [l for l in hdr if l.lstrip().startswith("|")][:2]
    rows = [doc.lines[idx] for cs, idx in t[1] if f"`{nid}`" in doc.lines[idx]]
    return head + rows if rows else ["관련 행 없음"]


def prior_notes(ctx, nid, deps):
    doc, out = ctx.doc, []
    keys = [f"`{d}`" for d in [nid] + deps]
    rec = doc.subsection("참고", "실측 기록")
    if rec:
        out += [l for l in doc.lines[rec[0] + 1:rec[1]] if "기준선" in l]
    for sub in ("지시서 결함", "실측 기록", "개입 기록"):
        r = doc.subsection("참고", sub)
        if r:
            out += [l for l in doc.lines[r[0] + 1:r[1]] if any(k in l for k in keys) and "기준선" not in l][-15:]
    out += [f"- [ ] {x['text']}" for x in doc.add_items() if not x["done"] and any(k in x["text"] for k in keys)]
    return out or ["없음"]


def cmd_brief(a):
    ctx = Ctx(a.worklist)
    doc, nid = ctx.doc, a.id
    running = ctx.state["running"]
    others = [r for r in running if r != nid]
    deny = sorted({p for r in others if r in ctx.nodes for p in ctx.nodes[r]["paths"]})
    shared_clause = [l for l in section_lines(doc, "오케스트레이션") if "공유 파일" in l]
    shared = sorted({t for l in shared_clause for t in wl.BT.findall(l) if "/" in t or "." in t})
    if nid in ctx.nodes:
        node = ctx.nodes[nid]
        if not doc.node_range(node):
            sys.exit(f"`{nid}` 의 Phase 절을 찾지 못함: {node['phase']}")
        body = render_node(doc, nid, node)
        leaves = doc.leaves(nid, node)
        allow = node["paths"]
        model = a.model or node["model"] or ctx.state["default_model"]
        deps = node["deps"]
        title = f"## {node['phase']}"
        coords = [x["coord"] for x in leaves if not x["done"]]
        gate = doc.gate(nid, node)
        gate_c = gate["coord"] if gate else "없음"
        if nid == "SHARED":
            shared = []
    elif nid == "SHARED":
        body, coords, allow = [], [], set()
        for c, p in sorted(ctx.state["deferred"].items()):
            n = c.split(":")[0]
            node = ctx.nodes.get(n)
            if not node:
                continue
            for line in render_node(doc, n, node):
                if f"〔{c}〕" in line:
                    parent = c.split(".")[0]
                    ptxt = [l for l in render_node(doc, n, node) if f"〔{parent}〕" in l]
                    body += (ptxt[:1] if ptxt and ptxt[0] not in body else []) + [line]
            coords.append(c)
            allow.add(p)
        allow, model, deps, title, gate_c, shared = sorted(allow), a.model or "sonnet", [], "공유 파일 보류 항목", "없음", []
    elif nid == "ADD":
        adds = [x for x in doc.add_items() if not x["done"] and (x["kind"] == "child" or x["kids"] == 0)]
        pick = set(int(x) for x in a.items.split(",")) if a.items else None
        adds = [x for x in adds if (pick is None and not re.match(r"^`[PG]", x["text"])) or (pick and x["p"] in pick)]
        if not adds:
            sys.exit("실행할 추가 항목 없음")
        body = [f"- [ ] 〔{x['coord']}〕 {x['text']}" for x in adds]
        coords = [x["coord"] for x in adds]
        allow = sorted({doc.expand(wl.BT.findall(x["text"])[0], ctx.root) for x in adds if wl.BT.findall(x["text"])})
        ctx.state["add_paths"] = allow
        model, deps, title, gate_c = a.model or "sonnet", [], "추가 항목", "없음"
    else:
        sys.exit(f"알 수 없는 id `{nid}`")
    n_att = ctx.state["attempts"].get(nid, 0) + 1
    ctx.state["attempts"][nid] = n_att
    rep = os.path.join(ctx.E, "reports", f"{nid}.txt")
    logd = os.path.join(ctx.E, "logs", nid)
    os.makedirs(logd, exist_ok=True)
    proto = io.open(PROTOCOL, encoding="utf-8").read().rstrip("\n").split("\n")
    head = [
        f"# {nid} 실행 브리프",
        "",
        "| 항목 | 값 |",
        "|---|---|",
        f"| 담당 | `{nid}` {title.lstrip('# ')} |",
        f"| 리포 루트 | `{ctx.root}` |",
        f"| 셸 준비 | `{ctx.shell_prep()}` |",
        f"| 쓰기 허용 경로 | {' '.join(f'`{p}`' for p in allow) or '없음. 리포 파일을 쓰지 않음'} |",
        f"| 쓰기 금지 경로 | {' '.join(f'`{p}`' for p in deny) or '없음'} |",
        f"| 공유 파일 보류 | {' '.join(f'`{p}`' for p in shared) or '없음'} |",
        f"| 게이트 좌표 | `{gate_c}` |",
        f"| 남은 좌표 수 | {len(coords)} |",
        f"| 보고 파일 | `{rep}` |",
        f"| 로그 디렉터리 | `{logd}` |",
        f"| 지시서 원본 | `{doc.path}` 읽지 않음 |",
        "",
        "## 메인 메모",
        "",
        a.note or "없음",
        "",
        "## 지시서 항목 외 허용",
        "",
        a.allow or "없음",
        "",
    ]
    parts = head + proto + [""]
    for s in ("실행 규칙", "시스템 맥락", "설계 상수"):
        parts += section_lines(doc, s) + [""]
    parts += ["## 인터페이스 계약", ""] + contract_rows(doc, nid) + [""]
    goal = doc.table_by_header("목표와 완료 조건", "id")
    if goal:
        rows = [doc.lines[idx] for cs, idx in goal[1] if f"`{nid}`" in doc.lines[idx]]
        if rows:
            parts += ["## 담당 완료 조건", "", "| id | 완료 조건 | 판정 명령 | 담당 |", "|---|---|---|---|"] + rows + [""]
    parts += ["## 기준선과 선행 기록", ""] + prior_notes(ctx, nid, deps) + [""]
    parts += ["## 담당 항목", "", title if title.startswith("## ") else f"### {title}", ""] + body + [""]
    bp = os.path.join(ctx.E, "briefs", f"{nid}.md")
    with io.open(bp, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))
    running[nid] = {"since": now(), "model": model, "coords": coords, "snapshot": git_changed(ctx), "brief": bp}
    ctx.save()
    name = nid.lower() + (f"-{n_att}" if n_att > 1 else "")
    print(f"브리프 {bp} · 남은 {len(coords)} · 게이트 {gate_c}")
    print("Agent 호출값")
    print(f"  name: {name}")
    print(f"  model: {model}{'  (생략하고 상속)' if model == 'inherit' else ''}")
    print(f"  prompt: 작업지시서 실행 에이전트입니다. `{bp}` 를 Read 로 끝까지 읽고 그 안의 `## 에이전트 규약` 대로 "
          f"`## 담당 항목` 을 실행하십시오. 지시서 원본과 다른 Phase 는 읽지 않습니다. 항목마다 결과를 `{rep}` 에 한 줄씩 "
          f"즉시 덧붙이고, 끝나면 최종 응답으로 `{nid} 보고 완료 · 완료 N / 보류 M / 막힘 K` 한 줄만 반환하십시오.")


def norm_coord(c, nid):
    c = c.strip().strip("`〔〕[] ")
    if ":" not in c and nid not in ("SHARED",):
        c = f"{nid}:{c}"
    return c


def coord_map(ctx):
    m = {}
    for k, v in ctx.nodes.items():
        if ctx.doc.node_range(v):
            for x in ctx.doc.items(*ctx.doc.node_range(v), k):
                m[x["coord"]] = x
    for x in ctx.doc.add_items():
        m[x["coord"]] = x
    return m


def run_sh(ctx, cmd, log, timeout=600):
    with io.open(log, "w", encoding="utf-8") as f:
        try:
            r = subprocess.run(["bash", "-c", f"{ctx.shell_prep()}\n{cmd}"], cwd=ctx.root, stdout=f,
                               stderr=subprocess.STDOUT, timeout=timeout)
            rc = r.returncode
        except subprocess.TimeoutExpired:
            f.write(f"\ntimeout {timeout}s\n")
            rc = 124
    lines = [l.rstrip() for l in io.open(log, encoding="utf-8", errors="replace") if l.strip()]
    return rc, lines[-5:]


def reconcile(ctx, nid=None):
    t = ctx.doc.table_by_header("목표와 완료 조건", "id")
    res = []
    if not t:
        return res
    d = os.path.join(ctx.E, "logs", "reconcile")
    os.makedirs(d, exist_ok=True)
    for cs, idx in t[1]:
        if len(cs) < 4:
            continue
        gid = cs[0].strip("` ")
        if nid and f"`{nid}`" not in cs[3]:
            continue
        toks = wl.BT.findall(cs[2])
        if not toks:
            continue
        cmd, alts = toks[0], toks[1:]
        cmd = cmd.replace("\\|", "|")
        expect = " | ".join(alts) if alts else None
        rc, tail = run_sh(ctx, cmd, os.path.join(d, f"{gid}.log"))
        # "`ok` 또는 `skipped`" 같은 대안 기대값 허용 기준
        ok = rc == 0 and (not alts or any(a in l for a in alts for l in tail))
        res.append({"id": gid, "cond": cs[1], "cmd": cmd, "expect": expect, "rc": rc, "last": tail[-1] if tail else "", "ok": ok,
                    "owner": re.findall(r"`(P[\w.]+)`", cs[3])})
    return res


def cmd_apply(a):
    ctx = Ctx(a.worklist)
    nid = a.id
    rp = os.path.join(ctx.E, "reports", f"{nid}.txt")
    if not os.path.isfile(rp):
        sys.exit(f"보고 파일 없음 {rp} · 에이전트에 보고 파일 작성을 SendMessage 로 요구")
    lines = io.open(rp, encoding="utf-8").read().split("\n")
    off = ctx.state["applied"].get(nid, 0)
    new = lines[off:]
    ctx.state["applied"][nid] = len(lines) - (1 if lines and lines[-1] == "" else 0)
    cmap = coord_map(ctx)
    run = ctx.state["running"].get(nid, {})
    allowed = set(run.get("coords") or [])
    gate = ctx.doc.gate(nid, ctx.nodes[nid]) if nid in ctx.nodes else None
    gate_c = gate["coord"] if gate else None
    cnt = {k: 0 for k in ("토글", "무증거", "실패증거", "보류", "위임", "막힘", "범위밖좌표", "해석불가")}
    notes = {"추가 항목": [], "지시서 결함": [], "실측 기록": []}
    lists = {"무증거": [], "실패증거": [], "막힘": [], "범위밖좌표": []}
    finished, toggled = False, set()
    for raw in new:
        s = raw.strip()
        if not s:
            continue
        parts = [p.strip() for p in re.split(r"\s*\|\s*", s)]
        while len(parts) > 1 and parts[-1] == "":
            parts.pop()
        kind = parts[0].replace(" ", "")
        if kind not in KINDS:
            cnt["해석불가"] += 1
            continue
        if kind == "결과":
            finished = True
            continue
        if kind in ("추가항목", "결함", "실측"):
            text = " | ".join(parts[1:])
            if kind == "추가항목":
                notes["추가 항목"].append(f"- [ ] {text} · 출처 `{nid}`")
            else:
                notes["지시서 결함" if kind == "결함" else "실측 기록"].append(f"- `{nid}` {text}")
            continue
        if len(parts) < 2:
            cnt["해석불가"] += 1
            continue
        c = norm_coord(parts[1], nid)
        ev = " | ".join(parts[2:]).strip()
        x = cmap.get(c)
        if not x or (allowed and c not in allowed and not x["done"]):
            cnt["범위밖좌표"] += 1
            lists["범위밖좌표"].append(c)
            continue
        if kind == "완료":
            if x["done"]:
                continue
            if not ev or ev in ("-", "없음", "완료"):
                cnt["무증거"] += 1
                lists["무증거"].append(c)
                continue
            if wl.FAIL_MARK.search(ev) or (c == gate_c and not wl.PASS_MARK.search(ev)):
                cnt["실패증거"] += 1
                lists["실패증거"].append(f"{c} {ev[:80]}")
                continue
            ctx.doc.set_box(x["idx"], True)
            toggled.add(c)
            cnt["토글"] += 1
            for lst in ("blocked", "delegated"):
                if c in ctx.state[lst]:
                    ctx.state[lst].remove(c)
            ctx.state["deferred"].pop(c, None)
        elif kind == "보류":
            ctx.state["deferred"][c] = ctx.doc.expand(wl.BT.findall(ev)[0] if wl.BT.findall(ev) else ev, ctx.root)
            cnt["보류"] += 1
        elif kind == "위임":
            if c not in ctx.state["delegated"]:
                ctx.state["delegated"].append(c)
            cnt["위임"] += 1
        elif kind == "막힘":
            if c not in ctx.state["blocked"]:
                ctx.state["blocked"].append(c)
            line = f"- [ ] `{c}` 막힘 · {ev}"
            if not any(l.startswith(f"- [ ] `{c}` 막힘") for l in ctx.doc.lines):
                notes["추가 항목"].append(line)
            cnt["막힘"] += 1
            lists["막힘"].append(f"{c} {ev[:90]}")
    for x in ctx.doc.add_items():
        mm = re.match(r"^`([\w.:]+)` 막힘", x["text"])
        if mm and not x["done"] and (mm.group(1) in toggled or (cmap.get(mm.group(1)) or {}).get("done")):
            ctx.doc.set_box(x["idx"], True)
    ctx.doc.rollup_all()
    for sec, rows in notes.items():
        rows = [r for r in dict.fromkeys(rows) if not ctx.doc.has_line(r)]
        if sec == "추가 항목":
            ctx.doc.append("추가 항목", rows)
        else:
            ctx.doc.append("참고", rows, sub=sec)
    ctx.doc.save()
    ctx.reload()
    outside = []
    if run:
        mine = ctx.nodes[nid]["paths"] if nid in ctx.nodes else list(ctx.state["deferred"].values()) + ctx.state["add_paths"]
        other = [p for r in ctx.nodes if r != nid for p in ctx.nodes[r]["paths"]]
        for p in git_changed(ctx):
            if p in run.get("snapshot", []) or p == ctx.rel or wl.path_in(p, mine) or wl.path_in(p, other):
                continue
            outside.append(p)
    if finished and not a.keep:
        ctx.state["running"].pop(nid, None)
    open_left = []
    if nid in ctx.nodes:
        held = set(ctx.state["blocked"]) | set(ctx.state["deferred"]) | set(ctx.state["delegated"])
        open_left = [x["coord"] for x in ctx.doc.leaves(nid) if not x["done"] and x["coord"] not in held]
    gate_now = ctx.doc.gate(nid) if nid in ctx.nodes else None
    rec_fail = []
    if gate_now and gate_now["done"] and gate_c in toggled and not a.no_reconcile:
        for r in reconcile(ctx, nid):
            print(f"완료 조건 {r['id']} {'통과' if r['ok'] else '불일치'} · exit={r['rc']} · {r['last'][:100]}")
            if not r["ok"]:
                rec_fail.append(r)
        if rec_fail:
            ctx.doc.set_box(gate_now["idx"], False)
            ctx.doc.rollup_all()
            ctx.doc.append("추가 항목", [f"- [ ] `{r['id']}` 완료 조건 불일치 · 판정 `{r['cmd']}` 마지막 줄 `{r['last'][:80]}` · 출처 `{nid}`"
                                      for r in rec_fail])
            ctx.doc.save()
            ctx.reload()
    ctx.save()
    gtxt = "[x]" if gate_now and ctx.doc.gate(nid)["done"] else "[ ]"
    print(f"{nid} 적용 · 새 줄 {len([l for l in new if l.strip()])} · 토글 {cnt['토글']} · 무증거 {cnt['무증거']} · 실패증거 {cnt['실패증거']} · "
          f"보류 {cnt['보류']} · 위임 {cnt['위임']} · 막힘 {cnt['막힘']} · 범위밖좌표 {cnt['범위밖좌표']} · 해석불가 {cnt['해석불가']} · 게이트 {gtxt}")
    for k in ("무증거", "실패증거", "막힘", "범위밖좌표"):
        if lists[k]:
            print(f"  {k} {' / '.join(lists[k][:8])}{' 외' if len(lists[k]) > 8 else ''}")
    if finished and open_left:
        print(f"  미보고 {' '.join(open_left[:15])}{' 외' if len(open_left) > 15 else ''}")
    if outside:
        print(f"  범위 밖 변경 {' '.join(outside[:10])}")
    added = {k: len(v) for k, v in notes.items() if v}
    if added:
        print("  기록 " + " · ".join(f"{k} +{n}" for k, n in added.items()))
    print(f"  에이전트 {'종료 보고 수신' if finished else '보고 진행 중'}")
    print_ready(ctx)


def commit_mode(ctx):
    v = ctx.doc.const("커밋") or ""
    rules = "\n".join(l for l in section_lines(ctx.doc, "실행 규칙") if "커밋" in l)
    if re.search(r"(^|[\s`])/commit\b", v) or (not v and re.search(r"(^|[\s`])/commit\b", rules)):
        return "skill"
    return "none" if strip_all(v).startswith(NO_VALUE) else "git"


def plan_commit(ctx, globs):
    changed = git_changed(ctx)
    targets = [p for p in changed if wl.path_in(p, globs)]
    if targets:
        ign = ctx.repo.git("check-ignore", "--stdin", inp="\n".join(targets)) or ""
        ignored = set(ign.split("\n"))
        targets = [p for p in targets if p not in ignored]
    if ctx.rel in changed:
        targets.append(ctx.rel)
    return sorted(set(targets))


def do_commit(ctx, targets, msg):
    staged = [p for p in (ctx.repo.git("diff", "--cached", "--name-only") or "").split("\n") if p]
    foreign = [p for p in staged if p not in targets]
    if foreign:
        ctx.repo.git("restore", "--staged", "--", *foreign)
        print(f"스테이징 해제 (다른 노드 몫) {' '.join(foreign[:10])}")
    r = subprocess.run(["git", "-C", ctx.root, "add", "-A", "--", *targets], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"git add 실패: {r.stderr.strip()[:300]}")
    cached = set(p for p in (ctx.repo.git("diff", "--cached", "--name-only") or "").split("\n") if p)
    extra = cached - set(targets)
    if extra:
        ctx.repo.git("restore", "--staged", "--", *extra)
        sys.exit(f"예상 밖 스테이징 {sorted(extra)[:5]} · 커밋 중단")
    if not cached:
        print("커밋할 변경 없음")
        return None
    fd, tmp = tempfile.mkstemp(suffix=".txt")
    with io.open(fd, "w", encoding="utf-8") as f:
        f.write(msg.rstrip("\n") + "\n")
    r = subprocess.run(["git", "-C", ctx.root, "commit", "-F", tmp], capture_output=True, text=True)
    os.unlink(tmp)
    if r.returncode != 0:
        sys.exit(f"git commit 실패: {(r.stderr or r.stdout).strip()[-400:]}")
    line = (ctx.repo.git("log", "--oneline", "-1") or "").strip()
    print(f"커밋 {line}")
    return line.split(" ")[0]


def cmd_commit(a):
    ctx = Ctx(a.worklist)
    nid = a.id
    if nid in ctx.nodes:
        g = ctx.doc.gate(nid)
        if not g or not g["done"]:
            sys.exit(f"`{nid}` 게이트가 [ ] 라 커밋하지 않음")
        globs = a.paths or ctx.nodes[nid]["paths"]
    elif nid == "SHARED":
        globs = a.paths or sorted(set(ctx.state["deferred"].values()) | set(ctx.state.get("shared_done", [])))
    else:
        globs = a.paths or ctx.state["add_paths"]
    targets = plan_commit(ctx, globs or [])
    if not targets:
        print("커밋할 변경 없음")
        return
    mode = commit_mode(ctx)
    print(f"커밋 방식 {mode} · 대상 {len(targets)}개")
    for p in targets[:40]:
        print(f"  {p}")
    if mode != "git" or not a.run:
        if mode == "skill":
            print("설계 상수의 커밋 방식이 스킬 경유라 직접 커밋하지 않음 · 위 경로로 해당 스킬을 실행")
        elif mode == "none":
            print("설계 상수가 커밋하지 않음으로 지정")
        return
    if not a.message:
        sys.exit("-m 커밋 메시지 필요")
    sha = do_commit(ctx, targets, a.message)
    if sha:
        ctx.state["commits"][nid] = sha
        mine = [c for c in ctx.state["delegated"] if c.startswith(nid + ":")]
        cmap = coord_map(ctx)
        for c in mine:
            if c in cmap:
                ctx.doc.set_box(cmap[c]["idx"], True)
            ctx.state["delegated"].remove(c)
        if mine:
            ctx.doc.rollup_all()
            ctx.doc.save()
            print(f"위임 커밋 항목 토글 {' '.join(mine)}")
        ctx.save()


def cmd_reconcile(a):
    ctx = Ctx(a.worklist)
    res = reconcile(ctx, None if a.all or not a.id else a.id)
    for r in res:
        print(f"{r['id']} {'통과' if r['ok'] else '불일치'} · exit={r['rc']} · 기대 {r['expect']} · {r['last'][:100]}")
    if not res:
        print("판정할 완료 조건 없음")


def cmd_unblock(a):
    ctx = Ctx(a.worklist)
    t = a.target
    for lst in ("blocked", "delegated"):
        ctx.state[lst] = [c for c in ctx.state[lst] if not (c == t or c.startswith(t + ":"))]
    for c in [c for c in ctx.state["deferred"] if c == t or c.startswith(t + ":")]:
        ctx.state["deferred"].pop(c)
    ctx.save()
    print_ready(ctx)


def cmd_release(a):
    ctx = Ctx(a.worklist)
    ctx.state["running"].pop(a.id, None)
    ctx.save()
    print_ready(ctx)


def leftover(ctx):
    rows = []
    for k, v in ctx.nodes.items():
        for x in ctx.doc.leaves(k, v):
            if not x["done"]:
                tag = "막힘" if x["coord"] in ctx.state["blocked"] else "보류" if x["coord"] in ctx.state["deferred"] else \
                    "위임" if x["coord"] in ctx.state["delegated"] else "미완"
                rows.append((x["coord"], tag, x["text"][:70]))
    for x in ctx.doc.add_items():
        if not x["done"] and (x["kind"] == "child" or x["kids"] == 0):
            rows.append((x["coord"], "추가", x["text"][:70]))
    return rows


def cmd_leftover(a):
    ctx = Ctx(a.worklist)
    rows = leftover(ctx)
    print(f"남은 {len(rows)}")
    for c, tag, t in rows:
        print(f"  {c:<10} {tag}  {t}")


def row_cmd(ctx, label):
    v = ctx.doc.const(label)
    if v is None or strip_all(v).startswith(NO_VALUE):
        return []
    return wl.BT.findall(v)


def strip_all(s):
    return wl.strip_ticks(s).strip()


def report_evidence(ctx, nid):
    rp = os.path.join(ctx.E, "reports", f"{nid}.txt")
    out = []
    if os.path.isfile(rp):
        for l in io.open(rp, encoding="utf-8"):
            p = [x.strip() for x in re.split(r"\s*\|\s*", l.strip())]
            if p and p[0] == "완료" and len(p) >= 3:
                out.append((norm_coord(p[1], nid), " | ".join(p[2:])))
    return out


def cell(s):
    return re.sub(r"\s*\|\s*", " · ", s or "")


def cmd_finish(a):
    ctx = Ctx(a.worklist)
    rows = leftover(ctx)
    gates_open = [k for k in ctx.nodes if not (ctx.doc.gate(k) or {}).get("done")]
    if rows and not a.allow_open:
        print(f"남은 {len(rows)} · 처리하거나 항목마다 사용자 판정을 받은 뒤 --allow-open")
        for c, tag, t in rows[:30]:
            print(f"  {c:<10} {tag}  {t}")
        sys.exit(2)
    rec = reconcile(ctx)
    for r in rec:
        print(f"완료 조건 {r['id']} {'통과' if r['ok'] else '불일치'} · {r['last'][:90]}")
    push, deploy, checks = row_cmd(ctx, "푸시")[:1], row_cmd(ctx, "배포")[:1], row_cmd(ctx, "배포 확인")
    mode = commit_mode(ctx)
    print(f"커밋 방식 {mode} · 푸시 {push or '안 함'} · 배포 {deploy or '없음'} · 배포 확인 {checks or '없음'}")
    if not a.run:
        print("--run 으로 실행")
        return
    logd = os.path.join(ctx.E, "logs", "finish")
    os.makedirs(logd, exist_ok=True)
    trailer = ("\n\n" + a.trailer) if a.trailer else ""
    steps = {}
    if mode == "git" and ctx.rel in git_changed(ctx):
        do_commit(ctx, [ctx.rel], f"docs(worklist): {a.slug or '작업지시서'} 진행 기록을 갱신한다{trailer}")
    leftover_changes = [p for p in git_changed(ctx) if any(wl.path_in(p, v["paths"]) for v in ctx.nodes.values())]
    if leftover_changes:
        print(f"미커밋 변경 {' '.join(leftover_changes[:10])} · 푸시 전 해당 노드 commit 필요")
        steps["푸시"] = ("보류", "미커밋 변경 존재")
        push = []
    stray = [p for p in git_changed(ctx) if p != ctx.rel and not any(wl.path_in(p, v["paths"]) for v in ctx.nodes.values())]
    if stray:
        print(f"쓰기 경로 밖 미커밋 변경 {' '.join(stray[:10])} · 작업 산출물이면 해당 노드로 commit, 아니면 그대로 둠")
    base = wl.HEX40.search(ctx.doc.const("분기 기준") or "")
    for label, cmds, tmo in (("푸시", push, 300), ("배포", deploy, 1800)):
        for cmd in cmds:
            rc, tail = run_sh(ctx, cmd, os.path.join(logd, f"{label}.log"), tmo)
            full = io.open(os.path.join(logd, f"{label}.log"), encoding="utf-8", errors="replace").read()
            if label == "푸시" and rc != 0 and re.search(r"rejected|fetch first|non-fast-forward", full):
                args = [w for w in cmd.split()[2:] if not w.startswith("-")]
                branch = (ctx.repo.git("branch", "--show-current") or "").strip()
                remote, ref = (args + ["origin", branch])[:2] if args else ("origin", branch)
                prc, ptail = run_sh(ctx, f"git pull --rebase {remote} {ref}", os.path.join(logd, "pull.log"), 300)
                print(f"푸시 거부 → `git pull --rebase {remote} {ref}` exit={prc}")
                rc, tail = run_sh(ctx, cmd, os.path.join(logd, f"{label}.log"), tmo)
            steps[label] = ("exit=%d" % rc, tail[-1] if tail else "")
            print(f"{label} `{cmd}` exit={rc} · {(tail[-1] if tail else '')[:100]}")
    chk = []
    for n, cmd in enumerate(checks):
        rc, tail = run_sh(ctx, cmd, os.path.join(logd, f"check{n}.log"))
        chk.append((cmd, rc, tail[-1] if tail else ""))
        print(f"배포 확인 `{cmd}` exit={rc} · {(tail[-1] if tail else '')[:100]}")
    fail = [r for r in rec if not r["ok"]] or gates_open or any(v[0] not in ("exit=0", "보류") for v in steps.values()) \
        or any(rc != 0 for _, rc, _ in chk)
    rows = leftover(ctx)
    verdict = "NEEDS_WORK" if fail else "CONDITIONAL" if rows or "푸시" in steps and steps["푸시"][0] == "보류" else "PASS"
    head = (ctx.repo.git("rev-parse", "--short", "HEAD") or "").strip()
    rng = f"`{base.group(0)[:8]}..{head}`" if base else f"`{head}`"
    n_commits = (ctx.repo.git("rev-list", "--count", f"{base.group(0)}..HEAD") or "").strip() if base else "?"
    last_node = next(reversed(ctx.nodes)) if ctx.nodes else None
    sec = [f"### {now()} 실행", "", "| 항목 | 값 |", "|---|---|", f"| 커밋 범위 | {rng} ({n_commits}건) |",
           f"| 푸시 | {cell(' · '.join(x for x in steps.get('푸시', ('안 함',)) if x))} |",
           f"| 배포 | {cell(' · '.join(x for x in steps.get('배포', ('없음',)) if x))} |",
           f"| 판정 | {verdict} |", "", "#### 완료 조건", "", "| id | 완료 조건 | 판정 명령 | 마지막 줄 | 판정 |", "|---|---|---|---|---|"]
    sec += [f"| `{r['id']}` | {r['cond']} | `{cell(r['cmd'])}` | `{cell(r['last'][:80])}` | {'통과' if r['ok'] else '불일치'} |" for r in rec] or ["| 없음 | | | | |"]
    sec += ["", "#### 최종 게이트 증거", "", "| 좌표 | 마지막 출력 줄 |", "|---|---|"]
    ev = report_evidence(ctx, last_node) if last_node else []
    sec += [f"| `{c}` | `{cell(e[:100])}` |" for c, e in ev] or ["| 없음 | |"]
    if chk:
        sec += ["", "#### 배포 확인", "", "| 명령 | 결과 |", "|---|---|"] + [f"| `{cell(c)}` | exit={rc} · `{cell(t[:80])}` |" for c, rc, t in chk]
    rec_b = ctx.doc.subsection("참고", "실측 기록")
    base_lines = [l for l in ctx.doc.lines[rec_b[0] + 1:rec_b[1]] if "기준선" in l] if rec_b else []
    sec += ["", "#### 기준선", ""] + (base_lines or ["- 없음"])
    sec += ["", "#### 커밋", "", "| 노드 | 커밋 |", "|---|---|"] + [f"| `{k}` | `{v}` |" for k, v in ctx.state["commits"].items()]
    sec += ["", "#### 미해소", ""] + ([f"- `{c}` {tag} · {t}" for c, tag, t in rows] or ["- 없음"])
    ctx.doc.append("테스트 및 검증 결과", sec)
    ctx.doc.save()
    print(f"판정 {verdict} · 기록 `## 테스트 및 검증 결과`")
    if mode == "git":
        do_commit(ctx, [ctx.rel], f"docs(worklist): {a.slug or '작업지시서'} 검증 결과를 기록한다{trailer}")
        if push and steps.get("푸시", ("",))[0] == "exit=0":
            rc, tail = run_sh(ctx, push[0], os.path.join(logd, "푸시2.log"), 300)
            print(f"기록 푸시 exit={rc} · {(tail[-1] if tail else '')[:100]}")


def main():
    ap = argparse.ArgumentParser(prog="orch.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init")
    s.add_argument("worklist")
    s.add_argument("--slots", type=int)
    s.add_argument("--model", choices=wl.MODELS)
    s.set_defaults(fn=cmd_init)
    s = sub.add_parser("ready")
    s.add_argument("worklist")
    s.set_defaults(fn=cmd_ready)
    s = sub.add_parser("brief")
    s.add_argument("worklist")
    s.add_argument("id")
    s.add_argument("--note")
    s.add_argument("--allow")
    s.add_argument("--model", choices=wl.MODELS)
    s.add_argument("--items")
    s.set_defaults(fn=cmd_brief)
    s = sub.add_parser("apply")
    s.add_argument("worklist")
    s.add_argument("id")
    s.add_argument("--keep", action="store_true")
    s.add_argument("--no-reconcile", action="store_true")
    s.set_defaults(fn=cmd_apply)
    s = sub.add_parser("commit")
    s.add_argument("worklist")
    s.add_argument("id")
    s.add_argument("-m", "--message")
    s.add_argument("--run", action="store_true")
    s.add_argument("--paths", nargs="*")
    s.set_defaults(fn=cmd_commit)
    s = sub.add_parser("reconcile")
    s.add_argument("worklist")
    s.add_argument("id", nargs="?")
    s.add_argument("--all", action="store_true")
    s.set_defaults(fn=cmd_reconcile)
    s = sub.add_parser("unblock")
    s.add_argument("worklist")
    s.add_argument("target")
    s.set_defaults(fn=cmd_unblock)
    s = sub.add_parser("release")
    s.add_argument("worklist")
    s.add_argument("id")
    s.set_defaults(fn=cmd_release)
    s = sub.add_parser("leftover")
    s.add_argument("worklist")
    s.set_defaults(fn=cmd_leftover)
    s = sub.add_parser("finish")
    s.add_argument("worklist")
    s.add_argument("--run", action="store_true")
    s.add_argument("--allow-open", action="store_true")
    s.add_argument("--slug")
    s.add_argument("--trailer")
    s.set_defaults(fn=cmd_finish)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
