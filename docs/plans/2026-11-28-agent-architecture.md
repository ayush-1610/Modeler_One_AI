# Agent architecture: one project memory, agents that never redo work

**Status:** APPROVED by the owner on 2026-11-28 ("Approved with high confidence … Proceed with Phase 0"), with the
review's mitigations recorded in §12. Each phase (§9) is one or more PRs into `main` that stop for the owner's review.
Decisions: §10. Phase 0 is in progress (§9).

**What it answers:** the owner's message of 2026-11-28: a shared knowledge base and database per project, agents that
talk to each other and never repeat work, a future report agent that reuses everything, and the agents, UI and backend
made cheaper, faster, more reliable and smoother.

**How it was built:**
- Three read-only sweeps of the code on `main` at `15b137e` (the agent runtime; what each agent reads and writes; the
  storage, backend and UI). Facts below carry their file paths.
- The cost and reliability review `docs/research/2026-11-24-ai-extraction-cost-reliability.md` (§B5 agent memory) and
  plan `2026-11-24-data-story-next-phase.md` §5 (memory and cost).
- **It builds on** `2026-11-27-one-way-in.md` (approved, being built in its own session: one upload feeds the Data room,
  one question card). Nothing here changes that plan; phases that touch the Data room page wait for its step 4.

Paths: `ag/` = `services/agents/src/modeler_agents/`, `api/` = `services/api/src/modeler_api/`,
`pm/` = `packages/project-model/src/modeler_project/`.

---

## 1. In one paragraph

Today every agent family reads the client's files with its own reader, keeps what it learns in its own store, and passes
it on as prompt text. Nothing indexes what the project knows, so agents re-read, re-ask and re-derive, and a report agent
would have to look in eight places. The proposal adds **one project memory** (a ledger of everything any agent or person
established, each record with its source, status and producer), a **read-once layer** so a file is parsed and indexed
once for every agent, **memoization for every agent step** so identical work is never paid for twice, an **event bus
with a code conductor** so agents start when what they need exists, a **context assembler** that builds each prompt from
the memory, and a **runtime** (a durable queue, a model gateway, push updates to the browser) that makes runs survive
restarts and feel live. The CPF stays the system of record and the audit chain stays as it is: the memory is an index
that can be rebuilt from the stores at any time.

---

## 2. Concepts in plain words

| Concept | What it means here |
|---|---|
| **Blackboard architecture** | A shared board that every agent reads from and writes to. Agents do not talk to each other directly; they post what they found, and others pick it up. The project memory (§4.1) is the board. |
| **Event sourcing** | Record every change as an append-only event ("value X confirmed by Ana from file F, line 12") instead of overwriting a file. The current state is a view over the events. The audit chain already does this for Part 11; the memory uses the same idea for knowledge. |
| **Provenance** | Where a record came from: file hash, part, line or cell, the verbatim quote, and who produced it (agent, prompt version, model, effort; or a person). Every record carries it. |
| **Memoization** | Before doing work, compute a key from everything the work depends on (input hashes, prompt version, model, effort). If the key was seen before, reuse the stored answer. The Data room's answer cache already does this for A7 to A9. |
| **Incremental recomputation** | Like a build system: each record knows what it was derived from, so when one file or one decision changes, only what depends on it is redone. |
| **Context engineering** | Giving each model call exactly the information it needs, in a fixed order, within a token budget. Smaller prompts cost less and are answered faster and more accurately. |
| **Prompt caching** | The provider keeps the start of a prompt it has seen recently, so the same start costs about 5 % of the price the next time (Claude). Already on for Claude (`ag/claude.py`); works only when prompts start with identical text. |
| **Retrieval** | Finding the right pages for an agent. Here by structure (study, product, section) and by full-text search over the read-once index. **Not** by embeddings over client files (decision of 2026-11-24, §7). |
| **Durable execution** | Work that survives a crash: each step is recorded, so after a restart the run continues at the step it stopped at instead of starting over or failing. |
| **Model gateway** | One place every model call goes through: connection reuse, retries, deadlines, failover, caching, cost metering and tracing, the same for every agent. |
| **Conductor** | Deterministic code that decides which agent runs next from the events. It is not an LLM, so the order of work is reproducible and auditable. |

---

## 3. How the agents work today (facts)

### 3.1 Duplicate work
| # | Finding | Where |
|---|---|---|
| 1 | One client file can be parsed by three readers with no shared result: the library's (pypdf, no OCR), the intake pipeline's, and the Data room's (OCR, turned pages, delimited exports). | `pm/documents.py:179`; `pm/intake_pipeline.py:482-486`; `pm/dataroom/reading.py:42-98` |
| 2 | Inputs' default `both` mode reads every file twice: the earlier A4 readers and the pipeline's A4 mapper and prose extractor. | `api/intake_pipeline_jobs.py:1-21, 105-125` |
| 3 | Three overlapping extraction stacks: the A4 delivery pass and A7 both sort files; `document_reader`, A8 and the prose extractor all extract facts and tables. Only publish stops a double *load*, not a double *read*. | `pm/dataroom/publish.py:530-550` |
| 4 | The question is asked twice (A1 from the proposal, A6 from the delivery) and compared afterwards. One-way-in D3 merges the card; the reading stays double. | `pm/steps.py:151` |
| 5 | A6's digest is rebuilt on every run; A6 and A10 have no answer cache; A10 reruns on every run. | `ag/dataroom/stages.py:333-374, 820-851`; `pm/dataroom/answer_cache.py:37-38` |
| 6 | Numbered lines (`document_parts`) are recomputed on every call, never stored. `room_view` is reassembled from scratch on every read (the page polls it every 10 s while a run is on). | `modeler_intake/room.py:387-424`; `pm/dataroom/__init__.py:27` |
| 7 | No cache for public sources: PubChem, openFDA, ChEMBL, Europe PMC and web search are called again every time. | `ag/sources.py`, `ag/structured_sources.py`, `ag/web_search.py` |

### 3.2 What the project knows, and who can see it
- Everything is JSON files under `<root>/<tenant>/`: artifacts (written once, versioned, with `derived_from`), the
  library, the Data room store (`question.json`, `triage/`, `extractions/`, `reviews/`, `writing.json`, the person's
  `decisions/entered/requests.jsonl`), the intake ledger, two agent logs, the audit chain.
- Agents talk through these stores and through **prompt text** (the A4 delivery map as `map_note`; A6's card into A7 and
  A8; A9's issues back to A8; the whole room as JSON into A10). There is no event or notification mechanism.
- **Nothing from the Data room reaches A1, A2 or A5's prompts.** A2 (literature) sees only EVIDENCE
  (`ag/research_brief.py:131`) and may start while the brief is still almost empty (`api/brief_api.py:301-303`).
- **No index across stores and no search** except linear substring scans (`pm/documents.py:340-360`;
  `ag/dataroom/stages.py:185-196`). A report agent would need the artifacts, `library.json`, `dataroom/*`, the intake
  ledger, two run logs, the audit chain and the campaign store: eight places, in different formats.

### 3.3 Runtime
- **Jobs are daemon threads inside the one API process** (`packages/storage/src/modeler_storage/jobs.py:119-154`), with
  a file lease per project and kind. No queue: a second start gets HTTP 409. No limit across projects.
- **A Data room run that was running when the API restarts is shown as failed**, not resumed
  (`api/dataroom_api.py:217-225`); paused runs do resume. Campaign threads have no lease and no restart reconciliation.
- **Files run one after another** in A7, A8 and A9 (`ag/dataroom/run.py:239-282`), and stages one after another.
- **The tool loop resends the whole history each turn** (`ag/llm.py:781-925`); trimming happens only after a context
  error. A model switch restarts the conversation with a fresh turn budget (`ag/llm.py:856-867`), so a chain can spend
  chain length × max turns. No deadline per stage or run; a single call can wait 10 minutes and retry.
- **Model health is in memory, per process**, lost on restart (`ag/llm.py:568-618`). A new HTTP client is made per call,
  so connections are not reused (`ag/llm.py:209`).

### 3.4 Cost and usage visibility
- Two run logs: A1 to A5 and the strategist in `agent_runs/`; the Data room in `dataroom/agent_steps.jsonl` and
  `authors.jsonl`. **The admin usage page omits the Data room's tokens.** `cost_usd` is written as 0.0 for A1 to A5
  (`api/agent_jobs.py:245`).
- The monthly paid cap reads the whole month's ledger on every paid call (`api/platform_settings.py:568`).

### 3.5 Browser and storage
- **No push**: pages poll (Data room run every 1.5 s, the room every 10 s, escalations every 5 s from the root layout,
  campaigns every 2.5 s). The global escalations poll re-reads `campaigns.json` and `escalations.json` whole.
- Tenant-wide JSON collections (`projects.json`, `campaigns.json`, …) are rewritten whole on every change
  (`modeler_storage/filestore.py:142-155`). The audit append reads the whole chain to find its last line
  (`pm/audit.py:85-92`, a locked file).

### 3.6 What already works well (kept)
- The AI reads and describes; **code extracts and checks** (verbatim quotes, submit tools with code validation).
- The exact answer cache for A7 to A9, keyed by every input that matters, per company.
- Claude prompt caching with a cache-friendly prompt order; per-agent effort; the paid caps; pause and auto-resume.
- Write-once artifacts with `derived_from`; the hash-chained audit trail; the data-permission gate per company.

---

## 4. The target design: six building blocks

```
 upload ─▶ [B2 read once + search index] ─▶ events ─▶ [B4 conductor] ─▶ agents ─▶ [B6 model gateway] ─▶ models
                     │                                     ▲              │  ▲
                     ▼                                     │              │  └── [B5 context assembler] ◀── memory
           [B1 project memory] ◀────── records ────────────┴──────────────┘
                     │                         [B3 memo: never redo] wraps every agent step
                     └──▶ API views ──▶ push (SSE) ──▶ browser ("What we know", live run, Waiting on you)
```

### 4.1 B1 — The project memory (knowledge ledger)

**What:** one place that lists everything the project knows, for every agent and every page. Each record:

| Field | Example |
|---|---|
| `kind` | question, study, arm, product, batch, analyte, fact, table, value, convention, decision, request, finding, negative finding |
| `subject` | study `CS-101`, arm `B`, product `test`, analyte `cinacalcet` |
| `payload` | the value and unit, or the table's description, or the decision's choice |
| `status` | proposed (an agent) → checked (code) → confirmed (a person) → superseded |
| `source` | file sha256, part, line or cell, verbatim quote |
| `producer` | agent A8, prompt version, model, effort, run id; or person and their reason |
| `derived_from` | the records and artifact versions it was built from |
| `ref` | the store record it indexes (e.g. `dataroom/extractions/<sha>.json#fact-3`, `EVIDENCE/<id>/v0002`) |

**How:** a **projector** turns every write in the existing stores (the Data room store, artifacts, decisions, the
intake ledger, CPF versions) into ledger records. Existing agents keep writing where they write today; the ledger
follows them ("strangler" pattern: no big rewrite). Because every record points back to its store record, **the
ledger can be deleted and rebuilt** from the stores at any time. It is an index with links, not a second truth: the CPF
stays the system of record for model inputs, and the audit chain stays the Part 11 record.

**Storage (D1):** one SQLite file per project (`projects/<pid>/knowledge.sqlite`, WAL mode) behind a `KnowledgeStore`
protocol, so a Postgres adapter can replace it when the platform runs more than one process. SQLite gives transactions,
indexes and full-text search (FTS5) with no new service to run. Check on the server that its Python has FTS5.

**What it gives:** a "What we know" view per project (every record, its source chip, its status and who produced it);
one query for any agent ("every confirmed value for study CS-101"); and the report agent's whole input (§6).

**Memory across deliveries of the same client (hints):** confirmed conventions (BLQ and missing markers, decimal mark,
treatment codes, date format), validated table layouts of a recurring CRO template, and negative findings ("file sha …
has no dissolution data"). Injected as a short note of about 300 tokens; **code re-checks everything a hint suggests**;
never a number; never shared across companies (research §B5).

### 4.2 B2 — Read once, search everywhere

**What:** one canonical reading per file and reader version (the Data room's reader, the most capable: OCR, turned
pages, delimited exports) used by **every** agent: A1, A2's library search, A4, the intake pipeline and A6 to A10.
The numbered parts are stored once instead of recomputed. A full-text index (FTS5) over every line gives every agent a
fast `search` tool, replacing the linear scans.

**How:** the reading runs at upload (one-way-in step 1 already starts the room's run there). The library and the intake
pipeline read the stored reading instead of parsing again. One-way-in step 5 retires the earlier reader for client
files; this block finishes the job for the library and the pipeline.

**Effect:** removes two of three parses and the `both` mode's double AI reading; faster page selection for A8; the
same line numbers in every source chip across the product.

### 4.3 B3 — Never redo: memoization and incremental recomputation

**What:** every agent step is treated as a function of its inputs. The answer cache is extended from A7 to A9 to:
- **A6** (key: the digest's hash and prompt version), with the digest itself stored;
- **A10** (key: the room snapshot's hash);
- **A1** (key: the proposal pages' hashes) and **A2 per input** (key: the input, the question card fields it uses);
- **public sources** (PubChem, ChEMBL, openFDA, Europe PMC, web search): a platform-wide cache with a time-to-live per
  source. This is public data, so sharing it across companies is safe; client data never enters it.

**Incremental:** each ledger record knows what it was derived from, so a change re-runs only what depends on it. Today a
change to the question card invalidates every A7/A8 key of the delivery; with dependency keys only the stages that read
the changed field are redone.

**Effect:** re-runs, retries after a fix, demo replays and second deliveries cost close to $0 for the unchanged parts.

### 4.4 B4 — Agents that talk through events, with a code conductor

**What:** when a record is written, an event is published (`file.read`, `question.confirmed`, `study.found`,
`value.extracted`, `value.confirmed`, `decision.made`, `cpf.changed`, `map.signed`). A **conductor** (code, not an LLM)
subscribes and starts the agents whose inputs now exist:
- A2 literature starts when the question card is **confirmed**, not beside A1 on an empty brief;
- A8 re-reads one file when A7 re-sorts it, instead of a whole new run;
- A1, A2 and A5 receive the room's confirmed records through the context assembler (today they are blind to them);
- a future report agent starts on `map.signed`.

**How:** an append-only `events.jsonl` per project plus an in-process dispatcher now (fits today's single process);
the same interface moves to the durable queue of B6 (or to Temporal, already built) later. Events carry record ids,
never client text.

**Why a code conductor:** the order of work stays reproducible and auditable (ICH M15, Part 11); an LLM never decides
what runs next in the regulated path.

### 4.5 B5 — Context assembler: each agent gets exactly what it needs

**What:** one function builds every agent's prompt from the memory, in a fixed order and within a token budget:
1. the stable block: instructions and tools (identical for every call of that agent: prompt cache);
2. the project block: the confirmed question card, the client's conventions (hints, about 300 tokens), the checklist
   (identical for every file of a delivery: prompt cache);
3. the task block: the file's parts or the records this task needs (last).

**Effect:** smaller, more relevant prompts; more prompt-cache hits on Claude; the same discipline for every new agent
(a new agent declares which record kinds it needs, nothing more). Document text is always data, never instructions
(prompt-injection guard; tools stay read-only).

### 4.6 B6 — Runtime: durable queue, model gateway, push to the browser

**Durable queue and a worker process.** Jobs are rows in a queue table (SQLite now, Postgres later) with leases,
priorities and per-provider and per-company concurrency limits. A separate worker process runs them, so restarting the
API no longer kills a run, and a run left "running" resumes at its step (stage × file), as paused runs already do.
A busy project queues the request instead of answering 409.

**Model gateway.** Every model call goes through one module:
- connection reuse (one client per provider), model health stored and shared by every process;
- a deadline per call and per stage; on a model switch, the step restarts **with the turns left**, not a fresh budget;
- cost metering for **every** agent into one run log (the Data room included), so the admin usage page is complete;
- the month's paid total kept in memory and appended, not re-read on each call;
- one trace per run (OpenTelemetry spans per turn: tokens, cache reads, latency, cost);
- the caching policy (prompt cache breakpoints, the answer cache, pre-warming before a parallel fan-out).

**Parallel files.** A7, A8 and A9 work file by file and the files are independent, so a stage can run N files at once
(N per provider: 4 for Claude or Groq; 1 for the in-house model on one GPU). On Claude the shared start is written to
the cache once first (a pre-warm call with `max_tokens: 0`), so every parallel call reads it. A file also moves to the
next stage as soon as its own work is done (a pipeline), instead of waiting for every file.

**Push to the browser.** One server-sent events stream per project (`GET /projects/{id}/events`) carries run progress,
new records and "waiting on you" items. The pages update within about a tenth of a second instead of polling every 1.5
to 10 s, and the room view is updated from the changed records instead of reassembled every 10 s per open tab.

---

## 5. Cost, latency and reliability levers

Effects are **estimates** unless marked measured; each is measured before and after in phase 0's dashboard.

| Lever | Block | Effect | Basis |
|---|---|---|---|
| Read once; no `both` double reading | B2 | up to half of Inputs' AI reading for files read twice | §3.1 #2 |
| Memo A6, A10, A1, A2; dependency keys | B3 | unchanged work on a re-run, retry or replay: about $0 | the A7–A9 cache today |
| Public-source cache | B3 | A2's repeated PubChem/ChEMBL/Europe PMC calls answered at once | §3.1 #7 |
| Context assembler, stable prefix | B5 | smaller prompts, more cache hits | Claude cache reads cost 5 % of input |
| Restart a switched step with the turns left | B6 | caps a chain's worst case at one step's turns | §3.3 |
| Parallel files (N = 4) with pre-warm | B6 | a 10-file stage about 3 to 4 × faster in wall clock; same cost | files are independent |
| Pipeline across stages | B6 | the first results appear in minutes, not after every file's triage | §3.3 |
| Deadlines per call and stage | B6 | no 10 to 30 minute silent waits; fail over sooner | §3.3 |
| Push instead of polling | B6 | updates in about 0.1 s; far fewer full room reassemblies | §3.5 |
| Cheaper model for A7 after the evaluation; re-read failures at higher effort | gateway | about 40 % below all-high effort at the same pass rate (Anthropic, measured on their task) | plan 2026-11-24 §5 #4, #6 |
| Batch API for the corpus benchmark and evaluations | gateway | half price; never for interactive runs | plan 2026-11-24 §2 |
| Durable queue, worker process | B6 | runs survive API restarts | §3.3 |

---

## 6. The report agent, as an example of a new agent

A report agent written on this design reads **only the memory and the signed artifacts**:
1. its trigger is the event `map.signed` (or a person's click);
2. it asks the memory for every **confirmed** record of the project, grouped by report section, with sources, and the
   decisions with their reasons;
3. the context assembler gives it the section's records within a token budget; it writes prose;
4. as the MAR does today, any number in its prose must be a reference to a record, never typed by the model
   (`pbpk_domain/report/campaign_mar.py`); code fills the numbers from the records.

It reads no document again and asks no question an agent already answered. Any future agent follows the same recipe:
declare the record kinds it needs, write records back, and let the conductor start it on its events.

---

## 7. What this proposal does not do, and why

- **No vector database (embeddings) over client files.** The 2026-11-24 decision stands: code picks the pages, and
  the costly LLM error is omission, which retrieval misses would make worse. Full-text search over the read-once index
  covers "find where it says X". Embeddings may later suit the public literature library only.
- **No LLM orchestration of the regulated path.** The conductor is code.
- **No memory value reaches the model as data.** Memory gives hints; values come from the CPF and confirmed records.
- **No sharing across companies**, except public-source data (B3).
- **No change to locked files** (the audit chain, the artifact store, the rulesets, `auth.py`). The ledger and the
  queue are new modules beside them.

---

## 8. Fit with the codebase's rules

- **Layers** (`docs/ARCHITECTURE_BOUNDARIES.md`): the memory and projector go in `modeler_project.knowledge` (L3, a
  subpackage: no new entry in the locked `boundaries.toml`); the queue's persistence in `modeler_storage` (L2); the
  gateway and context assembler in `modeler_agents` (L4); the SSE route in `modeler_api` (L6) with a typed response and
  the OpenAPI snapshot updated. Ports (protocols) are injected from above, as `AuditMirror` is.
- **No process-global state** (`tests/architecture/test_process_state.py`): the gateway's clients and health live in
  objects the API creates at start, not in module globals.
- **Part 11 and ICH M15:** the audit chain is unchanged; ledger records name their producer (agent, prompt version,
  model, effort) or person; a proposed value is never a confirmed one.
- **Data permission per company:** unchanged; the gateway applies it to every call.

---

## 9. Phases

Each phase is one or more PRs into `main`, stops for the owner's review, and is measured against phase 0's baseline.
Sizes are sessions of work, estimated.

| Phase | What | Size | Exit |
|---|---|---|---|
| **0. Measure** | One run log for every agent (the Data room included) with tokens, cache reads, cost and time per step; the admin page shows cost, time and cache share per agent and stage; baseline on the corpus benchmark (in-house model) and the planned Claude calibration run | 1–2 | the admin page shows a whole delivery's cost and time; the baseline is recorded |
| **1. Read once + search** | The Data room's reading becomes every reader's; stored parts; FTS5 index; every agent's `search` uses it; `both` mode reads once | 3–5 | one parse per file and reader version; benchmark unchanged or better |
| **2. Project memory v1** | `KnowledgeStore` (SQLite per project), the projector from every store, rebuild command, `GET /projects/{id}/knowledge`, a "What we know" panel | 5–8 | the memory rebuilt from the stores equals the live one; the panel lists every record with its source |
| **3. Never redo** | Memo A6, A10, A1, A2 per input; public-source cache; dependency keys | 3–5 | a re-run of an unchanged delivery makes 0 model calls; a card change re-runs only what reads the changed field |
| **4. Events, conductor, context assembler, push** | `events.jsonl` + dispatcher; A2 starts on a confirmed card; A1, A2 and A5 read room records; SSE stream; the Data room page moves off polling | 5–8 | agents start on events; pages update without polling |
| **5. Runtime** | Durable queue and worker process; per-provider concurrency; parallel files with pre-warm; the model gateway | 5–8 | a run survives an API restart; a 10-file delivery's wall clock measured against phase 0 |
| **6. Report agent** | Built on the memory (§6) | 3–5 | a report whose every number is a reference to a confirmed record |

**Phase 0, done 2026-11-29:** built 2026-11-28, the baseline recorded 2026-11-29 (below). Deviation from the row
above: the baseline uses the calibration delivery for all three presets rather than the corpus benchmark on the
in-house model, so the three compare on one delivery against one hand-written key of 60 values; and the re-score costs
nothing, so every later phase is checked on the same recorded answers (`--show`) before any new paid run. The corpus
benchmark and the five-project validation set (`validation/`, 2026-11-28) stay for the later phases' checks.

Phase 0 as built 2026-11-28:
- one log for every agent: the usage report and the admin pages read the Data room's turns (A6 to A10, in
  `dataroom/agent_steps.jsonl`) beside `agent_runs/`, one run per Data room run and stage;
- each model call records how long it took (`ms` on the loop's `model_turn` step, retries included);
- what was actually spent: a paid model's list price per call, 0 for a free or in-house one (`usage_report.spent_usd`);
  the other agents' runs now record it (`cost_usd` was always 0.0);
- the admin Overview, Usage and company pages show, per agent, project, person, company and day: the share of input
  read from the prompt cache, the models' time and what was spent, beside the estimate;
- the baseline report: `uv run python -m modeler_agents.usage_report --root ~/modeler-data/read-root --deliveries`
  (each Data room run: wall clock, and per stage the calls, model time, tokens, cache share, spent, and the cost as if on
  Claude Opus 5.5). **To record the baseline:** run the corpus benchmark on the in-house model and the planned Claude
  calibration (`deploy/server/calibrate_dataroom.sh`), then this report; its output is the baseline phases 1 to 5 are
  measured against. Calls made before this change have no time recorded (shown as "—").

**Phase 0 baseline, 2026-11-29** (the calibration on the made-up Exampleamide delivery, 10 files, 60 values). Per-stage
numbers from `baseline.json`; the in-house table re-read with the fix of the same day (one run, not "earlier" plus the
last stage). Accuracy re-scored with the Data room fix of the same day (the study and medium only a file's name writes)
by `calibrate_dataroom.sh --show`, on the answers each run recorded, with no model call; before it, in-house and Claude
both scored 8 of 60.

| Preset (where) | Accuracy | Wall clock | Calls | Model time | Input | Output | Cache read | Spent | As if Opus 5.5 |
|---|---|---|---|---|---|---|---|---|---|
| In-house: qwen-coder for every agent (server) | **48 of 60** (1 wrong, 11 missing) | 11.8 min | 92 | 11m42s | 478,701 | 46,425 | 0% | $0 | $1.43 |
| Free: Nemotron Ultra, gpt-oss-120b for A9 (a cloud session, `main` at c7904af) | **59 of 60** (1 wrong) | 16.3 min | 87 | 16m14s | 408,776 | 76,883 | 0% | $0 | $2.02 |
| Claude demo: Opus 5.5 for A8, Sonnet 5.5 for the rest (server) | **58 of 60** (1 wrong, 1 missing) | 3.9 min | 59 | 3m50s | 254,742 | 25,585 | 74% | $0.67 | $0.89 |

| Stage (agent) | In-house calls / model time | Free calls / model time | Claude calls / model time / spent |
|---|---|---|---|
| question (A6) | 11 / 1m51s | 3 / 49s | 2 / 18s / $0.05 |
| triage (A7) | 20 / 21s | 20 / 1m49s | 20 / 43s / $0.08 |
| extract (A8) | 45 / 9m14s | 44 / 12m10s | 21 / 2m05s / $0.46 |
| check (A9) | 14 / 7s | 18 / 1m06s | 14 / 27s / $0.04 |
| write (A10) | 2 / 9s | 2 / 20s | 2 / 18s / $0.04 |

What it shows so far:
- **Extraction is the cost and the time:** 75–81% of the input tokens and 75–79% of the model time on both. Phases 1
  (read once), 3 (never redo) and 5 (parallel files) aim there first.
- **Claude is the fastest and costs a sixth of its estimate:** 3.9 min (3 to 4 times faster), 59 calls, 74% of its
  input read from the prompt cache, $0.67 against the $3.90 estimate (`estimate_delivery_usd` is about 6 times too
  high: to recalibrate from these numbers). Extraction is still 63% of its input and 69% of its spend.
- **No cache reads on the in-house and free services:** neither reports any; "as if" assumes Claude's caching.
- **The low scores were the room's, not the models':** the delivery writes the study "EX-01" and the media "pH 6.8"
  only in its file names. Claude left them out of its table descriptions, as the extractor's instructions say, so its
  room named the study "study" (with all 7 sets and 10 exposures) and gave no lot a pH; Nemotron took them from the
  names. Fixed in the room's code the same day (`assemble._named_by_file_name`); the answer key with both removed
  scores 7 of 60 before the fix and 59 after; Claude's run 8 before, 58 after; qwen-coder's 8 before, 48 after.
- **Claude's two misses:** the fasting written "overnight fast" (the key's words are "after an overnight fast", and
  the scorer wants them all, in order) and the excluded-subject count not given.
- **qwen-coder's twelve:** its pH 1.2 profiles grouped by unit ("1" to "6") instead of by lot and its pH 6.8 lots as
  one, so no dissolution mean and no f2 (8 values); "crossover" for "two-period crossover"; the excluded subjects,
  the fasting and the water not given.
- **qwen-coder also quotes data-table lines as facts** (14 refused), and A6 took 11 calls where the others took 2 to
  3. The free run's one wrong value is the excluded-subject count written with its reason ("4 (adverse event in
  period 2)"), as on 2026-11-24.

**Phase 1, in progress (from 2026-11-29; the owner's go the same day).** Slices, each its own commit into `main`:
1. **A read document is worked out once (done 2026-11-29):** its numbered parts, plain lines, quote index and search
   lines once per document instance; the room store keeps a document in memory while its file is unchanged (bounded,
   256 MB). A room rebuild on the made-up delivery 89 → 68 ms; parts recomputed per second rebuild 47
   → 0. The rest of a rebuild is the clinical arithmetic (NCA about 495 times for 16 profiles, once per set a subject
   is in): phase 3's memo, which the one-journey plan's "rebuild under 25 ms" (its §7) needs as well.
2. **A quality grade per part (R2) (done 2026-11-29):** a page read by OCR is read twice (the second at 1.3 times the
   size) and graded by how far the readings agree: good (90% or more), partial (75 to 90%: sent, its values to check
   against the page) or unreadable (below, or no text: never sent to an agent, a value from it refused, a "Needs you"
   item). The recogniser's own confidence was no guide (0.93 on a page 62% wrong). Thresholds UNVERIFIED, set on one
   made-up scan. **R2's second half, done 2026-11-29:** a PDF's text layer is read by OCR beside it where it is
   garbled or lies over a page-sized scan, the better reading kept and both recorded; two readings are compared by the
   better of their words' and characters' agreement (by words alone a clean scan whose words OCR split differently
   graded unreadable). Reader version 1.0.2.
3. **The library and the intake pipeline read the stored reading** (§3.1 findings 1 and 2): one parse per file and
   reader version; Inputs' `both` mode reads once. **2026-11-29:** J-09 and P11 are the one-journey session's (the
   owner). Inputs' `both` mode is the earlier readers (A4 document reading, sheet triage and sheet reading) and the new
   pipeline (A4 table mapper and prose) side by side on each file of "+ Add data", the Inputs Files tab and the API's
   default way in: two AI readings of one file. It ends when one-way-in step 5 retires the earlier reader, which needs
   Inputs' parity list signed (the one-journey plan); until then `MODELER_INTAKE_PIPELINE=legacy` on the server stops
   the second reading. Left with that work, not built here. With the one-journey plan's J-09 (library rows for client files) and
   P11 (each document saved as it is read): which session builds which is agreed before this slice.
4. **One full-text index per project** (SQLite FTS5, WAL, one writer: the read stage) behind every agent's `search`.
   **Built and measured 2026-11-29; folded into phase 2 (the owner, the same day).** On 100,000 lines (40 files), the index answered
   as the scan does (300 searches, the same lines in the same order) but no faster: 0.8 against 9.7 ms for a text found
   nowhere, 15 to 59 ms against 2 to 12 ms for a common one (the scan stops at the 41st hit). It costs 3 s and 49 MB to
   build per 100,000 lines. Slice 1 already made the scan fast: each search normalised every line again (1.1 s per
   100,000 lines), now once per document. Recommended: no separate index now; full-text search goes into phase 2's
   project memory (one SQLite file per project, `knowledge.sqlite`), where it also serves searches across the project's
   sources. The owner chose that. The code (`dataroom/search_index.py`, its tests and the agents' wiring) is in commit
   `f8fc721`, reverted the same day, for phase 2 to start from.
Exit, as above: one parse per file and reader version, and the calibration re-scored (`--show`) at 58 of 60 or better.

**Phase 3, closed 2026-12-03 (the owner; it began 2026-11-29).**
1. **The room redoes nothing unchanged (done 2026-11-29):** A6 and A10 in the answer cache (exact keys, R5); the
   rebuild's NCA search, Weibull fits, table reads and fact checks kept by their whole input (`dataroom.memo`). A second
   run of an unchanged delivery makes 0 model calls (was 6); a rebuild 26 ms (62 before, 89 before phase 1).
2. **Public sources (done 2026-11-29):** PubChem, openFDA, ChEMBL, Europe PMC and the web search through one
   platform-wide cache (`modeler_agents.public_cache`, `<read root>/_platform/public_cache`) with a time to live per
   source and each source's rate limit across processes (D4, R8); 200 and 404 answers kept, never an error; the
   request kept only as its hash. Tested with a stand-in service only, not yet against the real services.
3. **A1 done (55eab8f); A2 moved to phase 2.** A1's finished reading is kept in the tenant's answer cache under every
   document's pages, the starting brief and the request; it is replayed through the same tools and checked, and the
   model is asked only when one call is refused. A2 moves because its effects (papers stored in the library, evidence
   proposed with a new random id each time) are written at once and cannot be undone, so a replay refused halfway could
   leave duplicate evidence. The safe replay checks every effect first without applying it (a dry-run mode in the
   evidence agent), then applies them, and the project memory's records make that simpler. Cost meanwhile: a second
   project on the same drug pays A2's model turns again; its paper and search fetches are already served by the public
   cache.
4. **Dependency keys: moved to phase 4.** The one-journey plan's P8 adds a question stamp to each triage and extraction
   record, and the conductor in phase 4 is where it lands. Building the keys for A1, A2 and A5 with it avoids two
   incompatible designs. Each A7–A9 key already holds only the card fields its prompt uses (a reworded question asks
   triage and extraction again, not the check). Cost meanwhile: editing the question card re-runs A1, A2 and A5 in full.
5. **The proof on real models (tool 2026-12-03; live check 2026-12-04, the owner, free preset):**
   `calibrate_dataroom.sh --again <run folder>` runs a finished calibration's delivery again as a new project of the same
   company and reports each run's model calls (commits 53267b4, ea1da1d, 3a47cb1, 22fafd3). On the server the first run
   made 77 model calls in 18.5 min; `--again` made **0 model calls** in 0.0 min, $0, with the same score (44 of 60): the
   reuse holds on real models. The public cache held 17 entries written by the real services on 2026-11-30 (PubChem 2,
   openFDA 1, ChEMBL 1, Europe PMC 13), so it has met them; a hit from a second project is not shown by the listing (a
   hit writes nothing). The score of 44 (the free baseline is 59) is not phase 3's: A7 sorted the synopsis as context
   and the triage guard did not know its wording, so the 15 values it holds were never extracted. Fixed 2026-12-04;
   re-run live the same day after a deploy of `main`: `--again` made 9 model calls, only for the synopsis and what
   depends on it, and the score rose to 56 of 60 (CHANGELOG).

Phase 2 now also carries A2's per-input reuse (item 3), and phase 4 the card-change keys for A1, A2 and A5 (item 4).
Exit, as closed: the table's first half (an unchanged delivery re-run makes 0 model calls) is met with a scripted model,
the live check pending; its second half (a card change re-runs only what reads the changed field) moves to phase 4 with
item 4.

Order: 0 first (nothing is improved that is not measured); 1 and 2 next (they carry the rest); 3 to 6 in any order the
owner prefers. One-way-in steps 1 to 5 come first where they overlap (the Data room page and the upload).

---

## 10. Decisions for the owner

| # | Decision | Recommendation |
|---|---|---|
| D1 | The memory's storage: SQLite per project now (no new service, Postgres later) or Postgres now | SQLite now, behind a protocol |
| D2 | Start with phase 0 (measurement), then 1 and 2 | yes |
| D3 | A separate worker process for agent runs (the API restarts without killing runs) | yes, in phase 5 |
| D4 | The public-source cache shared across companies (public data only) | yes |
| D5 | Parallel files on paid models (same cost, faster; limited per provider) | yes, after phase 0's baseline |
| D6 | Client memory across deliveries (conventions and layouts, as hints) | yes, in phase 2, per company only |
| D7 | The report agent's scope (MAR prose, the client summary, both) | decide at phase 6 |

**Decided by the owner, 2026-11-28:** D1 SQLite now, behind a repository interface; D2 phase 0 first; D3 a separate
worker process; D4 the shared public-source cache, with rate limits; D5 parallel files on paid models; D6 client
conventions as hints, strictly per company; **D7 the client summary first**, the analysis report once the memory has
proved itself.

---

## 11. How success is measured

Phase 0 records these per delivery and per agent; each later phase reports them against the baseline:
- cost per delivery (US dollars, list prices) and the share of input read from the prompt cache;
- wall-clock time per delivery and per stage (median and slowest);
- re-work: tokens spent on inputs already answered (target: about 0 on an unchanged re-run);
- runs that survive an API restart (target: all);
- time from a change to the page showing it (target: under 1 s);
- the corpus benchmark's accuracy (never lower than the baseline).

---

## 12. The owner's review (2026-11-28) and how each point is handled

| # | Risk the review raised | How it is handled | Phase |
|---|---|---|---|
| R1 | SQLite and parallel writers (`SQLITE_BUSY`) | WAL mode, and **one writer**: agents never write the memory; they write today's stores, and the projector (one per project, in the worker process) indexes them. Reads are concurrent. | 2, 5 |
| R2 | The single reader as a single point of failure (a bad scan) | Each file's reading gets a quality status (good, partial, unreadable) per part: OCR confidence, empty pages, tables that did not parse. A part below the bar becomes a **"needs a person"** record and is never sent to an agent as text; a value from it cannot be confirmed. Each format keeps a second way to read it (e.g. the PDF's own text layer beside OCR), and the better one is kept with both recorded. | 1 |
| R3 | Replaying an event must not duplicate work or cost | Every event has an id. The conductor records (event id, agent, the step's memo key) before starting a job; a replayed event finds the record or the memo and does nothing. Records are keyed by their content and source, so writing the same record twice changes nothing. The public-source cache absorbs repeated calls. | 3, 4 |
| R4 | The context assembler's token budget (500 values) | Paging and grouping **by code**, not summaries by a model: the assembler sends the records the task needs first (by study, product, section), then a count ("and 480 more"), and the agent gets a query tool to ask for more. Numbers are never summarised by a model, because a summary of values is where a wrong number would slip in. | 4 |
| R5 | Cache keys must change with the prompt or the model | Already so for the answer cache (prompt version, model, effort, reader version, every input's hash); every new memo key in phase 3 uses the same key builder. | 3 |
| R6 | A conductor waiting for a person must not hang | A step that needs a person parks in **"waiting on you"** (one-way-in step 4 shows that list) with the date it started waiting; nothing is confirmed by a timeout. The run is idle, not stuck, and the page says what it waits for. | 4 |
| R7 | Resuming after a model switch | The run resumes **at the step** (one file in one stage), with the turns that step had left. It does not continue the other model's conversation mid-step: a conversation is tied to its model (Claude's thinking blocks and prompt cache are per model, research §0.6), and an answer must name the one model that wrote it. Steps before it are never redone. | 5 |
| R8 | Public APIs and rate limits | The public-source cache keeps each source's published rate limit and backs off; repeated questions are answered from the cache. | 3 |
| R9 | Leaking one company's conventions to another | Hints live under the company's own folder and are loaded only through it; an architecture test checks that a second company never sees the first's hints, and the assembler's inputs name the company they came from. | 2 |
