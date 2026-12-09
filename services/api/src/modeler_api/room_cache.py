"""The Data room as assembled from its store's files, kept per project until one of them changes (moved from
`dataroom_api` so `slots_api` reads the same room for D-15 without importing a router, T47)."""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path

from modeler_project.dataroom import DataRoomStore, DataRoomView, room_view


class _Memo[K, V]:
    """What this process made from files, the most recently used `keep` of them. Not a job's state (coupling C8): every
    key names exactly what its value was made from (the store's stamp, a file's sha256), so another worker that holds
    none, or an older one, makes it again and never serves one made from other files."""

    def __init__(self, keep: int) -> None:
        self.keep = keep
        self.lock = threading.Lock()
        self.items: OrderedDict[K, V] = OrderedDict()

    def get(self, key: K, make: Callable[[], V]) -> V:
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
        value = make()
        with self.lock:
            self.items[key] = value
            while len(self.items) > self.keep:
                self.items.popitem(last=False)
        return value


_SKIP = {"run.json", "uploads.json"}       # neither changes the room (the files read do, in files.json); nor do the
# publications' records (publications/<id>.json), which say what each send rested on
_rooms: _Memo[tuple[str, str, str], DataRoomView] = _Memo(8)        # (tenant, project, stamp) -> the room


def _stamp(base: Path | None) -> str:
    """What the room is assembled from, as it stands: every file of the store but the run's and the uploads' records,
    each by its path, time and size."""
    digest = hashlib.sha256()
    if base is not None and base.is_dir():
        for path in sorted(base.rglob("*")):
            name = path.name
            if (name.startswith(".") or name.endswith(".lock") or (path.parent == base and name in _SKIP)
                    or path.relative_to(base).parts[0] == "publications" or not path.is_file()):
                continue
            stat = path.stat()
            digest.update(f"{path.relative_to(base)}|{stat.st_mtime_ns}|{stat.st_size}\n".encode())
    return digest.hexdigest()


def room_of(room: DataRoomStore) -> DataRoomView:
    """The project's room, assembled again only when a file it is made from changed since it was last assembled."""
    return _rooms.get((room.ws.tenant_id, room.ws.project_id, _stamp(room.base)), lambda: room_view(room))
