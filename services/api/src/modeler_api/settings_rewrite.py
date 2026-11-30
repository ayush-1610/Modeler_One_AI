"""The one-time rewrite of the agents' stored settings into the form their provider serves (the audit of 2026-11-28,
LLM-09; plan 2026-11-28-one-journey P21), run once by an operator on the server.

The admin console offered Bedrock's Claude ids for the Claude API too, so settings saved before 2026-11-28 keep
"anthropic.claude-…" for the Claude API (and a bare "claude-…" may be stored for Bedrock). Since then such a setting is
read in its provider's form (`platform_settings._served_form`), but the file still holds the old form, and the chain's
own write keeps it. This writes each such setting in its provider's form (`AgentSettings.rewrite_served`): the setting
keeps who made it, when and why; a history row says what the rewrite changed, by whom and why; no earlier row is edited.
Each agent's change is an audit event (`admin.agent.rewrite`, its before and after) on the platform owner's chain, the
chain the console's own changes go to (`keycloak_connect.owner_chains`), or on `_platform` when the owner's company
cannot be read from Keycloak. The events are written before the settings: an audit that fails (its database mirror
down) leaves the settings as they were and says so, and a second run audits and rewrites them then. A run after a
rewrite finds nothing to rewrite and writes no event, so it is safe to repeat.

    uv run python -m modeler_api.settings_rewrite --by "<who runs it>" --reason "<why>"
"""

from __future__ import annotations

import argparse
import sys

from modeler_api import keycloak_admin as kc
from modeler_api import platform_settings as ps
from modeler_api.config import Settings, get_settings
from modeler_api.keycloak_connect import NO_OWNER_CHAIN, owner_chains
from modeler_api.part11 import audit_mirror, log_command
from modeler_project import FileProjectStore

REASON = "settings saved before 2026-11-28 written in the form their provider serves (the audit's LLM-09)"


class RewriteError(RuntimeError):
    """The rewrite cannot run; the message says what to do."""


def _chains(settings: Settings) -> list[str]:
    """Where the console's own changes are audited: the platform owner's companies, else `_platform`."""
    try:
        return owner_chains(kc.directory_for(settings)) or [NO_OWNER_CHAIN]
    except (kc.DirectoryError, ps.SettingsError):
        return [NO_OWNER_CHAIN]


def rewrite(settings: Settings, *, by: str, reason: str = REASON) -> str:
    """Rewrite the stored settings once and audit each change. What happened, in words."""
    if not settings.read_root:
        raise RewriteError("MODELER_READ_ROOT is not set: run this on the server, with the API's settings")
    if not by.strip():
        raise RewriteError("say who runs it (--by), for the audit trail")
    # where the events go is known before anything changes; the events are written before the settings
    chains = _chains(settings)
    store = FileProjectStore(settings.read_root, audit_mirror=audit_mirror(settings))

    def audited(changes: list[dict]) -> None:
        try:
            for tenant in chains:
                trail = store.audit(tenant)
                for change in changes:
                    trail.append(actor=by.strip(), action="admin.agent.rewrite", resource_type="platform",
                                 resource_id=change["agent"], before=change["before"], after=change["after"],
                                 reason=reason.strip())
        except Exception as exc:                  # the trail or its database mirror refused: no setting is written
            raise RewriteError(f"the audit trail refused the rewrite ({type(exc).__name__}: {exc}); no setting was "
                               "rewritten: run it again once the audit database answers") from exc

    changes = ps.AgentSettings(settings.read_root).rewrite_served(by=by.strip(), reason=reason, audit=audited)
    if not changes:
        return "nothing to rewrite: every agent's setting is stored in the form its provider serves"
    said = "; ".join(f"{c['agent']} {c['before']['model']} → {c['after']['model']}" for c in changes)
    return (f"rewrote {', '.join(c['agent'] for c in changes)} ({said}); audited on {', '.join(chains)}. A second run "
            "finds nothing to rewrite.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m modeler_api.settings_rewrite",
                                     description="Rewrite the agents' stored settings in their provider's form, once.")
    parser.add_argument("--by", required=True, help="who runs it, for the audit trail")
    parser.add_argument("--reason", default=REASON)
    args = parser.parse_args(argv)
    settings = get_settings()
    log_command(settings)  # a failed audit write's lines, kept where QA reads them
    try:
        print(rewrite(settings, by=args.by, reason=args.reason))
    except (RewriteError, ps.SettingsError) as exc:
        print(f"settings rewrite: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
