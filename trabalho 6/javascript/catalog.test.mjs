import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createCatalog } from './catalog.mjs';

const seed = {
  users: [{ id: 1, name: 'Lia', age: 30 }],
  songs: [{ id: 1, name: 'A', artist: 'B' }, { id: 2, name: 'C', artist: 'D' }],
  playlists: [],
};

test('validates playlist relationships before updating and preserves song order', () => {
  const catalog = createCatalog(seed);
  const playlist = catalog.create('playlists', { name: '  Curso ', ownerId: 1, songIds: [2, 1] });
  assert.deepEqual(playlist, { id: 1, name: 'Curso', ownerId: 1, songIds: [2, 1] });
  assert.deepEqual(catalog.listPlaylistSongs(1).map(({ id }) => id), [2, 1]);
  assert.deepEqual(catalog.listSongPlaylists(2), [playlist]);
  assert.deepEqual(catalog.listUserPlaylists(1), [playlist]);
  assert.throws(() => catalog.update('playlists', 1, { name: 'X', ownerId: 1, songIds: [2, 3] }), { code: 'NOT_FOUND' });
  assert.throws(() => catalog.update('playlists', 1, { name: 'X', ownerId: 1, songIds: [2, 2] }), { code: 'INVALID_ARGUMENT' });
  assert.deepEqual(catalog.get('playlists', 1), playlist);
  assert.throws(() => catalog.remove('songs', 2), { code: 'CONFLICT' });
  assert.throws(() => catalog.remove('users', 1), { code: 'CONFLICT' });
  assert.equal(catalog.remove('playlists', 1), true);
  assert.equal(catalog.remove('songs', 2), true);
  assert.equal(catalog.remove('users', 1), true);
});

test('rejects invalid input and assigns monotonic identifiers', () => {
  const catalog = createCatalog(seed);
  assert.throws(() => catalog.get('users', '1'), { code: 'INVALID_ARGUMENT' });
  assert.throws(() => catalog.create('users', { name: '', age: 0 }), { code: 'INVALID_ARGUMENT' });
  assert.throws(() => catalog.create('users', { name: 'N', age: -1 }), { code: 'INVALID_ARGUMENT' });
  assert.throws(() => catalog.create('users', { name: 'N', age: '0' }), { code: 'INVALID_ARGUMENT' });
  assert.equal(catalog.create('users', { name: 'N', age: 0 }).id, 2);
  catalog.remove('users', 2);
  assert.equal(catalog.create('users', { name: 'N', age: 0 }).id, 3);
});

test('rejects text that cannot travel through every protocol before saving it', () => {
  const catalog = createCatalog(seed);
  for (const name of ['\ud800', 'A\u0001B', '\uffff']) {
    assert.throws(() => catalog.create('users', { name, age: 0 }), { code: 'INVALID_ARGUMENT' });
  }
  assert.deepEqual(catalog.list('users'), seed.users);
  assert.equal(catalog.create('users', { name: '🎵', age: 0 }).id, 2);
});
