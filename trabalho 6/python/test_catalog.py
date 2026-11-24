import unittest

from catalog import Catalog, CatalogError


class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog({
            "users": [{"id": 1, "name": "Ada", "age": 30}],
            "songs": [{"id": 1, "name": "Samba", "artist": "Bia"},
                      {"id": 2, "name": "Forró", "artist": "Cris"}],
            "playlists": [],
        })

    def test_playlist_keeps_order_and_can_be_queried_from_both_sides(self):
        data = {"name": "  Favoritas ", "ownerId": 1, "songIds": [2, 1]}
        playlist = {"id": 1, "name": "Favoritas", "ownerId": 1, "songIds": [2, 1]}
        self.assertEqual(self.catalog.call("CreatePlaylist", data), playlist)
        self.assertEqual(self.catalog.call("ListUserPlaylists", {"id": 1}), [playlist])
        self.assertEqual(self.catalog.call("ListSongPlaylists", {"id": 2}), [playlist])
        songs = self.catalog.call("ListPlaylistSongs", {"id": 1})
        self.assertEqual([song["id"] for song in songs], [2, 1])

    def test_references_block_deletion_until_playlist_is_removed(self):
        self.catalog.call("CreatePlaylist", {"name": "Músicas", "ownerId": 1, "songIds": [1]})
        for operation in ("DeleteUser", "DeleteSong"):
            with self.assertRaises(CatalogError) as error:
                self.catalog.call(operation, {"id": 1})
            self.assertEqual(error.exception.code, "CONFLICT")
        self.assertTrue(self.catalog.call("DeletePlaylist", {"id": 1}))
        self.assertTrue(self.catalog.call("DeleteSong", {"id": 1}))
        self.assertTrue(self.catalog.call("DeleteUser", {"id": 1}))

    def test_validation_rejects_invalid_and_missing_values(self):
        cases = [
            ("CreateUser", {"name": "Ada", "age": True}, "INVALID_ARGUMENT"),
            ("GetUser", {"id": "1"}, "INVALID_ARGUMENT"),
            ("CreatePlaylist", {"name": "Músicas", "ownerId": 1, "songIds": []}, "INVALID_ARGUMENT"),
            ("CreatePlaylist", {"name": "Músicas", "ownerId": 1, "songIds": [1, 1]}, "INVALID_ARGUMENT"),
            ("CreatePlaylist", {"name": "Músicas", "ownerId": 1, "songIds": [3]}, "NOT_FOUND"),
        ]
        for operation, data, code in cases:
            with self.subTest(operation=operation, data=data), self.assertRaises(CatalogError) as error:
                self.catalog.call(operation, data)
            self.assertEqual(error.exception.code, code)
        self.assertEqual(self.catalog.call("ListPlaylists", {}), [])

    def test_updates_return_new_values_and_deletion_does_not_recycle_ids(self):
        updated = self.catalog.call("UpdateUser", {"id": 1, "name": "Ada Nova", "age": 31})
        self.assertEqual(updated, {"id": 1, "name": "Ada Nova", "age": 31})
        self.catalog.call("DeleteUser", {"id": 1})
        self.assertEqual(self.catalog.call("CreateUser", {"name": "Bia", "age": 28})["id"], 2)

    def test_invalid_wire_text_is_rejected_before_saving(self):
        for name in ("\ud800", "A\u0001B", "\uffff"):
            with self.assertRaises(CatalogError) as error:
                self.catalog.call("CreateUser", {"name": name, "age": 0})
            self.assertEqual(error.exception.code, "INVALID_ARGUMENT")
        self.assertEqual(len(self.catalog.call("ListUsers", {})), 1)
        self.assertEqual(self.catalog.call("CreateUser", {"name": "🎵", "age": 0})["id"], 2)
