const maxInt = 2_147_483_647;
const resources = ['users', 'songs', 'playlists'];
const invalidXmlText = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\uD800-\uDFFF\uFFFE\uFFFF]/u;

export class CatalogError extends Error {
  constructor(code, message) {
    super(message);
    this.code = code;
  }
}

function integer(value, field, minimum = 1) {
  if (!Number.isInteger(value) || value < minimum || value > maxInt) {
    throw new CatalogError('INVALID_ARGUMENT', `${field} exige um inteiro entre ${minimum} e ${maxInt}`);
  }
  return value;
}

function text(value, field) {
  const trimmed = typeof value === 'string' ? value.trim() : '';
  if (!trimmed || [...trimmed].length > 200 || invalidXmlText.test(value)) {
    throw new CatalogError('INVALID_ARGUMENT', `${field} exige um texto válido de 1 a 200 caracteres`);
  }
  return trimmed;
}

export function createCatalog(seed) {
  const tables = Object.fromEntries(resources.map(type => [
    type,
    new Map(seed[type].map(item => [item.id, item])),
  ]));
  const next = Object.fromEntries(resources.map(type => [
    type,
    seed[type].reduce((highest, item) => Math.max(highest, item.id), 0) + 1,
  ]));

  function get(type, id) {
    const item = tables[type].get(integer(id, 'id'));
    if (!item) throw new CatalogError('NOT_FOUND', `${type}/${id} não existe`);
    return item;
  }

  function list(type) {
    return [...tables[type].values()];
  }

  function fields(type, input) {
    const data = input ?? {};
    const name = text(data.name, 'name');
    if (type === 'users') return { name, age: integer(data.age, 'age', 0) };
    if (type === 'songs') return { name, artist: text(data.artist, 'artist') };

    const ownerId = integer(data.ownerId, 'ownerId');
    if (!Array.isArray(data.songIds) || data.songIds.length === 0 || new Set(data.songIds).size !== data.songIds.length) {
      throw new CatalogError('INVALID_ARGUMENT', 'songIds exige uma ou mais músicas distintas');
    }
    const songIds = data.songIds.map(id => integer(id, 'songIds'));
    get('users', ownerId);
    for (const id of songIds) get('songs', id);
    return { name, ownerId, songIds };
  }

  function create(type, input) {
    const item = { id: integer(next[type], 'id'), ...fields(type, input) };
    tables[type].set(item.id, item);
    next[type] += 1;
    return item;
  }

  function update(type, id, input) {
    get(type, id);
    const item = { id, ...fields(type, input) };
    tables[type].set(id, item);
    return item;
  }

  function listUserPlaylists(id) {
    get('users', id);
    return list('playlists').filter(playlist => playlist.ownerId === id);
  }

  function listPlaylistSongs(id) {
    return get('playlists', id).songIds.map(songId => get('songs', songId));
  }

  function listSongPlaylists(id) {
    get('songs', id);
    return list('playlists').filter(playlist => playlist.songIds.includes(id));
  }

  function remove(type, id) {
    get(type, id);
    if ((type === 'users' && listUserPlaylists(id).length) ||
        (type === 'songs' && listSongPlaylists(id).length)) {
      throw new CatalogError('CONFLICT', `${type}/${id} está em uso por uma playlist`);
    }
    return tables[type].delete(id);
  }

  return { create, get, list, update, remove, listUserPlaylists, listPlaylistSongs, listSongPlaylists };
}
