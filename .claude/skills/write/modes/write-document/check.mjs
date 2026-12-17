#!/usr/bin/env node
// 글 규칙 원천은 ~/.claude/design-system/lib/writing.mjs, 이 파일은 기존 호출 경로 유지용 연결부
import { readFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const argv = process.argv.slice(2);
const files = argv.filter((a) => !a.startsWith('-'));
const reference = argv.includes('--reference');
if (!files.length) {
  console.error('usage: node check.mjs <file.md> [...] [--reference]');
  process.exit(2);
}

const lib = path.join(process.env.GRAPHITE_DS || path.join(os.homedir(), '.claude', 'design-system'), 'lib', 'writing.mjs');
const { lintMarkdown } = await import(pathToFileURL(lib).href);

let denies = 0;
let warns = 0;
for (const file of files) {
  const { findings, stats: s } = lintMarkdown(readFileSync(file, 'utf8'), { reference, stripQuotes: false });
  for (const f of findings) {
    if (f.tier === 'deny') denies += 1;
    else warns += 1;
    console.log(`${file}:${f.line}: [${f.tier} ${f.id}] ${f.msg}`);
  }
  console.log(`${file}: h2 ${s.h2} · 표 ${s.tables}(${s.tableRows}행) · 코드 ${s.fences} · 링크 ${s.links} · 인라인코드 ${s.inlineCode} · 이미지 ${s.figures}`);
}

console.log(`\ndeny ${denies} · warn ${warns}`);
if (denies > 0) process.exit(1);
