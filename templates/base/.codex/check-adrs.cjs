const { readdirSync, readFileSync } = require('node:fs');
const { join } = require('node:path');

const adrDirectory = 'docs/adr';
const sections = ['## Context', '## Decision', '## Consequences'];
const status = /^Status: (Proposed|Accepted|Rejected|Deprecated|Superseded)$/;
const numbers = new Set();

function report(file, problem) {
  console.error(join(adrDirectory, file) + ': ' + problem);
  process.exitCode = 1;
}

let entries;
try {
  entries = readdirSync(adrDirectory, { withFileTypes: true });
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
  report('README.md', 'ADR index is required');
  process.exit(1);
}

if (!entries.some(entry => entry.name === 'README.md' && entry.isFile())) {
  report('README.md', 'ADR index is required');
}

for (const entry of entries) {
  const file = entry.name;
  if (file === 'README.md' || !file.endsWith('.md')) continue;

  const name = /^(\d{4})-[a-z0-9]+(?:-[a-z0-9]+)*\.md$/.exec(file);
  if (!entry.isFile() || !name || name[1] === '0000') {
    report(file, 'use a regular file named NNNN-kebab-case.md, starting at 0001');
    continue;
  }

  const number = name[1];
  if (numbers.has(number)) report(file, 'duplicate ADR number ' + number);
  numbers.add(number);

  const lines = readFileSync(join(adrDirectory, file), 'utf8').split(/\r?\n/);
  if (!lines.some(line => /^# \S/.test(line))) report(file, 'missing ADR title');
  if (!lines.some(line => status.test(line.trim()))) report(file, 'missing or invalid Status');
  for (const section of sections) {
    if (!lines.some(line => line.trim() === section)) {
      report(file, 'missing section ' + section);
    }
  }
}

if (!process.exitCode) console.log('ADR structure verified.');
