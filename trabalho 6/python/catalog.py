import re
from dataclasses import dataclass
from threading import Lock


MAX_INT = 2**31 - 1
INVALID_XML_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
FIELDS = {
    "User": ("name", "age"),
    "Song": ("name", "artist"),
    "Playlist": ("name", "ownerId", "songIds"),
}


@dataclass(frozen=True)
class Operation:
    action: str
    resource: str
    fields: tuple[str, ...]
    result: str
    verb: str
    path: str


OPERATIONS = {}
for resource, fields in FIELDS.items():
    collection = f"/{resource.lower()}s"
    member = collection + "/{id}"
    item = resource.lower()
    OPERATIONS[f"List{resource}s"] = Operation("list", resource, (), "item", "GET", collection)
    OPERATIONS[f"Get{resource}"] = Operation("get", resource, ("id",), item, "GET", member)
    OPERATIONS[f"Create{resource}"] = Operation("create", resource, fields, item, "POST", collection)
    OPERATIONS[f"Update{resource}"] = Operation("update", resource, ("id", *fields), item, "PUT", member)
    OPERATIONS[f"Delete{resource}"] = Operation("delete", resource, ("id",), "deleted", "DELETE", member)

OPERATIONS.update({
    "ListUserPlaylists": Operation("related", "User", ("id",), "item", "GET", "/users/{id}/playlists"),
    "ListPlaylistSongs": Operation("related", "Playlist", ("id",), "item", "GET", "/playlists/{id}/songs"),
    "ListSongPlaylists": Operation("related", "Song", ("id",), "item", "GET", "/songs/{id}/playlists"),
})


class CatalogError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def integer(value, field, minimum=1):
    if type(value) is not int or not minimum <= value <= MAX_INT:
        raise CatalogError("INVALID_ARGUMENT", f"{field} must be an integer from {minimum} to {MAX_INT}")
    return value


def label(value, field):
    trimmed = value.strip() if isinstance(value, str) else ""
    if not 1 <= len(trimmed) <= 200 or INVALID_XML_TEXT.search(value):
        raise CatalogError("INVALID_ARGUMENT", f"{field} must contain 1 to 200 valid characters")
    return trimmed


class Catalog:
    def __init__(self, seed):
        self.items = {
            kind: {item["id"]: item for item in seed[f"{kind.lower()}s"]}
            for kind in FIELDS
        }
        self.next_id = {kind: max(items, default=0) + 1 for kind, items in self.items.items()}
        self.lock = Lock()

    def call(self, name, data):
        op = OPERATIONS[name]
        with self.lock:
            return getattr(self, f"_{op.action}")(op.resource, data)

    def _list(self, resource, data):
        return list(self.items[resource].values())

    def _require(self, resource, key, field="id"):
        key = integer(key, field)
        try:
            return self.items[resource][key]
        except KeyError:
            raise CatalogError("NOT_FOUND", f"{resource} {key} was not found") from None

    def _get(self, resource, data):
        return self._require(resource, data.get("id"))

    def _attributes(self, resource, data):
        name = label(data.get("name"), "name")
        if resource == "User":
            return {"name": name, "age": integer(data.get("age"), "age", 0)}
        if resource == "Song":
            return {"name": name, "artist": label(data.get("artist"), "artist")}

        owner_id = integer(data.get("ownerId"), "ownerId")
        song_ids = data.get("songIds")
        if not isinstance(song_ids, (list, tuple)) or not song_ids:
            raise CatalogError("INVALID_ARGUMENT", "songIds must be a nonempty list")
        song_ids = [integer(song_id, "songIds") for song_id in song_ids]
        if len(set(song_ids)) != len(song_ids):
            raise CatalogError("INVALID_ARGUMENT", "songIds must not contain duplicates")
        self._require("User", owner_id, "ownerId")
        for song_id in song_ids:
            self._require("Song", song_id, "songIds")
        return {"name": name, "ownerId": owner_id, "songIds": song_ids}

    def _create(self, resource, data):
        key = self.next_id[resource]
        values = self._attributes(resource, data)
        if key > MAX_INT:
            raise CatalogError("CONFLICT", f"No more {resource} IDs are available")
        item = {"id": key, **values}
        self.items[resource][key] = item
        self.next_id[resource] += 1
        return item

    def _update(self, resource, data):
        key = self._get(resource, data)["id"]
        item = {"id": key, **self._attributes(resource, data)}
        self.items[resource][key] = item
        return item

    def _delete(self, resource, data):
        key = self._get(resource, data)["id"]
        if resource != "Playlist" and self._related(resource, data):
            raise CatalogError("CONFLICT", f"{resource} {key} is referenced by a playlist")
        del self.items[resource][key]
        return True

    def _related(self, resource, data):
        item = self._get(resource, data)
        if resource == "Playlist":
            return [self.items["Song"][key] for key in item["songIds"]]
        playlists = self.items["Playlist"].values()
        if resource == "User":
            return [playlist for playlist in playlists if playlist["ownerId"] == item["id"]]
        return [playlist for playlist in playlists if item["id"] in playlist["songIds"]]
