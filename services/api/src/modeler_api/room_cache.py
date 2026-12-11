"""The Data room as assembled from its store's files, kept per project until one of them changes (moved from
`dataroom_api` so `slots_api` reads the same room for D-15 without importing a router, T47)."""

from __future__ import annotations

import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path

from modeler_project import ArtifactKind
from modeler_project.dataroom import DataRoomStore, DataRoomView, room_view
from modeler_project.dataroom.slot_review import EVIDENCE_PREFIX


class _Memo[K, V]:
    """What this process made from files, the most recently used `keep` of them. Not a job's state (coupling C8): every
    key names exactly what its value was made from (the store's folder and its files' sha256, a file's sha256), so another worker that holds
    none, or an older one, makes it again and never serves one made from other files."""

    def __init__(self, keep: int) -> None:
        self.keep = keep
        self.lock = threading.Lock()
        self.items: OrderedDict[K, V] = OrderedDict()

    def get(self, key: K, make: Callable[[], V], still: Callable[[], bool] | None = None) -> V:
        """The value kept for `key`, else made; kept only when `still()` says what it was made from is still what the
        key names (a write while it was made would file a newer value under the older key)."""
        with self.lock:
            if key in self.items:
                self.items.move_to_end(key)
                return self.items[key]
        value = make()
        if still is not None and not still():
            return value
        with self.lock:
            self.items[key] = value
            while len(self.items) > self.keep:
                self.items.popitem(last=False)
        return value


_SKIP = {"run.json", "uploads.json"}       # neither changes the room (the files read do, in files.json); nor do the
# publications' records (publications/<id>.json), which say what each send rested on
_rooms: _Memo[tuple[str, str, str, str], DataRoomView] = _Memo(8)   # (tenant, project, folder, stamp) -> the room


def _stamp(base: Path | None) -> str:
    """What the room is assembled from, as it stands (T94): every file of the store but the run's and the uploads'
    records, each by its path and the sha256 of its bytes, and the slot review's evidence (`slot_mw`, T69: the
    project's `ev-sr*` evidence, each by its versions' names, written once). Never a file's time or size: a rewrite in
    the same clock tick with the same size (a withheld flag, a decision of equal length) must give a new room (D-15)."""
    digest = hashlib.sha256()
    if base is not None and base.is_dir():
        for path in sorted(base.rglob("*")):
            name = path.name
            if (name.startswith(".") or name.endswith(".lock") or (path.parent == base and name in _SKIP)
                    or path.relative_to(base).parts[0] == "publications" or not path.is_file()):
                continue
            try:
                with path.open("rb") as handle:
                    content = hashlib.file_digest(handle, "sha256").hexdigest()
            except FileNotFoundError:           # removed while listed: it is not part of the room
                continue
            digest.update(f"{path.relative_to(base)}|{content}\n".encode())
    evidence = base.parent / "artifacts" / ArtifactKind.EVIDENCE.value if base is not None else None
    if evidence is not None and evidence.is_dir():
        for item in sorted(evidence.glob(f"{EVIDENCE_PREFIX}*")):
            try:
                versions = sorted(v.name for v in item.iterdir()) if item.is_dir() else []
            except FileNotFoundError:
                continue
            digest.update(f"evidence/{item.name}|{','.join(versions)}\n".encode())
    return digest.hexdigest()


def room_of(room: DataRoomStore) -> DataRoomView:
    """The project's room, assembled again only when a file it is made from changed since it was last assembled. Kept
    by the store's own folder too (T94): two stores with the same tenant and project ids never share a room. A store
    that keeps no files (no folder to name) is assembled each time."""
    if room.base is None:
        return room_view(room)
    stamp = _stamp(room.base)
    key = (room.ws.tenant_id, room.ws.project_id, str(room.base.resolve()), stamp)
    return _rooms.get(key, lambda: room_view(room), still=lambda: _stamp(room.base) == stamp)
