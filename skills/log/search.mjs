#!/usr/bin/env node
/**
 * /log 검색 엔진
 *
 * 두 개의 소스를 함께 뒤진다.
 *   1) 구조화 로그  ~/.claude/logs/{prompts,turns}.jsonl   — 훅이 남긴 메타(파일 변경, 토큰, 도구, 결과)
 *   2) 세션 트랜스크립트  ~/.claude[-계정]/projects 아래 jsonl   — 전체 대화 원문. 로그보다 과거까지 남아 있다.
 *
 * 사용법은 `node search.mjs --help`.
 * 출력은 사람이 읽는 텍스트가 기본, `--json`이면 구조화.
 */

import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import readline from 'node:readline';
import { spawn, spawnSync } from 'node:child_process';

const HOME = os.homedir();
const LOG_DIR = process.env.CLAUDE_LOG_DIR || path.join(HOME, '.claude', 'logs');
const PROMPTS = path.join(LOG_DIR, 'prompts.jsonl');
const TURNS = path.join(LOG_DIR, 'turns.jsonl');
const WORKLOG = path.join(LOG_DIR, 'worklog');
// archive-transcripts.sh 가 14일 지난 대화를 <YYYY-MM>/<프로젝트>/<세션>.jsonl.zst 로 옮기는 위치 기준
const ARCHIVE_DIR = process.env.CLAUDE_TRANSCRIPT_ARCHIVE || path.join(HOME, '.claude-backups', 'transcripts');

function openTranscript(p) {
  if (!p.endsWith('.zst')) return fs.createReadStream(p, { encoding: 'utf8' });
  const child = spawn('zstd', ['-dcq', p], { stdio: ['ignore', 'pipe', 'ignore'] });
  child.on('error', () => child.stdout.destroy());
  child.stdout.setEncoding('utf8');
  return child.stdout;
}

// ─────────────────────────────────────────────────────────── 인자 파싱

const HELP = `
/log 검색 엔진 — 과거 세션에서 작업 기록을 찾는다.

  node search.mjs <질의어...> [옵션]

모드
  (기본)                 질의어로 로그 + 트랜스크립트 통합 검색
  --recent [n]           최근 턴 타임라인 (기본 15)
  --session <id>         한 세션의 전체 흐름 (프롬프트 + 응답 요지 + 파일)
  --session <id> --full  그 세션 전문 덤프 (프롬프트/응답 전체 텍스트)
  --turn <prompt_id>     구조화 로그의 특정 턴 전문
  --files <패턴>         파일 경로로 검색 — "이 파일 언제 건드렸나"
  --images [질의어]      이미지가 붙은 턴만 검색
  --sessions             세션 목록(제목·기간·프로젝트)만 나열

필터
  --project <부분일치>   --account <default|team|member>
  --since <7d|3h|YYYY-MM-DD>   --until <YYYY-MM-DD>
  --branch <부분일치>    --model <부분일치>

동작
  --limit <n>            결과 개수 (기본 8)
  --any                  OR 매칭 강제 (기본은 AND 우선, 0건이면 자동 OR)
  --logs-only            구조화 로그만
  --transcript-only      트랜스크립트만
  --max-files <n>        트랜스크립트 파싱 상한 (기본 120)
  --context <n>          스니펫 길이 (기본 260자)
  --json                 JSON 출력
`.trim();

function parseArgs(argv) {
  const o = {
    query: [], limit: 8, any: false, json: false, mode: 'search',
    project: null, account: null, since: null, until: null, branch: null, model: null,
    logsOnly: false, transcriptOnly: false, maxFiles: 120, context: 260, allTurns: false,
    session: null, full: false, turn: null, files: null, images: false, recent: null,
  };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const next = () => argv[++i];
    switch (a) {
      case '-h': case '--help': console.log(HELP); process.exit(0);
      case '--json': o.json = true; break;
      case '--any': o.any = true; break;
      case '--full': o.full = true; break;
      case '--all-turns': o.allTurns = true; break;
      case '--logs-only': o.logsOnly = true; break;
      case '--transcript-only': o.transcriptOnly = true; break;
      case '--limit': o.limit = +next() || 8; break;
      case '--max-files': o.maxFiles = +next() || 120; break;
      case '--context': o.context = +next() || 260; break;
      case '--project': o.project = next(); break;
      case '--account': o.account = next(); break;
      case '--since': o.since = next(); break;
      case '--until': o.until = next(); break;
      case '--branch': o.branch = next(); break;
      case '--model': o.model = next(); break;
      case '--session': o.mode = 'session'; o.session = next(); break;
      case '--turn': o.mode = 'turn'; o.turn = next(); break;
      case '--files': o.mode = 'files'; o.files = next(); break;
      case '--sessions': o.mode = 'sessions'; break;
      case '--images': o.images = true; break;
      case '--recent': {
        o.mode = 'recent';
        const n = argv[i + 1];
        if (n && /^\d+$/.test(n)) { o.recent = +n; i++; } else o.recent = 15;
        break;
      }
      default:
        if (a.startsWith('--')) { /* 모르는 플래그는 무시 */ }
        else o.query.push(a);
    }
  }
  if (o.images && o.mode === 'search') o.mode = 'images';
  return o;
}

// ─────────────────────────────────────────────────────────── 질의 토큰화

// 순수 기능어/추임새만. 의미어는 절대 넣지 않는다.
const STOP = new Set([
  '아', '어', '음', '그', '이', '저', '것', '거', '좀', '왜', '뭐', '뭔', '내', '나', '너',
  '이거', '그거', '저거', '이건', '그건', '여기', '거기', '저기', '이번', '지난',
  '분명히', '분명', '아마', '진짜', '정말', '혹시', '아까', '방금', '예전', '예전에',
  '언젠가', '언제', '언제가', '전에', '그때', '그전', '이전', '최근', '요즘', '어디',
  '했었는데', '했는데', '했던', '했었', '했었나', '했나', '했지', '했음', '한거', '했던거',
  '작업', '관련', '내용', '부분', '것들', '같은데', '같은', '있었', '있었는데', '있던',
  '찾아', '찾아줘', '찾기', '알려줘', '보여줘', '다시', '어떻게', '무엇', '무슨', '어떤',
  '우리', '내가', '나는', '너가', '니가', '제가', '저는', '하고', '하는', '해서', '해줘',
  'the', 'a', 'an', 'of', 'in', 'on', 'at', 'to', 'for', 'and', 'or', 'is', 'was', 'were',
  'did', 'do', 'i', 'we', 'my', 'me', 'that', 'this', 'it', 'about', 'when', 'what', 'how',
]);

// 명사 뒤에 흔히 붙는 조사. 긴 것부터 자른다.
const PARTICLES = [
  '에서의', '에서는', '으로는', '이라고', '라고', '에서', '으로', '까지', '부터', '한테',
  '에게', '보다', '처럼', '마다', '조차', '밖에', '이나', '나마', '이라', '였던', '했던',
  '이랑', '랑', '와', '과', '은', '는', '이', '가', '을', '를', '의', '에', '도', '만', '로',
];

function stripParticle(w) {
  if (!/[가-힣]$/.test(w)) return w;
  for (const p of PARTICLES) {
    if (w.length - p.length >= 2 && w.endsWith(p)) return w.slice(0, -p.length);
  }
  return w;
}

function tokenize(rawQuery) {
  const q = rawQuery.join(' ').trim();
  if (!q) return { tokens: [], raw: '' };
  const phrases = [];
  for (const m of q.matchAll(/"([^"]+)"|'([^']+)'|`([^`]+)`/g)) {
    const v = (m[1] ?? m[2] ?? m[3]).trim();
    if (v) phrases.push(v);
  }
  const rest = q.replace(/"[^"]+"|'[^']+'|`[^`]+`/g, ' ');
  const words = rest
    .split(/[\s,、·"'()[\]{}<>?!。]+/)
    .map((w) => w.trim())
    .filter(Boolean);

  const kept = [];
  const dropped = [];
  for (const w of words) {
    const lower = w.toLowerCase();
    if (STOP.has(lower)) { dropped.push(w); continue; }
    const s = stripParticle(w);
    const sl = s.toLowerCase();
    if (STOP.has(sl)) { dropped.push(w); continue; }
    if (s.length < 2) { dropped.push(w); continue; }
    kept.push(s);
  }
  let tokens = [...new Set([...phrases, ...kept])];
  // 전부 걸러졌으면 불용어라도 되살린다(질의가 통째로 기능어인 경우).
  if (tokens.length === 0 && dropped.length) {
    tokens = [...new Set(dropped.filter((w) => w.length >= 2))];
  }
  return { tokens, raw: q, dropped };
}

// ─────────────────────────────────────────────────────────── 유틸

function readJsonl(file) {
  if (!fs.existsSync(file)) return [];
  const out = [];
  for (const line of fs.readFileSync(file, 'utf8').split('\n')) {
    const t = line.trim();
    if (!t) continue;
    try { out.push(JSON.parse(t)); } catch { /* 손상 라인 무시 */ }
  }
  return out;
}

function parseSince(v) {
  if (!v) return null;
  const m = /^(\d+)\s*([dhwm])$/i.exec(v.trim());
  if (m) {
    const n = +m[1];
    const unit = m[2].toLowerCase();
    const ms = unit === 'h' ? 36e5 : unit === 'd' ? 864e5 : unit === 'w' ? 6048e5 : 2592e6;
    return new Date(Date.now() - n * ms);
  }
  const d = new Date(v.length <= 10 ? `${v}T00:00:00` : v);
  return isNaN(+d) ? null : d;
}

function parseUntil(v) {
  if (!v) return null;
  const d = new Date(v.length <= 10 ? `${v}T23:59:59` : v);
  return isNaN(+d) ? null : d;
}

const tilde = (p) => (p && p.startsWith(HOME) ? '~' + p.slice(HOME.length) : p);
const expand = (p) => (p && p.startsWith('~') ? path.join(HOME, p.slice(1)) : p);

function fmtTime(iso) {
  if (!iso) return '?';
  const d = new Date(iso);
  if (isNaN(+d)) return String(iso).slice(0, 16);
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** 그 시각의 사람용 작업 로그(worklog/YYYY-MM-DD.md) 경로. 없으면 null. */
function worklogFor(iso) {
  const d = new Date(iso || 0);
  if (isNaN(+d)) return null;
  const p = (n) => String(n).padStart(2, '0');
  const f = path.join(WORKLOG, `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}.md`);
  return fs.existsSync(f) ? f : null;
}

function oneLine(s, n) {
  if (!s) return '';
  const t = String(s).replace(/\s+/g, ' ').trim();
  return t.length > n ? t.slice(0, n) + '…' : t;
}

function textOf(content) {
  if (!content) return '';
  if (typeof content === 'string') return content;
  if (!Array.isArray(content)) return '';
  const parts = [];
  for (const c of content) {
    if (!c || typeof c !== 'object') continue;
    if (c.type === 'text' && c.text) parts.push(c.text);
  }
  return parts.join('\n');
}

// 세션을 끊는 시스템성 명령. 발화로 세지 않는다.
const SYSTEM_COMMANDS = new Set(['/clear', '/compact', '/resume', '/exit', '/quit', '/cost', '/status', '/doctor']);

/**
 * 트랜스크립트의 user 라인에서 "실제 사용자 발화"만 뽑는다. 없으면 null.
 * 슬래시 명령은 <command-name>/qa</command-name> 형태로 들어오므로 `/qa 인자`로 복원한다.
 * (promptSource로 판별하면 슬래시 턴이 통째로 사라진다 — 로그 규칙과 같은 함정)
 */
function normalizeUserText(raw) {
  if (!raw) return null;
  let t = String(raw);
  const cmd = /<command-name>([^<]*)<\/command-name>/.exec(t);
  if (cmd) {
    const name = cmd[1].trim();
    if (!name || SYSTEM_COMMANDS.has(name)) return null;
    const args = /<command-args>([\s\S]*?)<\/command-args>/.exec(t);
    return `${name} ${args ? args[1].trim() : ''}`.trim();
  }
  t = t
    .replace(/<system-reminder>[\s\S]*?<\/system-reminder>/g, ' ')
    .replace(/<local-command-caveat>[\s\S]*?<\/local-command-caveat>/g, ' ')
    .replace(/<local-command-(stdout|stderr)>[\s\S]*?<\/local-command-\1>/g, ' ')
    .replace(/<user-prompt-submit-hook>[\s\S]*?<\/user-prompt-submit-hook>/g, ' ')
    .replace(/<(bash-input|bash-stdout|bash-stderr)>[\s\S]*?<\/\1>/g, ' ')
    .replace(/<command-(message|args)>[\s\S]*?<\/command-\1>/g, ' ')
    .trim();
  if (!t) return null;
  if (/^\[Request interrupted/.test(t)) return null;
  if (/^(Caveat:|<)/.test(t) && t.length < 200) return null;
  return t;
}

/** tool_use 입력에서 "실제로 건드린 파일"만. Grep의 디렉토리 경로 등은 제외. */
function toolFilePath(name, inp) {
  const fp = inp.file_path || inp.notebook_path;
  if (fp) return String(fp);
  if (name === 'Read' && inp.path) return String(inp.path);
  return null;
}

// ─────────────────────────────────────────────────────────── 계정 / 트랜스크립트 위치

function configDirs() {
  const dirs = [];
  for (const name of fs.readdirSync(HOME)) {
    if (name !== '.claude' && !name.startsWith('.claude-')) continue;
    const projects = path.join(HOME, name, 'projects');
    if (!fs.existsSync(projects)) continue;
    dirs.push({
      slug: name === '.claude' ? 'default' : name.slice('.claude-'.length),
      dir: path.join(HOME, name),
      projects,
    });
  }
  if (fs.existsSync(ARCHIVE_DIR)) dirs.push({ slug: 'archive', dir: ARCHIVE_DIR, projects: ARCHIVE_DIR, archive: true });
  return dirs;
}

function archivedFiles(acc, files) {
  let months = [];
  try { months = fs.readdirSync(acc.projects); } catch { return; }
  for (const m of months) {
    let projectDirs = [];
    try { projectDirs = fs.readdirSync(path.join(acc.projects, m)); } catch { continue; }
    for (const pd of projectDirs) {
      const full = path.join(acc.projects, m, pd);
      let entries = [];
      try { entries = fs.readdirSync(full); } catch { continue; }
      for (const f of entries) {
        if (!f.endsWith('.jsonl.zst')) continue;
        const fp = path.join(full, f);
        let st;
        try { st = fs.statSync(fp); } catch { continue; }
        files.push({ path: fp, mtime: st.mtimeMs, size: st.size, account: acc.slug, sessionId: f.replace(/\.jsonl\.zst$/, '') });
      }
    }
  }
}

function transcriptFiles(accounts) {
  const files = [];
  for (const acc of accounts) {
    if (acc.archive) { archivedFiles(acc, files); continue; }
    let projectDirs = [];
    try { projectDirs = fs.readdirSync(acc.projects); } catch { continue; }
    for (const pd of projectDirs) {
      const full = path.join(acc.projects, pd);
      let entries = [];
      try { entries = fs.readdirSync(full); } catch { continue; }
      for (const f of entries) {
        if (!f.endsWith('.jsonl')) continue;
        const fp = path.join(full, f);
        let st;
        try { st = fs.statSync(fp); } catch { continue; }
        files.push({ path: fp, mtime: st.mtimeMs, size: st.size, account: acc.slug, sessionId: f.replace(/\.jsonl$/, '') });
      }
    }
  }
  return files;
}

// ─────────────────────────────────────────────────────────── 매칭 / 점수

function hits(haystack, token) {
  if (!haystack) return false;
  return haystack.toLowerCase().includes(token.toLowerCase());
}

/**
 * 필드별 가중치를 두고 토큰마다 최고 가중치를 더한다.
 * 모든 토큰이 걸리면 AND 보너스.
 */
function scoreFields(tokens, fields) {
  let total = 0;
  let matched = 0;
  const where = new Set();
  for (const tk of tokens) {
    let best = 0;
    for (const f of fields) {
      if (!f.v) continue;
      if (hits(f.v, tk)) {
        if (f.w > best) best = f.w;
        where.add(f.name);
      }
    }
    if (best > 0) { total += best; matched++; }
  }
  if (matched === 0) return { score: 0, matched: 0, where: [] };
  const andBonus = matched === tokens.length && tokens.length > 1 ? 1.6 : 1;
  return { score: total * andBonus, matched, where: [...where] };
}

function recencyBonus(iso) {
  const t = Date.parse(iso);
  if (!t) return 0;
  const days = (Date.now() - t) / 864e5;
  if (days < 1) return 3;
  if (days < 7) return 2;
  if (days < 30) return 1;
  return 0;
}

// ─────────────────────────────────────────────────────────── 소스 1: 구조화 로그

function loadStructured() {
  const prompts = readJsonl(PROMPTS);
  const turns = readJsonl(TURNS);
  const turnByPrompt = new Map();
  for (const t of turns) {
    const key = t.prompt_id || t.prompt_uuid;
    if (key) turnByPrompt.set(key, t);
  }
  const records = [];
  const usedTurns = new Set();
  for (const p of prompts) {
    const pid = p.hook_extra?.prompt_id || p.prompt_uuid;
    const t = pid ? turnByPrompt.get(pid) : null;
    if (t) usedTurns.add(pid);
    records.push(makeLogRecord(p, t, pid));
  }
  // 프롬프트 없이 턴만 있는 경우(로깅 시작 경계)도 살린다.
  for (const t of turns) {
    const key = t.prompt_id || t.prompt_uuid;
    if (key && usedTurns.has(key)) continue;
    records.push(makeLogRecord(null, t, key));
  }
  records.sort((a, b) => Date.parse(b.ts || 0) - Date.parse(a.ts || 0));
  return records;
}

function makeLogRecord(p, t, pid) {
  const src = p || t;
  const files = (t?.files || []).map((f) => f.path).filter(Boolean);
  const tools = (t?.tools || []).map(String);
  return {
    kind: 'log',
    ts: src?.ts || null,
    ts_local: src?.ts_local || null,
    session: src?.session_id || null,
    prompt_id: pid || null,
    project: src?.project || null,
    account: src?.account_slug || src?.account?.slug || null,
    cwd: src?.cwd || null,
    branch: src?.git?.branch || null,
    model: t?.model || src?.model || null,
    effort: src?.effort || null,
    duration_ms: t?.duration_ms ?? null,
    usage: t?.usage || null,
    prompt: p?.prompt ?? t?.prompt ?? '',
    result: t?.result || '',
    tools,
    tool_counts: t?.tool_counts || null,
    files: t?.files || [],
    filePaths: files,
    diagnostics: t?.diagnostics || [],
    notes: t?.notes || [],
    denials: t?.denials || [],
    agents: t?.agents || [],
    interrupted: t?.interrupted || false,
    attachments: p?.attachments || t?.attachments || [],
    transcript: src?.transcript_path || null,
    slash: p?.prompt_meta?.slash_command || null,
    hasTurn: !!t,
  };
}

function scoreLogRecord(r, tokens) {
  const fields = [
    { name: 'prompt', v: r.prompt, w: 10 },
    { name: 'result', v: r.result, w: 8 },
    { name: 'files', v: r.filePaths.join('\n'), w: 12 },
    { name: 'tools', v: r.tools.join('\n'), w: 4 },
    { name: 'project', v: r.project, w: 6 },
    { name: 'branch', v: r.branch, w: 4 },
    { name: 'cwd', v: r.cwd, w: 3 },
    { name: 'notes', v: JSON.stringify(r.notes || []), w: 3 },
    { name: 'diag', v: (r.diagnostics || []).map((d) => d.path).join('\n'), w: 3 },
    { name: 'agents', v: JSON.stringify(r.agents || []), w: 3 },
    { name: 'slash', v: r.slash, w: 5 },
  ];
  const s = scoreFields(tokens, fields);
  if (!s.score) return s;
  return { ...s, score: s.score + recencyBonus(r.ts) };
}

// ─────────────────────────────────────────────────────────── 소스 2: 트랜스크립트

/**
 * rg로 후보 트랜스크립트를 추리고 파일별 매칭 밀도까지 매긴다.
 * 상한(--max-files)에 걸려 잘라낼 때 최신순으로만 자르면 정작 오래된 기록이 사라지므로,
 * "몇 개 토큰이 / 몇 번 걸렸는지"로 먼저 줄을 세운다.
 * 반환: Map<파일경로, {tokensHit, count}> — rg가 없으면 null(전체 파싱 폴백).
 */
function rgFilter(tokens, dirs, useAnd) {
  if (!tokens.length) return null;
  // 변별력 높은(긴) 토큰 최대 3개만 프리필터에 쓴다. 나머지는 파싱 단계에서 점수화된다.
  const probes = [...tokens].sort((a, b) => b.length - a.length).slice(0, 3);
  const rank = new Map();
  for (const tk of probes) {
    const res = spawnSync('rg', ['-c', '-i', '-F', '-z', '--no-messages', '-g', '*.jsonl', '-g', '*.jsonl.zst', tk, ...dirs], {
      encoding: 'utf8', maxBuffer: 64 * 1024 * 1024,
    });
    if (res.error) return null;
    for (const line of (res.stdout || '').split('\n')) {
      const i = line.lastIndexOf(':');
      if (i < 0) continue;
      const file = line.slice(0, i).trim();
      const n = +line.slice(i + 1) || 0;
      if (!file) continue;
      const e = rank.get(file) || { tokensHit: 0, count: 0 };
      e.tokensHit++; e.count += n;
      rank.set(file, e);
    }
  }
  if (useAnd && probes.length > 1) {
    for (const [f, e] of rank) if (e.tokensHit < probes.length) rank.delete(f);
  }
  return rank;
}

/** 트랜스크립트 한 파일을 스트리밍으로 읽어 턴 단위 히트를 뽑는다. */
async function scanTranscript(file, tokens, opt) {
  const rl = readline.createInterface({
    input: openTranscript(file.path),
    crlfDelay: Infinity,
  });

  const meta = { title: null, cwd: null, branch: null, version: null, first: null, last: null, sessionId: file.sessionId };
  let cur = null;            // 진행 중인 턴 { ts, prompt, replies[], tools[], files:Set }
  const turns = [];

  const flush = () => { if (cur && (cur.prompt || cur.replies.length)) turns.push(cur); cur = null; };

  for await (const line of rl) {
    const t = line.trim();
    if (!t || t[0] !== '{') continue;
    let e;
    try { e = JSON.parse(t); } catch { continue; }

    if (e.type === 'ai-title' && e.aiTitle) { meta.title = e.aiTitle; continue; }
    if (e.cwd && !meta.cwd) meta.cwd = e.cwd;
    if (e.gitBranch && !meta.branch) meta.branch = e.gitBranch;
    if (e.version) meta.version = e.version;
    if (e.timestamp) { if (!meta.first) meta.first = e.timestamp; meta.last = e.timestamp; }

    if (e.type === 'user' && !e.isMeta && !e.isSidechain) {
      const txt = normalizeUserText(textOf(e.message?.content));
      if (txt) {
        flush();
        cur = { ts: e.timestamp, uuid: e.uuid, prompt: txt, replies: [], tools: [], files: new Set(), images: 0 };
        if (Array.isArray(e.message?.content)) {
          cur.images = e.message.content.filter((c) => c?.type === 'image').length;
        }
      }
      continue;
    }

    if (e.type === 'assistant' && !e.isSidechain) {
      if (!cur) cur = { ts: e.timestamp, uuid: e.uuid, prompt: '', replies: [], tools: [], files: new Set(), images: 0 };
      for (const c of e.message?.content || []) {
        if (!c || typeof c !== 'object') continue;
        if (c.type === 'text' && c.text?.trim()) cur.replies.push(c.text);
        else if (c.type === 'tool_use') {
          const inp = c.input || {};
          const fp = toolFilePath(c.name, inp);
          if (fp) cur.files.add(fp);
          const brief = inp.description || inp.command || inp.pattern || inp.prompt || inp.path || fp || '';
          cur.tools.push(`${c.name} ${oneLine(brief, 120)}`.trim());
        }
      }
    }
  }
  flush();

  const results = [];
  for (const tn of turns) {
    const replyText = tn.replies.join('\n');
    const toolText = tn.tools.join('\n');
    const fileText = [...tn.files].join('\n');
    const fields = [
      { name: 'prompt', v: tn.prompt, w: 10 },
      { name: 'reply', v: replyText, w: 8 },
      { name: 'files', v: fileText, w: 11 },
      { name: 'tools', v: toolText, w: 5 },
      { name: 'title', v: meta.title, w: 9 },
      { name: 'cwd', v: meta.cwd, w: 3 },
      { name: 'branch', v: meta.branch, w: 4 },
    ];
    const s = scoreFields(tokens, fields);
    if (!s.score) continue;
    results.push({
      kind: 'transcript',
      ts: tn.ts,
      session: meta.sessionId,
      title: meta.title,
      account: file.account,
      project: meta.cwd ? path.basename(meta.cwd) : null,
      cwd: meta.cwd,
      branch: meta.branch,
      prompt: tn.prompt,
      // 마지막 텍스트 블록이 그 턴의 결론이다(구조화 로그의 result와 같은 기준).
      reply: tn.replies[tn.replies.length - 1] || replyText,
      replyFull: replyText,
      tools: tn.tools,
      filePaths: [...tn.files],
      images: tn.images,
      transcript: file.path,
      uuid: tn.uuid,
      score: s.score + recencyBonus(tn.ts),
      matched: s.matched,
      where: s.where,
      snippet: makeSnippet([tn.prompt, replyText, toolText, fileText], tokens, opt.context),
    });
  }
  return results;
}

function makeSnippet(texts, tokens, width) {
  for (const text of texts) {
    if (!text) continue;
    const lower = text.toLowerCase();
    for (const tk of tokens) {
      const i = lower.indexOf(tk.toLowerCase());
      if (i < 0) continue;
      const start = Math.max(0, i - Math.floor(width / 3));
      const end = Math.min(text.length, i + tk.length + Math.floor((width * 2) / 3));
      return (start > 0 ? '…' : '') + text.slice(start, end).replace(/\s+/g, ' ').trim() + (end < text.length ? '…' : '');
    }
  }
  return '';
}

// ─────────────────────────────────────────────────────────── 필터

function passFilters(r, o, sinceD, untilD) {
  if (o.project && !(r.project || '').toLowerCase().includes(o.project.toLowerCase())
      && !(r.cwd || '').toLowerCase().includes(o.project.toLowerCase())) return false;
  if (o.account && (r.account || '') !== o.account) return false;
  if (o.branch && !(r.branch || '').toLowerCase().includes(o.branch.toLowerCase())) return false;
  if (o.model && !(r.model || '').toLowerCase().includes(o.model.toLowerCase())) return false;
  if (sinceD && Date.parse(r.ts || 0) < +sinceD) return false;
  if (untilD && Date.parse(r.ts || 0) > +untilD) return false;
  return true;
}

// ─────────────────────────────────────────────────────────── 결과 병합 / 출력

function mergeResults(logHits, trHits) {
  // 같은 세션 + 같은 프롬프트 도입부는 한 건으로. 메타가 풍부한 로그 쪽을 남긴다.
  const key = (r) => `${r.session || '?'}::${oneLine(r.prompt, 60)}`;
  const map = new Map();
  for (const r of [...logHits, ...trHits]) {
    const k = key(r);
    const prev = map.get(k);
    if (!prev) { map.set(k, r); continue; }
    const better = prev.kind === 'log' ? prev : r.kind === 'log' ? r : (r.score > prev.score ? r : prev);
    const other = better === prev ? r : prev;
    better.score = Math.max(prev.score, r.score);
    if (!better.snippet && other.snippet) better.snippet = other.snippet;
    if (!better.title && other.title) better.title = other.title;
    if (!better.reply && other.reply) better.reply = other.reply;
    if ((!better.filePaths || !better.filePaths.length) && other.filePaths?.length) better.filePaths = other.filePaths;
    if (!better.transcript && other.transcript) better.transcript = other.transcript;
    map.set(k, better);
  }
  return [...map.values()].sort((a, b) => b.score - a.score || Date.parse(b.ts || 0) - Date.parse(a.ts || 0));
}

const short = (s) => (s ? String(s).slice(0, 8) : '?');

function fmtDuration(ms) {
  if (!ms && ms !== 0) return null;
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s}s`;
  return `${Math.floor(s / 60)}m ${s % 60}s`;
}

function renderHit(r, i, o) {
  const L = [];
  const head = [
    fmtTime(r.ts),
    r.project || (r.cwd ? path.basename(r.cwd) : '?'),
    r.account || '?',
    r.branch || null,
  ].filter(Boolean).join('  ·  ');
  L.push(`[${i + 1}]  ${head}`);

  const sub = [
    `세션 ${short(r.session)}`,
    r.title ? `제목 ${r.title}` : null,
    `점수 ${Math.round(r.score)}`,
    r.kind === 'log' ? '로그' : '트랜스크립트',
    r.model || null,
    fmtDuration(r.duration_ms),
    r.interrupted ? '중단됨' : null,
  ].filter(Boolean).join('  ·  ');
  L.push('     ' + sub);

  if (r.prompt) L.push('     Q  ' + oneLine(r.prompt, o.context));
  const answer = r.result || r.reply;
  if (answer) L.push('     A  ' + oneLine(answer, o.context));
  // 스니펫이 이미 보여준 Q/A 앞부분과 겹치면 생략한다.
  if (r.snippet) {
    const probe = r.snippet.replace(/^…/, '').slice(0, 30);
    const dup = hits(oneLine(r.prompt, o.context), probe) || hits(oneLine(answer, o.context), probe);
    if (!dup) L.push('     …  ' + oneLine(r.snippet, o.context));
  }

  if (r.files?.length) {
    const fs_ = r.files.slice(0, 5).map((f) => `${path.basename(f.path)}(+${f.added ?? 0}/-${f.deleted ?? 0})`);
    L.push('     파일  ' + fs_.join(', ') + (r.files.length > 5 ? ` 외 ${r.files.length - 5}개` : ''));
  } else if (r.filePaths?.length) {
    const fs_ = [...new Set(r.filePaths.map((p) => path.basename(p)))].slice(0, 6);
    L.push('     파일  ' + fs_.join(', ') + (r.filePaths.length > 6 ? ` 외 ${r.filePaths.length - 6}개` : ''));
  }
  if (r.attachments?.length) {
    L.push('     이미지  ' + r.attachments.map((a) => tilde(expand(a.path))).join(', '));
  } else if (r.images) {
    L.push(`     이미지  ${r.images}장 (트랜스크립트 내 base64)`);
  }
  if (r.where?.length) L.push('     매칭  ' + r.where.join(', '));
  L.push(`     더보기  --session ${r.session}${r.prompt_id ? `   |   --turn ${r.prompt_id}` : ''}`);
  return L.join('\n');
}

// ─────────────────────────────────────────────────────────── 모드 구현

async function cmdSearch(o) {
  const { tokens, raw, dropped } = tokenize(o.query);
  if (!tokens.length) {
    console.log('질의어가 없다. `--recent`로 최근 작업을 보거나 키워드를 넘겨라.\n');
    console.log(HELP);
    return;
  }
  const sinceD = parseSince(o.since);
  const untilD = parseUntil(o.until);
  const accounts = configDirs().filter((a) => !o.account || a.slug === o.account);

  // 1) 구조화 로그
  let logHits = [];
  if (!o.transcriptOnly) {
    for (const r of loadStructured()) {
      if (!passFilters(r, o, sinceD, untilD)) continue;
      if (o.images && !(r.attachments || []).length) continue;
      const s = scoreLogRecord(r, tokens);
      if (s.score > 0 && (o.any || s.matched === tokens.length || tokens.length === 1)) {
        logHits.push({ ...r, score: s.score, matched: s.matched, where: s.where, snippet: makeSnippet([r.prompt, r.result, r.tools.join('\n')], tokens, o.context) });
      } else if (s.score > 0) {
        logHits.push({ ...r, score: s.score * 0.5, matched: s.matched, where: s.where, partial: true, snippet: makeSnippet([r.prompt, r.result, r.tools.join('\n')], tokens, o.context) });
      }
    }
  }

  // 2) 트랜스크립트
  let trHits = [];
  let scanned = 0, candidates = 0, truncated = 0;
  if (!o.logsOnly) {
    const dirs = accounts.map((a) => a.projects);
    let matchedFiles = rgFilter(tokens, dirs, !o.any);
    if (matchedFiles && matchedFiles.size === 0 && !o.any) matchedFiles = rgFilter(tokens, dirs, false);
    let files = transcriptFiles(accounts);
    if (matchedFiles) files = files.filter((f) => matchedFiles.has(f.path));
    if (sinceD) files = files.filter((f) => f.mtime >= +sinceD - 864e5);
    if (o.project) files = files.filter((f) => f.path.toLowerCase().includes(o.project.toLowerCase()));
    // 매칭 밀도 우선, 동률이면 최신 우선. 상한에 잘려도 관련 높은 파일이 남는다.
    files.sort((a, b) => {
      const ra = matchedFiles?.get(a.path);
      const rb = matchedFiles?.get(b.path);
      if (ra && rb) {
        if (rb.tokensHit !== ra.tokensHit) return rb.tokensHit - ra.tokensHit;
        if (rb.count !== ra.count) return rb.count - ra.count;
      }
      return b.mtime - a.mtime;
    });
    candidates = files.length;
    if (files.length > o.maxFiles) { truncated = files.length - o.maxFiles; files = files.slice(0, o.maxFiles); }
    scanned = files.length;
    const batches = [];
    for (const f of files) batches.push(scanTranscript(f, tokens, o));
    for (const res of await Promise.all(batches)) {
      for (const r of res) {
        if (!passFilters(r, o, sinceD, untilD)) continue;
        if (o.images && !r.images) continue;
        if (!o.any && tokens.length > 1 && r.matched < tokens.length) r.score *= 0.5, r.partial = true;
        trHits.push(r);
      }
    }
  }

  const merged = mergeResults(logHits, trHits);
  const full = merged.filter((r) => !r.partial);
  let use = full.length ? full : merged;   // AND 결과가 없으면 부분 매칭으로 폴백

  // 한 세션이 결과를 독식하지 않게 세션당 상위 2건만 (--all-turns로 해제).
  if (!o.allTurns) {
    const perSession = new Map();
    use = use.filter((r) => {
      const k = r.session || '?';
      const n = (perSession.get(k) || 0) + 1;
      perSession.set(k, n);
      return n <= 2;
    });
  }

  if (o.json) {
    console.log(JSON.stringify({
      query: raw, tokens, dropped, total: use.length,
      transcript: { candidates, scanned, truncated },
      results: use.slice(0, o.limit),
    }, null, 2));
    return;
  }

  const scope = [
    o.project ? `프로젝트 ${o.project}` : null,
    o.account ? `계정 ${o.account}` : null,
    o.since ? `${o.since} 이후` : null,
    o.until ? `${o.until} 이전` : null,
  ].filter(Boolean).join(' · ') || '전체';

  console.log(`질의  ${raw}`);
  console.log(`토큰  ${tokens.join(' + ')}${o.any ? '  (OR)' : ''}`);
  console.log(`범위  ${scope}  ·  트랜스크립트 후보 ${candidates}개 중 ${scanned}개 파싱${truncated ? ` (${truncated}개 생략 — --max-files로 조정)` : ''}`);
  console.log(`결과  ${use.length}건${full.length === 0 && merged.length ? '  (AND 매칭 0건 → 부분 매칭으로 폴백)' : ''}\n`);

  if (!use.length) {
    console.log('매칭 없음. 키워드를 줄이거나 --any, --max-files 200을 시도하라.');
    return;
  }
  use.slice(0, o.limit).forEach((r, i) => { console.log(renderHit(r, i, o)); console.log(''); });
}

async function cmdSession(o) {
  const id = o.session;
  const accounts = configDirs();
  const all = transcriptFiles(accounts);
  const cands = all.filter((f) => f.sessionId.startsWith(id) || f.sessionId === id);
  if (!cands.length) { console.log(`세션 ${id} 트랜스크립트를 찾지 못했다. (7일 보관 정책으로 삭제됐을 수 있다)`); }

  // 구조화 로그 쪽 정보
  const logRecs = loadStructured().filter((r) => (r.session || '').startsWith(id));

  const out = { session: id, account: cands[0]?.account || logRecs[0]?.account || null, turns: [], meta: {} };

  for (const f of cands.slice(0, 3)) {
    const rl = readline.createInterface({ input: openTranscript(f.path), crlfDelay: Infinity });
    let cur = null;
    const flush = () => { if (cur && (cur.prompt || cur.replies.length)) out.turns.push(cur); cur = null; };
    for await (const line of rl) {
      const t = line.trim();
      if (!t || t[0] !== '{') continue;
      let e; try { e = JSON.parse(t); } catch { continue; }
      if (e.type === 'ai-title' && e.aiTitle) out.meta.title = e.aiTitle;
      if (e.cwd && !out.meta.cwd) out.meta.cwd = e.cwd;
      if (e.gitBranch && !out.meta.branch) out.meta.branch = e.gitBranch;
      if (e.timestamp) { if (!out.meta.first) out.meta.first = e.timestamp; out.meta.last = e.timestamp; }
      if (e.type === 'user' && !e.isMeta && !e.isSidechain) {
        const txt = normalizeUserText(textOf(e.message?.content));
        if (txt) { flush(); cur = { ts: e.timestamp, prompt: txt, replies: [], tools: [], files: new Set() }; }
        continue;
      }
      if (e.type === 'assistant' && !e.isSidechain) {
        if (!cur) cur = { ts: e.timestamp, prompt: '', replies: [], tools: [], files: new Set() };
        for (const c of e.message?.content || []) {
          if (c?.type === 'text' && c.text?.trim()) cur.replies.push(c.text);
          else if (c?.type === 'tool_use') {
            const inp = c.input || {};
            const fp = toolFilePath(c.name, inp);
            if (fp) cur.files.add(fp);
            cur.tools.push(`${c.name} ${oneLine(inp.description || inp.command || inp.pattern || inp.path || fp || '', 100)}`.trim());
          }
        }
      }
    }
    flush();
    out.meta.transcript = f.path;
  }

  if (o.json) {
    console.log(JSON.stringify({
      ...out,
      turns: out.turns.map((t) => ({ ...t, files: [...t.files], replies: o.full ? t.replies : t.replies.map((r) => oneLine(r, 400)) })),
      log: logRecs,
    }, null, 2));
    return;
  }

  console.log(`세션  ${id}`);
  if (out.meta.title) console.log(`제목  ${out.meta.title}`);
  if (out.meta.cwd) console.log(`위치  ${tilde(out.meta.cwd)}${out.meta.branch ? `  ·  ${out.meta.branch}` : ''}`);
  if (out.meta.first) console.log(`기간  ${fmtTime(out.meta.first)} ~ ${fmtTime(out.meta.last)}  ·  턴 ${out.turns.length}개`);
  if (out.meta.transcript) console.log(`원본  ${tilde(out.meta.transcript)}`);
  const wl = worklogFor(out.meta.last || out.meta.first);
  if (wl) console.log(`작업로그  ${tilde(wl)}`);
  if (logRecs.length) {
    const files = new Map();
    for (const r of logRecs) for (const f of r.files || []) {
      const e = files.get(f.path) || { added: 0, deleted: 0 };
      e.added += f.added || 0; e.deleted += f.deleted || 0;
      files.set(f.path, e);
    }
    if (files.size) {
      console.log(`변경  ${files.size}개 파일`);
      for (const [p, v] of [...files].slice(0, 20)) console.log(`      ${tilde(p)}  +${v.added}/-${v.deleted}`);
    }
  }
  console.log('');

  out.turns.forEach((t, i) => {
    console.log(`── ${i + 1}. ${fmtTime(t.ts)} ${'─'.repeat(40)}`);
    console.log('Q  ' + (o.full ? t.prompt : oneLine(t.prompt, 400)));
    // 요약에서는 결론(마지막 블록)만, --full이면 전체 응답.
    const reply = o.full ? t.replies.join('\n\n') : (t.replies[t.replies.length - 1] || '');
    if (reply) console.log('A  ' + (o.full ? reply : oneLine(reply, 400)));
    if (t.files.size) console.log('파일  ' + [...t.files].map((p) => path.basename(p)).join(', '));
    if (t.tools.length) console.log(`도구  ${t.tools.length}회  ${[...new Set(t.tools.map((s) => s.split(' ')[0]))].join(', ')}`);
    console.log('');
  });
}

function cmdTurn(o) {
  const recs = loadStructured();
  const r = recs.find((x) => x.prompt_id === o.turn)
    || recs.find((x) => (x.prompt_id || '').startsWith(o.turn))
    || recs.find((x) => (x.session || '').startsWith(o.turn));
  if (!r) { console.log(`턴 ${o.turn}을 구조화 로그에서 찾지 못했다. --session으로 트랜스크립트를 보라.`); return; }
  if (o.json) { console.log(JSON.stringify(r, null, 2)); return; }

  console.log(`시각  ${r.ts_local || fmtTime(r.ts)}`);
  console.log(`위치  ${r.project} · ${tilde(r.cwd)}${r.branch ? ` · ${r.branch}` : ''}`);
  console.log(`세션  ${r.session}  ·  계정 ${r.account}  ·  ${r.model || '?'} ${r.effort || ''}`);
  if (r.duration_ms != null) console.log(`소요  ${fmtDuration(r.duration_ms)}`);
  if (r.usage) console.log(`토큰  in ${r.usage.input} · out ${r.usage.output} · cache r ${r.usage.cache_read} / w ${r.usage.cache_write}`);
  console.log(`\n── 프롬프트 ${'─'.repeat(50)}\n${r.prompt}`);
  if (r.attachments?.length) console.log(`\n첨부  ${r.attachments.map((a) => tilde(expand(a.path))).join(', ')}`);
  console.log(`\n── 결과 ${'─'.repeat(54)}\n${r.result || '(없음)'}`);
  if (r.files?.length) {
    console.log(`\n── 변경 파일 ${'─'.repeat(49)}`);
    for (const f of r.files) console.log(`${tilde(f.path)}  ${(f.ops || []).join('/')}  +${f.added ?? 0}/-${f.deleted ?? 0}`);
  }
  if (r.tools?.length) {
    console.log(`\n── 도구 ${r.tools.length}회 ${'─'.repeat(48)}`);
    for (const t of r.tools.slice(0, 60)) console.log('  ' + t);
    if (r.tools.length > 60) console.log(`  … 외 ${r.tools.length - 60}회`);
  }
  if (r.diagnostics?.length) console.log(`\n진단  ${r.diagnostics.map((d) => `${path.basename(d.path)} e${d.error}/w${d.warning}`).join(', ')}`);
  if (r.notes?.length) console.log(`\n노트  ${JSON.stringify(r.notes)}`);
  if (r.denials?.length) console.log(`\n거부  ${JSON.stringify(r.denials)}`);
  if (r.transcript) console.log(`\n원본  ${tilde(r.transcript)}`);
  const wl = worklogFor(r.ts);
  if (wl) console.log(`작업로그  ${tilde(wl)}`);
}

function cmdRecent(o) {
  const sinceD = parseSince(o.since);
  const untilD = parseUntil(o.until);
  let recs = loadStructured().filter((r) => passFilters(r, o, sinceD, untilD));
  recs = recs.slice(0, o.recent || 15);
  if (o.json) { console.log(JSON.stringify(recs, null, 2)); return; }
  if (!recs.length) { console.log('구조화 로그에 해당 범위 기록이 없다. 트랜스크립트는 --sessions로 보라.'); return; }
  for (const r of recs) {
    console.log(`${r.ts_local || fmtTime(r.ts)}  ·  ${r.project}  ·  ${r.account}  ·  세션 ${short(r.session)}${r.interrupted ? '  ·  중단됨' : ''}`);
    console.log('   Q  ' + oneLine(r.prompt, 160));
    if (r.result) console.log('   A  ' + oneLine(r.result, 160));
    if (r.files?.length) console.log('   파일  ' + r.files.slice(0, 4).map((f) => path.basename(f.path)).join(', ') + (r.files.length > 4 ? ` 외 ${r.files.length - 4}개` : ''));
    if (r.prompt_id) console.log('   더보기  --turn ' + r.prompt_id);
    console.log('');
  }
}

async function cmdFiles(o) {
  const pat = o.files.toLowerCase();
  const sinceD = parseSince(o.since);
  const untilD = parseUntil(o.until);
  let rows = [];
  for (const r of loadStructured()) {
    if (!passFilters(r, o, sinceD, untilD)) continue;
    const matched = (r.files || []).filter((f) => (f.path || '').toLowerCase().includes(pat));
    if (!matched.length) continue;
    rows.push({ ts: r.ts, ts_local: r.ts_local, project: r.project, account: r.account, session: r.session, prompt_id: r.prompt_id, prompt: r.prompt, result: r.result, matched });
  }
  // 트랜스크립트에서도 파일 경로를 찾는다(로그 이전 기간).
  if (!o.logsOnly) {
    const accounts = configDirs().filter((a) => !o.account || a.slug === o.account);
    const dirs = accounts.map((a) => a.projects);
    const m = rgFilter([o.files], dirs, true);
    let files = transcriptFiles(accounts);
    if (m) files = files.filter((f) => m.has(f.path));
    files.sort((a, b) => b.mtime - a.mtime);
    for (const res of await Promise.all(files.slice(0, o.maxFiles).map((f) => scanTranscript(f, [o.files], o)))) {
      for (const r of res) {
        if (!r.filePaths.some((p) => p.toLowerCase().includes(pat))) continue;
        if (!passFilters(r, o, sinceD, untilD)) continue;
        rows.push({ ts: r.ts, project: r.project, account: r.account, session: r.session, prompt: r.prompt, result: r.reply, transcriptOnly: true, matched: r.filePaths.filter((p) => p.toLowerCase().includes(pat)).map((p) => ({ path: p })) });
      }
    }
  }
  // 같은 턴이 로그·트랜스크립트 양쪽에서 잡히면 메타가 많은 로그 쪽만 남긴다.
  const seen = new Map();
  for (const r of rows) {
    const k = `${r.session || '?'}::${oneLine(r.prompt, 60)}`;
    const prev = seen.get(k);
    if (!prev || (prev.transcriptOnly && !r.transcriptOnly)) seen.set(k, r);
  }
  rows = [...seen.values()].sort((a, b) => Date.parse(b.ts || 0) - Date.parse(a.ts || 0));

  if (o.json) { console.log(JSON.stringify(rows.slice(0, o.limit), null, 2)); return; }
  console.log(`파일 패턴  ${o.files}\n결과  ${rows.length}건\n`);
  for (const r of rows.slice(0, o.limit)) {
    console.log(`${r.ts_local || fmtTime(r.ts)}  ·  ${r.project}  ·  ${r.account}  ·  세션 ${short(r.session)}${r.transcriptOnly ? '  ·  트랜스크립트' : ''}`);
    for (const f of r.matched.slice(0, 6)) console.log(`   ${tilde(f.path)}${f.added != null ? `  +${f.added}/-${f.deleted}` : ''}`);
    if (r.prompt) console.log('   Q  ' + oneLine(r.prompt, 160));
    if (r.result) console.log('   A  ' + oneLine(r.result, 160));
    if (r.prompt_id) console.log('   더보기  --turn ' + r.prompt_id);
    console.log('');
  }
}

async function cmdSessions(o) {
  const accounts = configDirs().filter((a) => !o.account || a.slug === o.account);
  let files = transcriptFiles(accounts);
  const sinceD = parseSince(o.since);
  if (sinceD) files = files.filter((f) => f.mtime >= +sinceD);
  if (o.project) files = files.filter((f) => f.path.toLowerCase().includes(o.project.toLowerCase()));
  files.sort((a, b) => b.mtime - a.mtime);
  const rows = [];
  for (const f of files.slice(0, o.limit)) {
    // 제목/cwd만 필요하므로 앞뒤 일부만 읽는다.
    let title = null, cwd = null, branch = null, first = null, last = null, userTurns = 0;
    const rl = readline.createInterface({ input: openTranscript(f.path), crlfDelay: Infinity });
    for await (const line of rl) {
      const t = line.trim(); if (!t || t[0] !== '{') continue;
      let e; try { e = JSON.parse(t); } catch { continue; }
      if (e.type === 'ai-title' && e.aiTitle) title = e.aiTitle;
      if (e.cwd && !cwd) cwd = e.cwd;
      if (e.gitBranch && !branch) branch = e.gitBranch;
      if (e.timestamp) { if (!first) first = e.timestamp; last = e.timestamp; }
      if (e.type === 'user' && !e.isMeta && !e.isSidechain && normalizeUserText(textOf(e.message?.content))) userTurns++;
    }
    rows.push({ session: f.sessionId, account: f.account, title, cwd, branch, first, last, userTurns, size: f.size, path: f.path });
  }
  if (o.json) { console.log(JSON.stringify(rows, null, 2)); return; }
  for (const r of rows) {
    console.log(`${fmtTime(r.last)}  ·  ${r.cwd ? path.basename(r.cwd) : '?'}  ·  ${r.account}${r.branch ? `  ·  ${r.branch}` : ''}`);
    console.log(`   세션 ${r.session}${r.title ? `  ·  ${r.title}` : ''}  ·  턴 ${r.userTurns}개  ·  ${(r.size / 1024 / 1024).toFixed(1)}MB`);
    console.log('');
  }
}

function cmdImages(o) {
  const { tokens } = tokenize(o.query);
  const sinceD = parseSince(o.since);
  const untilD = parseUntil(o.until);
  const rows = [];
  for (const r of loadStructured()) {
    if (!(r.attachments || []).length) continue;
    if (!passFilters(r, o, sinceD, untilD)) continue;
    if (tokens.length) {
      const s = scoreLogRecord(r, tokens);
      if (!s.score) continue;
      rows.push({ ...r, score: s.score });
    } else rows.push({ ...r, score: 0 });
  }
  rows.sort((a, b) => b.score - a.score || Date.parse(b.ts || 0) - Date.parse(a.ts || 0));
  if (o.json) { console.log(JSON.stringify(rows.slice(0, o.limit), null, 2)); return; }
  console.log(`이미지 첨부 턴  ${rows.length}건\n`);
  for (const r of rows.slice(0, o.limit)) {
    console.log(`${r.ts_local || fmtTime(r.ts)}  ·  ${r.project}  ·  ${r.account}  ·  세션 ${short(r.session)}`);
    console.log('   Q  ' + oneLine(r.prompt, 200));
    for (const a of r.attachments) console.log(`   이미지  ${tilde(expand(a.path))}  (${a.mime}, ${Math.round((a.bytes || 0) / 1024)}KB)`);
    if (r.prompt_id) console.log('   더보기  --turn ' + r.prompt_id);
    console.log('');
  }
}

// ─────────────────────────────────────────────────────────── 엔트리

const o = parseArgs(process.argv.slice(2));
try {
  if (o.mode === 'session') await cmdSession(o);
  else if (o.mode === 'turn') cmdTurn(o);
  else if (o.mode === 'recent') cmdRecent(o);
  else if (o.mode === 'files') await cmdFiles(o);
  else if (o.mode === 'sessions') await cmdSessions(o);
  else if (o.mode === 'images') cmdImages(o);
  else await cmdSearch(o);
} catch (e) {
  console.error('검색 실패: ' + (e?.stack || e?.message || e));
  process.exit(1);
}
