import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { targets, validateWsdl, withService } from './client.mjs';

const seed = JSON.parse(readFileSync(new URL('./contracts/seed.json', import.meta.url), 'utf8'));
const songsById = new Map(seed.songs.map(song => [song.id, song]));
const firstPlaylistSongs = seed.playlists[0].songIds.map(id => songsById.get(id));

for (const [language, protocol] of targets) {
  test(`${language}/${protocol} — contrato do catálogo`, async () => {
    await withService(language, protocol, async (call, address) => {
      if (protocol === 'soap') await validateWsdl(address);
      const fails = (operation, input, code) =>
        assert.rejects(() => call(operation, input), { code });

      assert.equal((await call('ListUsers')).length, 100);
      assert.equal((await call('ListSongs')).length, 1000);
      assert.equal((await call('ListPlaylists')).length, 100);
      assert.deepEqual(await call('ListPlaylistSongs', { id: 1 }), firstPlaylistSongs);
      assert.ok((await call('ListUserPlaylists', { id: 1 })).some(p => p.id === 1));
      assert.ok((await call('ListSongPlaylists', { id: 1 })).some(p => p.id === 1));

      const user = await call('CreateUser', { name: ' Ligia & Ana ', age: 0 });
      assert.deepEqual(user, { id: 101, name: 'Ligia & Ana', age: 0 });
      assert.deepEqual(await call('GetUser', { id: user.id }), user);
      assert.deepEqual(await call('ListUserPlaylists', { id: user.id }), []);
      const updatedUser = { ...user, name: 'Lígia', age: 24 };
      assert.deepEqual(await call('UpdateUser', updatedUser), updatedUser);

      const song = await call('CreateSong', { name: 'Água & Sol', artist: 'A < B' });
      assert.deepEqual(song, { id: 1001, name: 'Água & Sol', artist: 'A < B' });
      assert.deepEqual(await call('GetSong', { id: song.id }), song);
      assert.deepEqual(await call('ListSongPlaylists', { id: song.id }), []);
      const updatedSong = { ...song, artist: 'B' };
      assert.deepEqual(await call('UpdateSong', updatedSong), updatedSong);

      const input = { name: 'Fim de tarde', ownerId: user.id, songIds: [song.id, 1] };
      const playlist = await call('CreatePlaylist', input);
      assert.deepEqual(playlist, { id: 101, ...input });
      assert.deepEqual(await call('GetPlaylist', { id: playlist.id }), playlist);
      assert.deepEqual(await call('ListUserPlaylists', { id: user.id }), [playlist]);
      assert.deepEqual(await call('ListSongPlaylists', { id: song.id }), [playlist]);
      assert.deepEqual((await call('ListPlaylistSongs', { id: playlist.id })).map(s => s.id), [song.id, 1]);

      await fails('CreateUser', { name: ' ', age: -1 }, 'INVALID_ARGUMENT');
      await fails('CreateSong', { name: 'Título', artist: '' }, 'INVALID_ARGUMENT');
      await fails('CreatePlaylist', { ...input, songIds: [] }, 'INVALID_ARGUMENT');
      await fails('CreatePlaylist', { ...input, songIds: [1, 1] }, 'INVALID_ARGUMENT');
      await fails('CreatePlaylist', { ...input, songIds: [999999, 999999] }, 'INVALID_ARGUMENT');
      await fails('CreatePlaylist', { ...input, ownerId: 999999 }, 'NOT_FOUND');
      await fails('CreatePlaylist', { ...input, songIds: [999999] }, 'NOT_FOUND');
      await fails('GetUser', { id: 0 }, 'INVALID_ARGUMENT');
      await fails('GetSong', { id: 999999 }, 'NOT_FOUND');
      await fails('ListPlaylistSongs', { id: 999999 }, 'NOT_FOUND');
      await fails('DeleteUser', { id: user.id }, 'CONFLICT');
      await fails('DeleteSong', { id: song.id }, 'CONFLICT');

      const updatedPlaylist = { ...playlist, name: 'Outra lista', songIds: [song.id] };
      assert.deepEqual(await call('UpdatePlaylist', updatedPlaylist), updatedPlaylist);
      assert.equal(await call('DeletePlaylist', { id: playlist.id }), true);
      assert.equal(await call('DeleteSong', { id: song.id }), true);
      assert.equal(await call('DeleteUser', { id: user.id }), true);
      await fails('GetPlaylist', { id: playlist.id }, 'NOT_FOUND');
      await fails('GetSong', { id: song.id }, 'NOT_FOUND');
      await fails('GetUser', { id: user.id }, 'NOT_FOUND');

      if (protocol === 'rest') {
        const response = await fetch(`http://${address}/users`, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: '{"name":"Ana","age":18.0}',
        });
        assert.equal(response.status, 201);
        assert.equal((await response.json()).age, 18);
      }

      if (protocol === 'soap') {
        const response = await fetch(`http://${address}/soap`, {
          method: 'POST',
          headers: { 'content-type': 'text/xml', soapaction: '"CreateSong"' },
          body: '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" ' +
            'xmlns:c="urn:trabalho6:catalog"><s:Body><c:CreateSong>' +
            '<c:name>A <![CDATA[B]]><![CDATA[ ]]>C</c:name><c:artist><![CDATA[A & <B>]]></c:artist>' +
            '</c:CreateSong></s:Body></s:Envelope>',
        });
        assert.equal(response.status, 200);
        await response.text();
        assert.deepEqual(await call('GetSong', { id: song.id + 1 }), {
          id: song.id + 1, name: 'A B C', artist: 'A & <B>',
        });
      }
    });
  });
}
