import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { fileURLToPath } from 'node:url';
import express from 'express';
import soap from 'soap';
import { GraphQLError } from 'graphql';
import { createSchema, createYoga } from 'graphql-yoga';
import grpc from '@grpc/grpc-js';
import protoLoader from '@grpc/proto-loader';
import { CatalogError, createCatalog } from './catalog.mjs';

const [protocol, portArgument] = process.argv.slice(2);
const port = Number(portArgument);
const host = process.env.HOST ?? '127.0.0.1';
const contract = name => new URL(`../contracts/${name}`, import.meta.url);
const resources = [
  ['users', 'user', 'User'],
  ['songs', 'song', 'Song'],
  ['playlists', 'playlist', 'Playlist'],
];
const relations = [
  ['/users/:id/playlists', 'ListUserPlaylists', 'listUserPlaylists', 'User', 'playlists'],
  ['/playlists/:id/songs', 'ListPlaylistSongs', 'listPlaylistSongs', 'Playlist', 'songs'],
  ['/songs/:id/playlists', 'ListSongPlaylists', 'listSongPlaylists', 'Song', 'playlists'],
];

if (!['rest', 'soap', 'graphql', 'grpc'].includes(protocol) ||
    !Number.isInteger(port) || port < 1 || port > 65535) {
  throw new Error('Uso: node javascript/server.mjs <rest|soap|graphql|grpc> <porta>');
}

function rpcOperations(catalog) {
  const methods = {};
  for (const [plural, singular, type] of resources) {
    methods[`List${type}s`] = () => ({ item: catalog.list(plural) });
    methods[`Get${type}`] = ({ id }) => ({ [singular]: catalog.get(plural, id) });
    methods[`Create${type}`] = input => ({ [singular]: catalog.create(plural, input) });
    methods[`Update${type}`] = input => ({ [singular]: catalog.update(plural, input.id, input) });
    methods[`Delete${type}`] = ({ id }) => ({ deleted: catalog.remove(plural, id) });
  }
  for (const [, operation, method] of relations) {
    methods[operation] = ({ id }) => ({ item: catalog[method](id) });
  }
  return methods;
}

function listenHttp(app) {
  createServer(app).listen(port, host, () => console.log('READY'));
}

function httpApp() {
  const app = express();
  app.disable('x-powered-by');
  app.disable('etag');
  return app;
}

function startRest(catalog) {
  const app = httpApp();
  const id = req => /^\d+$/.test(req.params.id) ? Number(req.params.id) : NaN;
  app.use(express.json({ limit: '64kb' }));

  for (const [plural] of resources) {
    const collection = `/${plural}`;
    const resource = `${collection}/:id`;
    app.get(collection, (_req, res) => res.json(catalog.list(plural)));
    app.post(collection, (req, res) => res.status(201).json(catalog.create(plural, req.body)));
    app.get(resource, (req, res) => res.json(catalog.get(plural, id(req))));
    app.put(resource, (req, res) => res.json(catalog.update(plural, id(req), req.body)));
    app.delete(resource, (req, res) => {
      catalog.remove(plural, id(req));
      res.status(204).end();
    });
  }
  for (const [path, , method] of relations) {
    app.get(path, (req, res) => res.json(catalog[method](id(req))));
  }
  app.use((_req, res) => res.status(404).json({ code: 'NOT_FOUND', message: 'Rota inexistente' }));
  app.use((error, _req, res, _next) => {
    if (error instanceof CatalogError) {
      const status = { INVALID_ARGUMENT: 400, NOT_FOUND: 404, CONFLICT: 409 };
      return res.status(status[error.code]).json({ code: error.code, message: error.message });
    }
    if ([400, 413, 415].includes(error.status)) {
      return res.status(error.status).json({ code: 'INVALID_ARGUMENT', message: 'Corpo JSON inválido' });
    }
    console.error(error);
    res.status(500).json({ code: 'INTERNAL', message: 'Erro interno' });
  });
  listenHttp(app);
}

function startGraphQL(catalog) {
  const resolvers = { Query: {}, Mutation: {} };
  const resolve = fn => (...args) => {
    try {
      return fn(...args);
    } catch (error) {
      if (!(error instanceof CatalogError)) throw error;
      throw new GraphQLError(error.message, { extensions: { code: error.code } });
    }
  };

  for (const [plural, singular, type] of resources) {
    resolvers.Query[plural] = () => catalog.list(plural);
    resolvers.Query[singular] = resolve((_, { id }) => catalog.get(plural, id));
    resolvers.Mutation[`create${type}`] = resolve((_, { input }) => catalog.create(plural, input));
    resolvers.Mutation[`update${type}`] = resolve((_, { id, input }) => catalog.update(plural, id, input));
    resolvers.Mutation[`delete${type}`] = resolve((_, { id }) => catalog.remove(plural, id));
  }
  for (const [, , method, type, field] of relations) {
    resolvers[type] = { [field]: resolve(({ id }) => catalog[method](id)) };
  }

  const typeDefs = readFileSync(contract('catalog.graphql'), 'utf8');
  listenHttp(createYoga({ schema: createSchema({ typeDefs, resolvers }), graphiql: false }));
}

function startSoap(catalog) {
  const app = httpApp();

  function badRequest(res) {
    return res.status(400).type('text/xml').send(
      '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body><soap:Fault>' +
      '<faultcode>soap:Client</faultcode><faultstring>INVALID_ARGUMENT: Corpo XML inválido</faultstring>' +
      '</soap:Fault></soap:Body></soap:Envelope>',
    );
  }

  app.post('/soap', express.raw({ type: ['text/xml', 'application/xml'], limit: '64kb', inflate: false }),
    (req, res, next) => {
      const xml = req.body?.toString();
      if (!xml || /<!(?:DOCTYPE|ENTITY)\b/i.test(xml)) return badRequest(res);
      if (xml.includes('<![CDATA[')) {
        // node-soap trims the text on each side of a CDATA boundary.
        const tokens = /<!--[\s\S]*?-->|<\?[\s\S]*?\?>|<!\[CDATA\[([\s\S]*?)\]\]>/g;
        req.body = Buffer.from(xml.replace(tokens, (token, text) => text === undefined ? token :
          text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')));
      }
      next();
    });
  app.use('/soap', (error, _req, res, next) => {
    if ([400, 413, 415].includes(error.status)) return badRequest(res);
    next(error);
  });

  const methods = Object.fromEntries(Object.entries(rpcOperations(catalog)).map(([name, fn]) => [
    name,
    input => {
      try {
        return fn(input ?? {});
      } catch (error) {
        if (!(error instanceof CatalogError)) throw error;
        throw { Fault: { faultcode: 'soap:Client', faultstring: `${error.code}: ${error.message}`, statusCode: 500 } };
      }
    },
  ]));
  const endpoint = new URL(process.env.SOAP_PUBLIC_URL ?? `http://127.0.0.1:${port}/soap`);
  if (!['http:', 'https:'].includes(endpoint.protocol) || endpoint.username || endpoint.password || endpoint.hash) {
    throw new Error('SOAP_PUBLIC_URL exige uma URL HTTP(S) sem credenciais ou fragmento');
  }
  const location = endpoint.href.replaceAll('&', '&amp;').replaceAll('"', '&quot;').replaceAll('<', '&lt;');
  const wsdl = readFileSync(contract('catalog.wsdl'), 'utf8')
    .replace('http://127.0.0.1:8080/soap', () => location);
  const int = value => /^[+-]?\d+$/.test(value) ? Number(value) : NaN;
  soap.listen(app, {
    path: '/soap',
    services: { Catalog: { CatalogPort: methods } },
    xml: wsdl,
    returnFault: true,
    suppressStack: true,
    customDeserializer: { int },
    callback(error) {
      if (error) throw error;
      listenHttp(app);
    },
  });
}

function startGrpc(catalog) {
  const definitions = protoLoader.loadSync(fileURLToPath(contract('catalog.proto')), { arrays: true });
  const { Catalog } = grpc.loadPackageDefinition(definitions).catalog;
  const methods = Object.fromEntries(Object.entries(rpcOperations(catalog)).map(([name, fn]) => [
    name,
    (call, reply) => {
      try {
        reply(null, fn(call.request));
      } catch (error) {
        if (error instanceof CatalogError) {
          const code = error.code === 'CONFLICT' ? grpc.status.FAILED_PRECONDITION : grpc.status[error.code];
          return reply({ code, message: error.message });
        }
        console.error(error);
        reply({ code: grpc.status.INTERNAL, message: 'Erro interno' });
      }
    },
  ]));
  const server = new grpc.Server();
  server.addService(Catalog.service, methods);
  server.bindAsync(`${host}:${port}`, grpc.ServerCredentials.createInsecure(), error => {
    if (error) throw error;
    console.log('READY');
  });
}

const catalog = createCatalog(JSON.parse(readFileSync(contract('seed.json'), 'utf8')));
const start = { rest: startRest, soap: startSoap, graphql: startGraphQL, grpc: startGrpc };
start[protocol](catalog);
