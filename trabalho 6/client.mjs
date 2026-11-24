import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { createRequire } from 'node:module';
import { createServer } from 'node:net';
import { fileURLToPath } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const workdir = fileURLToPath(new URL('./', import.meta.url));
const python = process.env.TRABALHO6_PYTHON ?? './python/.venv/bin/python';
const require = createRequire(new URL('./javascript/package.json', import.meta.url));
const grpc = require('@grpc/grpc-js');
const { loadSync } = require('@grpc/proto-loader');
const { XMLParser, XMLValidator } = require('fast-xml-parser');
const proto = loadSync(fileURLToPath(new URL('./contracts/catalog.proto', import.meta.url)), {
  arrays: true,
});
const { Catalog } = grpc.loadPackageDefinition(proto).catalog;
const xml = new XMLParser({ removeNSPrefix: true, parseTagValue: false, trimValues: false });
const timeoutMs = 3000;

const relations = {
  ListUserPlaylists: ['User', 'playlists', 'Playlist'],
  ListPlaylistSongs: ['Playlist', 'songs', 'Song'],
  ListSongPlaylists: ['Song', 'playlists', 'Playlist'],
};
const fields = {
  User: 'id name age',
  Song: 'id name artist',
  Playlist: 'id name ownerId songIds',
};
export const targets = ['javascript', 'python'].flatMap(language =>
  ['rest', 'soap', 'graphql', 'grpc'].map(protocol => [language, protocol]));

function failure(code, message) {
  return Object.assign(new Error(message), { code });
}

function describe(operation, input) {
  if (relations[operation]) {
    const [resource, relation, result] = relations[operation];
    return { resource, relation, result, id: input.id, verb: 'List' };
  }
  const [, verb, resource] = operation.match(/^(List|Get|Create|Update|Delete)(User|Song|Playlist)s?$/);
  const { id, ...data } = input;
  return { verb, resource, result: resource, id, data };
}

function buildRest(address) {
  return async (operation, input) => {
    const { verb, resource, relation, id, data } = describe(operation, input);
    const method = { List: 'GET', Get: 'GET', Create: 'POST', Update: 'PUT', Delete: 'DELETE' }[verb];
    const url = `http://${address}/${resource.toLowerCase()}s` +
      (id === undefined ? '' : `/${id}`) + (relation ? `/${relation}` : '');
    const writes = verb === 'Create' || verb === 'Update';
    const response = await fetch(url, {
      method,
      signal: AbortSignal.timeout(timeoutMs),
      headers: writes ? { 'content-type': 'application/json' } : undefined,
      body: writes ? JSON.stringify(data) : undefined,
    });
    if (!response.ok) {
      const error = await response.json();
      throw failure(error.code, error.message);
    }
    const expected = { Create: 201, Delete: 204 }[verb] ?? 200;
    if (response.status !== expected) throw new Error(`HTTP ${response.status}, esperado ${expected}`);
    return verb === 'Delete' ? true : response.json();
  };
}

function buildGraphQL(address) {
  return async (operation, input) => {
    const { verb, resource, relation, result, id, data } = describe(operation, input);
    const lower = resource.toLowerCase();
    const writes = verb === 'Create' || verb === 'Update';
    const mutation = writes || verb === 'Delete';
    const field = mutation ? verb.toLowerCase() + resource : verb === 'List' && !relation ? lower + 's' : lower;
    const variables = { ...(id === undefined ? {} : { id }), ...(writes ? { input: data } : {}) };
    const types = { id: 'Int!', input: `${resource}Input!` };
    const bindings = Object.keys(variables);
    const args = bindings.length ? `(${bindings.map(key => `${key}:$${key}`).join(',')})` : '';
    const declaration = bindings.length ? `(${bindings.map(key => `$${key}:${types[key]}`).join(',')})` : '';
    const selection = verb === 'Delete' ? '' : relation ? `{${relation}{${fields[result]}}}` : `{${fields[result]}}`;
    const body = { query: `${mutation ? 'mutation' : 'query'}${declaration}{${field}${args}${selection}}`, variables };
    const response = await fetch(`http://${address}/graphql`, {
      method: 'POST',
      signal: AbortSignal.timeout(timeoutMs),
      headers: { 'content-type': 'application/json', accept: 'application/json' },
      body: JSON.stringify(body),
    });
    const payload = await response.json();
    const error = payload.errors?.[0];
    if (error) throw failure(error.extensions?.code, error.message);
    if (!response.ok) throw new Error(`GraphQL HTTP ${response.status}`);
    return relation ? payload.data[field][relation] : payload.data[field];
  };
}

const xmlEntities = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' };
function xmlValue(value) {
  return String(value).replace(/[&<>"']/g, char => xmlEntities[char]);
}

function array(value) {
  return value == null || value === '' ? [] : Array.isArray(value) ? value : [value];
}

function soapRecord(record, resource) {
  const result = { id: Number(record.id), name: record.name };
  if (resource === 'User') result.age = Number(record.age);
  if (resource === 'Song') result.artist = record.artist;
  if (resource === 'Playlist') {
    result.ownerId = Number(record.ownerId);
    result.songIds = array(record.songIds?.int ?? record.songIds).map(Number);
  }
  return result;
}

function buildSoap(address) {
  return async (operation, input) => {
    const { verb, result } = describe(operation, input);
    const elements = Object.entries(input).flatMap(([key, value]) =>
      array(value).map(entry => `<c:${key}>${xmlValue(entry)}</c:${key}>`)).join('');
    const envelope = '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" ' +
      'xmlns:c="urn:trabalho6:catalog"><s:Body>' + `<c:${operation}>${elements}</c:${operation}></s:Body></s:Envelope>`;
    const response = await fetch(`http://${address}/soap`, {
      method: 'POST',
      signal: AbortSignal.timeout(timeoutMs),
      headers: { 'content-type': 'text/xml; charset=utf-8', soapaction: `"${operation}"` },
      body: envelope,
    });
    const body = xml.parse(await response.text()).Envelope?.Body;
    if (body?.Fault) {
      const message = body.Fault.faultstring;
      const code = message.match(/^(INVALID_ARGUMENT|NOT_FOUND|CONFLICT):/)?.[1] ??
        body.Fault.faultcode?.split('.').at(-1);
      throw failure(code, message);
    }
    if (!response.ok || !body || !Object.hasOwn(body, operation + 'Response')) {
      throw new Error(`Resposta SOAP inválida: ${operation}, HTTP ${response.status}`);
    }
    const payload = body[operation + 'Response'];
    if (verb === 'Delete') return payload.deleted === 'true' || payload.deleted === '1';
    if (verb === 'List') return array(payload.item).map(item => soapRecord(item, result));
    return soapRecord(payload[result.toLowerCase()], result);
  };
}

function buildGrpc(address) {
  const client = new Catalog(address, grpc.credentials.createInsecure());
  const codes = {
    [grpc.status.INVALID_ARGUMENT]: 'INVALID_ARGUMENT',
    [grpc.status.NOT_FOUND]: 'NOT_FOUND',
    [grpc.status.FAILED_PRECONDITION]: 'CONFLICT',
    [grpc.status.ALREADY_EXISTS]: 'CONFLICT',
  };
  return {
    close: () => client.close(),
    call: (operation, input) => new Promise((resolve, reject) => {
      client[operation](input, { deadline: Date.now() + timeoutMs }, (error, response) => {
        if (error) {
          reject(failure(codes[error.code] ?? grpc.status[error.code], error.details));
          return;
        }
        const { verb, result } = describe(operation, input);
        const key = verb === 'List' ? 'item' : verb === 'Delete' ? 'deleted' : result.toLowerCase();
        resolve(response[key]);
      });
    }),
  };
}

export async function validateWsdl(address) {
  const response = await fetch(`http://${address}/soap?wsdl`, { signal: AbortSignal.timeout(timeoutMs) });
  if (!response.ok) throw new Error(`WSDL HTTP ${response.status}`);
  const wsdl = await response.text();
  if (XMLValidator.validate(wsdl) !== true) throw new Error('WSDL inválido');
  const soap = require('soap');
  const generatedClient = await soap.createClientAsync(`http://${address}/soap?wsdl`, {
    wsdl_options: { timeout: timeoutMs },
  });
  if (typeof generatedClient.ListPlaylistSongsAsync !== 'function') throw new Error('Operação ausente no WSDL');
  const [result] = await generatedClient.GetSongAsync({ id: 1 }, { timeout: timeoutMs });
  if (result.song?.id !== 1 || result.song?.name !== 'Música 0001') {
    throw new Error('Cliente criado pelo WSDL não conseguiu consultar a música');
  }
}

async function availableAddress() {
  const server = createServer();
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const port = server.address().port;
  await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
  return { port, address: `127.0.0.1:${port}` };
}

export async function withService(language, protocol, use) {
  const { port, address } = await availableAddress();
  const [command, entry] = language === 'javascript' ?
    [process.execPath, 'javascript/server.mjs'] : [python, 'python/server.py'];
  const child = spawn(command, [entry, protocol, String(port)], {
    cwd: workdir,
    env: { ...process.env, HOST: '127.0.0.1', PYTHONUNBUFFERED: '1' },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let output = '';
  let ready = false;
  let spawnError;
  child.on('error', error => { spawnError = error; });
  for (const pipe of [child.stdout, child.stderr]) {
    pipe.on('data', chunk => {
      output = (output + chunk).slice(-8192);
      ready ||= /\bREADY\b/.test(output);
    });
  }
  const closed = new Promise(resolve => child.once('close', resolve));
  const builder = { rest: buildRest, graphql: buildGraphQL, soap: buildSoap }[protocol];
  let client;
  try {
    const deadline = performance.now() + 10000;
    while (!ready && !spawnError && child.exitCode === null && performance.now() < deadline) {
      await delay(30);
    }
    if (!ready) {
      const reason = spawnError ?? (output || (child.exitCode === null ? 'tempo de inicialização excedido' : `código ${child.exitCode}`));
      throw new Error(`${language}/${protocol} não iniciou: ${reason}`);
    }
    client = builder ? { call: builder(address) } : buildGrpc(address);
    return await use((operation, input = {}) => client.call(operation, input), address);
  } finally {
    client?.close?.();
    if (child.exitCode === null && child.signalCode === null) child.kill('SIGTERM');
    const force = setTimeout(() => child.kill('SIGKILL'), 1500);
    await closed;
    clearTimeout(force);
  }
}
