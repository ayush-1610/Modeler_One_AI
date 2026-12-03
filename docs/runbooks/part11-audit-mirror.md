# The Part 11 database did not answer an audit write (runbook)

Plan `docs/plans/2026-11-28-one-journey.md`, step **P23** (the audit's ST-04), decision **OJ17 (a)**. Code:
`modeler_storage.part11.Part11Store.mirror_audit` (the database copy), called by `modeler_project.audit.AuditLog`
(the file chain). For QA, and for the operator who helps QA on the server.

## 1. How an audit write works

A production deployment writes every audit event twice: first to the Part 11 database (PostgreSQL, through the
API's own login, which cannot change or remove a row), then as a line of the company's file chain
(`<read_root>/<company>/audit.jsonl`). The file line is written only once the database has taken the event. If the
database refuses it, nothing is written and the action fails.

Since P23 a database that does not answer is handled this way:
- the database's own bounds end a statement or a lock wait that takes more than 5 s, and the write rolls back;
- the platform waits 30 s at most, then cancels the write;
- a COMMIT the database answered is final: the platform records the answer whenever it reads it, also when its
  wait ended just before the answer came or as it came, and a failure after the answer (the connection lost or slow
  while it is handed back to the platform's pool) does not undo it; the file line is written;
- a refusal stays the refusal: when the database refused the write ("already holds", "does not link") and the
  platform's wait then ends, or the connection fails, while the write is being ended and its connection handed back
  to the pool, the error is still the refusal, not a timeout;
- because a COMMIT sent but not answered may still land, the platform then reads the company's last database event
  once, under the company's lock, so it waits for a write still in flight (at most 10 s); when that read is refused
  at once (too many connections, or the database shutting down), the platform instead waits, within the same 10 s,
  for the COMMIT's answer, which it reads if it comes within 5 s after its 30 s;
- it writes the file line only when the database holds exactly that event (same number and same `row_hash`), or
  when the COMMIT's answer came meanwhile; when the database's last event is not the file chain's event before this
  one, it says "does not link", as the write itself would have;
- when the platform's wait ended before the write sent its COMMIT and the head read gets no answer, nothing was
  written ("did not answer in time");
- what remains: when the head read gets no answer, or is refused, and the COMMIT's answer has not been read by the
  end of those 10 s (the database stopped after taking the COMMIT and before answering it, or did not answer it
  within 5 s after the platform's 30 s, or the platform's own thread was held up for the whole head read), or the
  COMMIT failed with an error (the connection lost or closed, or the server's own error), which does not say whether
  it landed, it is not known whether the database holds the event ("did not answer whether it holds").

No database row is ever copied into the file chain. The file line is the one the platform computed for the action
it was doing, and it is written only when that action's own write is known to be in the database.

## 2. The errors

Each error in the first five rows names the company, the event number and this runbook. A refused connection (the
last row) comes as the system's own error, which names none of them; the log line written with it does. They appear
in the API's log (`$MODELER_LOGS/api.log`, by default `~/modeler-logs/api.log`, the newest API's log). The two
commands run on the server that write audit events, `keycloak.sh connect` and `python -m modeler_api.settings_rewrite`,
show them on the operator's terminal and append them to `$MODELER_LOGS/commands.log`, beside it. The person whose action it was sees
that the action failed.

Every one of them is logged with a line beginning `part11: <company> audit event N was not written to the file
chain`, which names the action, its resource, who did it, when, and the event's `row_hash`, then the error. That is
how QA finds which action failed (§3.3).

Each line of the API's log and of `commands.log` begins with its time (the server's clock, with its offset from
UTC), its level and its logger. Each start of the API (a deploy, a restart after a crash or a reboot) writes a log of
its own, named by the time, in UTC, it started (`api.20261129T224825.123Z.log`), and `api.log` points to the newest.
Nothing renames or empties a log, so every line is in the log of the API that wrote it, also the last lines of an API
that was still ending its requests when the next one started. The lines of a failure are therefore in the newest log
whose name is before the failure, or in a later one. The single log of the starts before this rule, when there was one,
is kept as `api.<time of its last line>-earlier.log`. Nothing removes these logs or `commands.log`. While a failure is
open, the operator keeps every one of them, and QA reads the API's logs from the newest one named before the failure
on, and `commands.log` (§3.2, §4).

"Agree" in the last column means the write left both chains as they were, and they agree unless they already
differed before it. A difference from before (a file chain or the database changed outside the platform) shows in
`postgres.sh verify` (§3.2). It fails the company's next write only as "already holds" (the database holds an event
at or past the file chain's last one) or "does not link" (the file chain does not link to the database's chain at
its last event, its `row_hash` changed, say); any other difference stops nothing (§4).

| Error text begins | What is known | Both chains |
|---|---|---|
| "the Part 11 database did not answer in time … was not written, to the database or the file chain" | The write ended before its COMMIT: a statement or a lock wait ran out of time on the server, or no connection was made, or none was free, within 5 s, or the platform's 30 s wait ended before the write sent its COMMIT (and the head read got no answer). Nothing was written anywhere. | Agree |
| "the Part 11 database did not take … nothing was written" | The database holds nothing of the write. Either the write ended before its COMMIT (a statement refused, the connection lost, or the server's own bound on a transaction left idle), or the database answered its COMMIT with a rollback, or the head read answered that the database does not hold the event. | Agree |
| "the Part 11 database did not answer whether it holds …" | The write's COMMIT was sent, the head read got no answer or was refused (the error names why), and the platform did not learn whether the COMMIT landed: its answer did not come in time, or it failed with an error that does not say (§1; the line `part11: <company> audit event N: its COMMIT failed (…)` names that error). The file line was not written. **It is not known whether the database holds the event.** The log line beginning `part11: no answer whether the database holds` gives its company, number, action, resource, time and `row_hash`. | Agree, unless the database holds it |
| "the database already holds … audit event N, the file chain is at N" | The database holds an event the file chain lacks, at this number or past it. An earlier commit landed after its write gave up; or the file line was lost after the database took the event (its write failed, a full disk say, or the API stopped between the two); or the file chain was changed outside the platform (§3.2 tells them apart). The head read can also end a write with this error, when it finds another event at the write's number. | **Disagree** |
| "… audit event N does not link to the database's chain" | The database's last event of the company is not the file chain's event before N (another `row_hash`): the two chains differ before this write, because one of them was changed outside the platform. Nothing was written. The head read can also end a write with this error, when it finds such a last event. | **Disagree** |
| A system error such as "ConnectionRefusedError: [Errno 111] Connect call failed …" | No connection was made: the database is stopped, or cannot be reached. Nothing was written anywhere. The log line beginning `part11: no connection to the Part 11 database for <company> audit event N` names the company, the number and this runbook. | Agree |

Four log lines are not errors of their own:
- `part11: <company> audit event N: its COMMIT failed (…)`: the error the write's COMMIT got (the server's own, a
  rollback, or the connection lost or closed), logged whenever it comes, also after the platform's wait ended; the
  write's other lines say how it ended.
- `part11: … committed after its append gave up`: the COMMIT's answer was late, the head read found the event, and
  the file line was written. Both chains agree.
- `part11: <company> audit event N: the database answered its COMMIT, then no answer within …`: the COMMIT was
  answered as the platform's wait ended, and the file line was written. Both chains agree.
- `part11: <company> audit event N: the pool's reset of its connection failed (…) after …`: the write had ended, and
  its connection was closed instead of reused; this changes nothing of the write. The end of the line names what
  decided it: `the database answered its COMMIT` (the file line was written, both chains agree), or the database's
  refusal, the head read or the write's own error, whose own lines say how it ended.

## 3. What QA checks

1. **Is the database answering?** On the server: `bash deploy/server/postgres.sh status`. If it is not running, the
   operator starts it (`postgres.sh start`; its log is `$MODELER_LOGS/postgres.log`). While it does not answer, every
   audit write of every company on this API fails, and so does every action that writes one. When the database
   refuses connections (it is stopped), each fails at once. When it accepts them and does not answer, one audit
   write fails within 40 s (30 s for the write, then 10 s for the head read). The API writes audit events one at a
   time, for every company together (the file chain's lock is one for the whole API process), so writes that arrive
   meanwhile wait their turn behind it, and each then takes between 5 s and 40 s of its own. An action can so take
   well past 40 s to fail, the more so the more people act at once. Some routes (a Data room upload, for one) write
   their audit event on the API's own event loop: while such a write waits, the API answers no request at all, for
   any company, reads and health checks included, and the web says "The API did not answer". That is this same
   fault, not a second one: once the database answers, so does the API.
2. **Does the database hold an event the file chain lacks?** Once it answers, run
   `bash deploy/server/postgres.sh verify`. It checks every company, those with a file chain and those the database
   knows. For each, it first takes the company's lock, as the head read does, so a write still in flight ends before
   the database is read. It reports, among others:
   - `<company>: database audit event N (row_hash …) is not in the file chain: see docs/runbooks/part11-audit-mirror.md`.
     The database holds the event and the file chain does not (a company whose file chain is missing has each of its
     events reported). Compare N and the `row_hash` with the log lines `part11: <company> audit event N was not
     written to the file chain (… row_hash …)` in the API's logs and `commands.log`
     (§2): if one has the same N and `row_hash`, the event is that write, which got no answer, and its COMMIT landed
     late. If none has them, the file line was lost after the database took the event (look in the logs at its time
     for an error of the file chain's write, an `OSError` such as a full disk, or for the API stopping), or the file
     chain was changed outside the platform. Finding no such line proves nothing when the log of that time is gone:
     removed, emptied by an API start from before the platform kept its logs, or the output of a command that writes
     audit events (`keycloak.sh connect`, `settings_rewrite`) run before its lines were kept in `commands.log`, which
     reached the operator's terminal only. The cause cannot then be told from the log. An N below the file chain's
     last event (the last line of `<read_root>/<company>/audit.jsonl`, which the operator reads on the
     server) is a line removed from the file chain after both chains held it, and it stops nothing (§4). Either way,
     the database's own copy of event N names its action, resource, who did it and when: the operator reads it on the
     server as the database's superuser, as `postgres.sh` does (`audit_events` at `seq` N, for the company's `id` in
     `tenants`), and QA checks that action as in §3.3.
   - `<company>: an audit write may still be in flight (the company's lock was not taken: …): run verify again`. A
     session still holds the company's lock after 10 s: a write whose COMMIT may yet land (a database whose storage
     has stalled, say). Nothing can be said of that company yet. Run verify again later. If the line stays, the
     operator looks in the database's sessions (`pg_stat_activity`) for a session of the `modeler` login still in a
     transaction, and QA waits for it to end before deciding anything.
   - `part11 verify: K tenant(s), OK`: no write was still in flight, every file line is in the database with the
     same hashes and event, and the database holds no event a file chain lacks, for any company it knows. A write
     that got no answer did not land, and both chains hold the same events.
   An event written in the same moment as verify reads can be reported once. Run verify again: a line that stays is
   real.
3. **What was the action, and is its change in place?** The log line `part11: <company> audit event N was not written
   to the file chain (action … on … by … at …)` names the action, its resource, who did it and when (§2). The person
   saw the action fail and may have done it again. Of the actions that write an audit event, most store their change
   before their audit event, so a failed write can leave the change in place with no event in either chain (before
   P23 too). Among them, and this is not the whole list: the admin console's people and companies (and the Keycloak
   accounts it creates, changes or disables), its keys, limits and agent settings; the intake review, the ledger and
   the mapping decisions; the Data room's question, decisions, values, requests, uploads, publication and runs; a
   project's blinding; a company's data permissions (`DataPermissions.set`); a new version of an artifact
   (`Workspace.commit`) and an approval of a version (`Workspace.approve`); a library entry's fields
   (`DocumentLibrary._change`); a Data room decision (`DataRoomStore.decide`) and upload (`DataRoomStore.add_upload`);
   the console's Keycloak key, added and made active (`keycloak_connect`, `keycloak.sh connect`).
   Five writers are tested to write their audit event before their change, so a failed write leaves no change:
   - `Memberships.add`: a member added to a project;
   - `Memberships.set_owner`: a project's owner changed;
   - `Memberships.remove`: a member removed from a project;
   - `ProjectArchive.archive`: a project archived;
   - `ProjectArchive.restore`: a project restored.
   For every other action, QA checks whether its change is in place, and records which; a few others write their
   event first too (a signature, for one), and checking them does no harm. One of them is run by the operator on the
   server: the one-time rewrite of the agents' settings (`python -m modeler_api.settings_rewrite`, action
   `admin.agent.rewrite`) writes all its events before it rewrites any setting. When one of its writes fails, no
   setting is rewritten, also for the agents whose events it had written before that one: those events, too, record
   a rewrite that did not happen then (a second run writes them again, and rewrites).

## 4. How the platform resumes

A company's audit writes stop only when they fail with "already holds" or "does not link": the database holds an
event at or past the file chain's last event, or the file chain does not link to the database's chain at its last
event, or past the database's last (a `row_hash` changed, say). A line removed from within the file chain, a line
edited below its last event, or its last line's event edited with its `row_hash` kept, stops nothing: verify reports
it, and the company's writes go on (the last case but one below).

- **The database does not hold the event** (verify reports OK, or the error was "did not answer in time", "did not
  take", or a refused connection): nothing landed in either audit chain, and the company's next audit write goes on
  by itself once the database answers, unless a difference from before stops it: that next write then fails with
  "already holds" or "does not link" (the two cases below). What it means for the action (§3.3):
  - an action of the five that write their audit event first (§3.3), or `settings_rewrite`, did not happen. The
    person (for `settings_rewrite`, the operator) does it again.
  - for every other action, QA checks whether its change is in place. If it is not, the action did not happen, and
    the person does it again. If it is, the action may have left its change in place with no event in either chain.
    That is a deviation for QA to record, whatever happens next. Doing the action again does not add the missing
    event: it does nothing (a commit of the same content, the same library change, the same upload), it is refused
    (a person who exists already, a company disabled already, a conflict chosen already), or it is a second one with
    its own event (an approval, a Data room decision, an entered value, a Keycloak connection), while the first stays
    without.
- **The database holds an event the file chain lacks, at or past its last event** (every write of the company fails
  with "already holds", or verify reports a database event N above the file chain's last event): that company's
  audit writes stay stopped; other companies are not affected. This is a deviation for QA to record. What the event
  means for its action depends on why the file chain lacks it (§3.2):
  - its write failed after the database took the event (a late commit: §3.2 finds the write's line with the same N
    and `row_hash`; or a file line lost: its write failed, or the API stopped between the two): for an action that
    stores its change first, the change is in place and the event is true; for one of the five that write their
    event first (§3.3), for `settings_rewrite` and for a signature, the action stopped at the failed write and did
    not happen, so **the database event records something that did not happen**, and QA records that too;
  - the file chain was changed outside the platform, its last lines removed after both chains held them: the write
    went through, and the action happened as the event says;
  - when §3.2 cannot tell which (the log of that time is gone), QA records that the cause, and so what the event
    means, is not known.
  The way to resume is decided by QA and the owner. The one option on record is OJ17 (b) in the plan (§9): it would
  change what the file chain records, so it needs QA's and the owner's approval, and a change to a locked file in
  its own PR; it must never copy an event that records something that did not happen.
- **The file chain does not link to the database's chain** (every write of the company fails with "does not link"):
  nothing was written, and that company's audit writes stay stopped. Other companies are not affected. One of the
  chains was changed outside the platform at the file chain's last event, or past the database's last. This is a
  deviation for QA to record: compare the file chain with the database's copy where verify reports they differ
  (`<company>: file audit event K differs from the database's copy`), and find when and how one of them was changed.
  The way to resume is decided by QA and the owner; it changes a record of the company's history, so it needs QA's
  and the owner's approval. The action itself is as in the first case.
- **While a company is stopped** (either of the two cases above), an action that stores its change before its audit
  event (§3.3, most of them) still stores it, then fails: every attempt, by anyone in that company, leaves another
  change with no event in either chain, for as long as the stop lasts. The operator tells that company's people not to
  act until QA has decided (disabling the company in the admin console is such an action too: if it is done, QA
  records it). QA checks every `part11: <company> audit event N was not written to the file chain` line logged for
  that company since the stop began, not only the first, in the API's logs from the stop on and `commands.log`
  (§2): they all name the same N, and each names its own action, resource, person and time (§3.3).
- **A difference that stops nothing** (verify reports `<company>: database audit event N … is not in the file
  chain` with N below the file chain's last event, or `<company>: file audit event K differs from the database's
  copy`, and the company's writes fail with neither "already holds" nor "does not link"): a line was removed from
  within the file chain, or a line of it edited, outside the platform. The company's writes go on, and verify keeps
  reporting the difference; the operator does not stop the company's people. This is a deviation for QA to record.
  The database's event is the record the platform wrote (the API's login cannot change it): its write went into both
  chains, and its action happened as that event says. QA compares the file chain's line K, or the line missing at N,
  with the database's event, and finds when and how the file chain was changed. The way to restore it is decided by
  QA and the owner, as for a chain that does not link.
- **Not known yet** (the error was "did not answer whether it holds", or verify says a write may still be in
  flight): wait until verify answers for that company, then follow one of the cases above.

Never, in any of these cases:
- copy a database row into the file chain, or write any line into it by hand;
- edit, shorten, reorder or delete a line of a file chain;
- try to change or remove a database row (the API's login cannot, and nobody else should);
- run the action's script again outside the platform to "fill the gap".

Each of these writes a record of something that did not happen, or removes the record of something that did.
