import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { appendFile, mkdir, writeFile } from 'node:fs/promises';
import { availableParallelism, cpus, platform, release, arch } from 'node:os';
import { targets, withService } from './client.mjs';

const smoke = process.argv.includes('--smoke');
if (process.argv.slice(2).some(arg => arg !== '--smoke')) throw new Error('Uso: node bench.mjs [--smoke]');
const startedAt = new Date().toISOString();
const execution = `${startedAt.replaceAll(':', '-')}-${process.pid}`;
const resultPath = smoke ? 'resultados/smoke/' : `resultados/execucoes/${execution}/`;
const resultDir = new URL(resultPath, import.meta.url);
const elapsedMs = smoke ? 300 : 10_000;
const warmupMs = smoke ? 150 : 2_000;
const loads = smoke ? [1] : [1, 10, 30];
const repetitions = smoke ? 1 : 3;
const scenarios = {
  song: {
    operation: 'GetSong',
    valid: result => result.id === 1 && result.name === 'Música 0001' && result.artist === 'Artista 01',
  },
  playlist: {
    operation: 'ListPlaylistSongs',
    valid: result => result.length === 20 && result[0].id === 1 && result[19].id === 20,
  },
};

function percentile(sorted, fraction) {
  return sorted.length ? sorted[Math.ceil(sorted.length * fraction) - 1] : null;
}

function median(values) {
  const sorted = values.filter(value => value !== null).sort((x, y) => x - y);
  return percentile(sorted, 0.5);
}

async function runPhase(call, scenario, clients, milliseconds) {
  const { operation, valid } = scenarios[scenario];
  const input = { id: 1 };
  const successes = [];
  let failures = 0;
  let firstError = null;
  const start = performance.now();
  const stop = start + milliseconds;
  await Promise.all(Array.from({ length: clients }, async () => {
    while (performance.now() < stop) {
      const sentAt = performance.now();
      try {
        const response = await call(operation, input);
        const receivedAt = performance.now();
        if (!valid(response)) throw new Error('Resposta com conteúdo inesperado');
        successes.push(receivedAt - sentAt);
      } catch (error) {
        failures++;
        firstError ??= String(error);
      }
    }
  }));
  const seconds = (performance.now() - start) / 1000;
  successes.sort((x, y) => x - y);
  return {
    duration_s: seconds,
    requests: successes.length + failures,
    failures,
    first_error: firstError,
    p50_ms: percentile(successes, 0.50),
    p95_ms: percentile(successes, 0.95),
    p99_ms: percentile(successes, 0.99),
    success_rps: successes.length / seconds,
  };
}

const matrix = targets.flatMap(([language, protocol]) =>
  Object.keys(scenarios).flatMap(scenario => loads.flatMap(clients =>
    Array.from({ length: repetitions }, (_, index) => ({
      language, protocol, scenario, clients, repetition: index + 1,
    })))));

let state = 6426;
for (let i = matrix.length - 1; i > 0; i--) {
  state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
  const j = state % (i + 1);
  [matrix[i], matrix[j]] = [matrix[j], matrix[i]];
}

const environment = {
  started_at: startedAt,
  node: process.version,
  python: execFileSync(process.env.TRABALHO6_PYTHON ?? './python/.venv/bin/python', ['--version'], { encoding: 'utf8' }).trim(),
  os: platform(),
  kernel: release(),
  architecture: arch(),
  cpu: cpus()[0]?.model,
  available_logical_cpus: availableParallelism(),
  memory_store: true,
  tls: false,
  transport: 'loopback',
  order_seed: 6426,
  warmup_ms: warmupMs,
  measurement_ms: elapsedMs,
  repetitions,
};

await mkdir(resultDir, { recursive: true });
console.log(`Resultados em ${resultPath}`);
const raw = new URL('rodadas.jsonl', resultDir);
await writeFile(raw, '');
await writeFile(new URL('ambiente.json', resultDir), JSON.stringify(environment, null, 2) + '\n');

const trials = [];
for (const [index, trial] of matrix.entries()) {
  const { language, protocol, scenario, clients } = trial;
  const result = await withService(language, protocol, async call => {
    assert.ok(scenarios[scenario].valid(await call(scenarios[scenario].operation, { id: 1 })));
    const warmup = await runPhase(call, scenario, clients, warmupMs);
    assert.equal(warmup.failures, 0, warmup.first_error);
    return runPhase(call, scenario, clients, elapsedMs);
  });
  const row = { ...trial, ...result };
  trials.push(row);
  await appendFile(raw, JSON.stringify(row) + '\n');
  console.log(`[${index + 1}/${matrix.length}] ${language}/${protocol} ${scenario} ${clients} clientes: ${result.success_rps.toFixed(0)} req/s, ${result.failures} falhas`);
}

const metricNames = ['p50_ms', 'p95_ms', 'p99_ms', 'success_rps'];
const header = ['language', 'protocol', 'scenario', 'clients', 'runs', ...metricNames, 'requests', 'failures'];
const csv = [header.join(',')];
for (const [language, protocol] of targets) {
  for (const scenario of Object.keys(scenarios)) {
    for (const clients of loads) {
      const group = trials.filter(row => row.language === language && row.protocol === protocol &&
        row.scenario === scenario && row.clients === clients);
      assert.equal(group.length, repetitions);
      csv.push([language, protocol, scenario, clients, group.length,
        ...metricNames.map(metric => median(group.map(row => row[metric]))?.toFixed(3) ?? ''),
        ...['requests', 'failures'].map(key => group.reduce((total, row) => total + row[key], 0)),
      ].join(','));
    }
  }
}
await writeFile(new URL('resumo.csv', resultDir), csv.join('\n') + '\n');
