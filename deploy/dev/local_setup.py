"""Record a company's data permission and the model choice for a LOCAL DEV run, without Admin.

The DEV sign-in (`DevVerifier`) holds no `modeler-admin` role, so a local run cannot open Admin: every company stays
in-house only and the Data room pauses at A6 for want of an allowed model (T3-S1). This script makes the same
project-model calls Admin does (`DataPermissions.set`, `platform_settings.set_chain`) and writes the same audit events,
so what a local run records is audited as Admin's changes are. It changes no auth and gives DevVerifier no role.

    MODELER_DEV_AUTH=1 MODELER_READ_ROOT=/path/to/store uv run python deploy/dev/local_setup.py \
        --service groq --service nvidia --reference "synthetic demo data, no client" --chain qwen-coder

It refuses unless MODELER_DEV_AUTH is set and the API address is local. A cloud service needs the client's written
permission by its reference: for the validation set's made-up data the reference names that instead. Prints what it
recorded, never a key.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from urllib.parse import urlparse

ACTOR = "dev-user"          # the DevVerifier principal's `sub`
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "[::1]"}
TRUE = {"1", "true", "yes", "on"}


class Refused(Exception):
    """The setup is not for this run (not DEV auth, not a local API, nothing to record)."""


def _check_local(env: Mapping[str, str], api_url: str) -> None:
    if env.get("MODELER_DEV_AUTH", "").strip().lower() not in TRUE:
        raise Refused("refused: MODELER_DEV_AUTH is not set. This script is for a local DEV run only; on a real "
                      "deployment an administrator records the permission in Admin → Companies.")
    host = (urlparse(api_url).hostname or "").lower()
    if host not in LOCAL_HOSTS:
        raise Refused(f"refused: the API address {api_url!r} is not local (localhost, 127.0.0.1 or ::1).")


def run(argv: Sequence[str] | None = None, env: Mapping[str, str] | None = None) -> int:
    env = os.environ if env is None else env
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--tenant", default="dev", help="the company (tenant) id; the DEV sign-in is 'dev'")
    parser.add_argument("--service", action="append", default=[], help="a cloud service to allow (groq, nvidia, ...)")
    parser.add_argument("--reference", default="", help="the permission's reference (required with --service)")
    parser.add_argument("--expires", default="", help="end date YYYY-MM-DD (default: 30 days from today)")
    parser.add_argument("--chain", action="append", default=[], help="a model choice id, in order (qwen-coder, claude, ...)")
    parser.add_argument("--reason", default="local DEV run setup (deploy/dev/local_setup.py)")
    parser.add_argument("--read-root", default=env.get("MODELER_READ_ROOT", ""))
    parser.add_argument("--api-url", default=env.get("MODELER_API_URL", "http://127.0.0.1:8000"))
    args = parser.parse_args(argv)
    try:
        _check_local(env, args.api_url)
        if not args.service and not args.chain:
            raise Refused("nothing to record: give --service (with --reference) and/or --chain")
        if not args.read_root:
            raise Refused("refused: set MODELER_READ_ROOT (or --read-root) to the API's project store.")
        if "://" in args.read_root and not args.read_root.startswith("file://"):
            raise Refused(f"refused: the project store {args.read_root!r} is not a local path.")
    except Refused as exc:
        print(exc, file=sys.stderr)
        return 2

    from modeler_api import platform_settings as ps
    from modeler_api.config import Settings
    from modeler_api.part11 import audit_mirror
    from modeler_project import FileProjectStore
    from modeler_project.data_permissions import DataPermissions, PermissionError_

    store = FileProjectStore(args.read_root, audit_mirror=audit_mirror(Settings(read_root=args.read_root)))
    try:
        if args.service:
            ends = args.expires or (datetime.now(UTC).date() + timedelta(days=30)).isoformat()
            permissions = DataPermissions(store, args.tenant)
            # `set` replaces the whole record: keep the services an earlier run allowed
            services = dict(permissions.doc().get("services", {}))
            services |= {s: {"basis": "local DEV run", "reference": args.reference, "expires": ends} for s in args.service}
            permissions.set(in_house_only=False, by=ACTOR, reason=args.reason, services=services)
            print(f"data permission recorded for {args.tenant!r}: {', '.join(services)} (new ones until {ends})")
        if args.chain:
            before = ps.chain_doc(args.read_root)["choices"]
            entry = ps.set_chain(args.read_root, args.chain, by=ACTOR, reason=args.reason)
            store.audit(args.tenant).append(actor=ACTOR, action="admin.agent.chain", resource_type="platform",
                                            resource_id="chain", before={"choices": before},
                                            after={"choices": entry["choices"]}, reason=args.reason)
            print(f"model choice recorded: {', '.join(entry['choices'])}")
    except (PermissionError_, ps.SettingsError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
