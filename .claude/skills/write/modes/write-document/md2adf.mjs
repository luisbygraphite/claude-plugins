#!/usr/bin/env node
// 마크다운 to Confluence ADF JSON
import { readFileSync } from 'node:fs';

const files = process.argv.slice(2).filter((a) => !a.startsWith('-'));
if (!files.length) {
  console.error('usage: node md2adf.mjs <file.md>');
  process.exit(2);
}

// 경고 패널로 올릴 라벨 신호
const WARN_HINT = /(주의|금지|경고|위험|실패|차단|제약|종료|반려|불일치)/;

const LANG = {
  shell: 'bash',
  powershell: 'powershell',
  typescript: 'typescript',
  tsx: 'javascript',
  json: 'json',
  scss: 'css',
  plaintext: 'text',
  text: 'text',
};

// 인라인 마크업을 ADF text 노드 배열로
function inline(s) {
  const nodes = [];
  const re = /(`[^`]+`)|(\[[^\]]+\]\([^)]+\))|(\*\*[^*]+\*\*)/g;
  let last = 0;
  let m;
  while ((m = re.exec(s)) !== null) {
    if (m.index > last) push(nodes, s.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith('`')) push(nodes, tok.slice(1, -1), [{ type: 'code' }]);
    else if (tok.startsWith('**')) push(nodes, tok.slice(2, -2), [{ type: 'strong' }]);
    else {
      const link = tok.match(/^\[([^\]]+)\]\(([^)]+)\)$/);
      push(nodes, link[1], [{ type: 'link', attrs: { href: link[2] } }]);
    }
    last = m.index + tok.length;
  }
  if (last < s.length) push(nodes, s.slice(last));
  return nodes.length ? nodes : [{ type: 'text', text: ' ' }];
}

function push(nodes, text, marks) {
  if (!text) return;
  const node = { type: 'text', text };
  if (marks) node.marks = marks;
  nodes.push(node);
}

const para = (s) => ({ type: 'paragraph', content: inline(s) });

function cells(line) {
  return line
    .replace(/^\||\|$/g, '')
    .split(/(?<!\\)\|/)
    .map((c) => c.trim().replace(/\\\|/g, '|'));
}

export function convert(md) {
  const lines = md.split('\n');
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const raw = lines[i];
    const t = raw.trim();

    if (t === '') { i += 1; continue; }

    // 코드블록
    if (/^```/.test(t)) {
      const lang = t.slice(3).trim() || 'text';
      const body = [];
      i += 1;
      while (i < lines.length && !/^```/.test(lines[i].trim())) { body.push(lines[i]); i += 1; }
      i += 1;
      out.push({
        type: 'codeBlock',
        attrs: { language: LANG[lang] || lang },
        content: [{ type: 'text', text: body.join('\n') }],
      });
      continue;
    }

    // 제목
    const h = t.match(/^(#{1,6})\s+(.*)$/);
    if (h) {
      out.push({ type: 'heading', attrs: { level: h[1].length }, content: inline(h[2]) });
      i += 1;
      continue;
    }

    // 콜아웃
    if (/^>/.test(t)) {
      const block = [];
      while (i < lines.length && /^>/.test(lines[i].trim())) {
        block.push(lines[i].trim().replace(/^>\s?/, ''));
        i += 1;
      }
      const hasLabel = block[0] && /^\*\*[^*]+\*\*$/.test(block[0]);
      const label = hasLabel ? block[0].replace(/\*\*/g, '') : '';
      const body = hasLabel ? block.slice(1) : block;
      const content = [];
      if (label) {
        content.push(...inline(`**${label}**`), { type: 'hardBreak' });
      }
      content.push(...inline(body.join(' ')));
      out.push({
        type: 'panel',
        attrs: { panelType: WARN_HINT.test(label) ? 'warning' : 'info' },
        content: [{ type: 'paragraph', content }],
      });
      continue;
    }

    // media 접두 이미지만 mediaSingle 로 보존
    const img = t.match(/^!\[[^\]]*\]\(media:([^/)]+)\/([^)?]+)(?:\?w=(\d+)&h=(\d+))?\)$/);
    if (img) {
      const attrs = { id: img[2], type: 'file', collection: img[1] };
      if (img[3]) { attrs.width = Number(img[3]); attrs.height = Number(img[4]); }
      out.push({
        type: 'mediaSingle',
        attrs: { layout: 'center' },
        content: [{ type: 'media', attrs }],
      });
      i += 1;
      continue;
    }

    // 표
    if (/^\|/.test(t)) {
      const rows = [];
      while (i < lines.length && /^\|/.test(lines[i].trim())) { rows.push(lines[i].trim()); i += 1; }
      const head = cells(rows[0]);
      const body = rows.slice(2);
      const tableRows = [{
        type: 'tableRow',
        content: head.map((c) => ({ type: 'tableHeader', attrs: {}, content: [para(c)] })),
      }];
      for (const r of body) {
        tableRows.push({
          type: 'tableRow',
          content: cells(r).map((c) => ({ type: 'tableCell', attrs: {}, content: [para(c)] })),
        });
      }
      out.push({ type: 'table', attrs: { layout: 'default' }, content: tableRows });
      continue;
    }

    // 목록
    if (/^\s*([-*+]|\d+\.)\s/.test(raw)) {
      const ordered = /^\s*\d+\.\s/.test(raw);
      const items = [];
      while (i < lines.length && /^\s*([-*+]|\d+\.)\s/.test(lines[i])) {
        items.push(lines[i].trim().replace(/^([-*+]|\d+\.)\s+/, ''));
        i += 1;
      }
      out.push({
        type: ordered ? 'orderedList' : 'bulletList',
        attrs: ordered ? { order: 1 } : undefined,
        content: items.map((it) => ({ type: 'listItem', content: [para(it)] })),
      });
      continue;
    }

    // 문단
    out.push(para(t));
    i += 1;
  }

  return { version: 1, type: 'doc', content: out };
}

for (const f of files) {
  process.stdout.write(JSON.stringify(convert(readFileSync(f, 'utf8'))));
}
