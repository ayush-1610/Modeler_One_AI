"""Answers of `admin_api`: who is signed in, and the platform owner's console (docs/plans/2026-11-10-admin-console.md)."""

from __future__ import annotations

from modeler_api.views.common import AgentsStatus, Number, View


class MeView(View):
    """The signed-in person: what the web app shows them (the console's link only to the platform's owner)."""

    user_id: str
    name: str
    tenant_id: str
    roles: list[str]
    admin: bool


class Usage(View):
    """Agent runs and their tokens; `usd`: what they would cost on the Claude model the page is priced at, with their
    conversations cached (an estimate: the tokens are the model's that ran them). Phase 0 (plan 2026-11-28): the Data
    room's agents counted too; `spent_usd`, what the paid models actually cost at list price (free models cost 0);
    `cache_read_tokens`, the input read from the prompt cache; `model_seconds`, the time the models took."""

    runs: int
    failed_runs: int
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    model_seconds: float
    spent_usd: float
    usd: float
    last_run_at: str | None


class CompanyRow(View):
    tenant_id: str
    name: str
    disabled: bool
    people: int
    projects: int
    archived: int
    usage: Usage


class PlatformState(View):
    deployment: str
    store: bool
    agents: AgentsStatus


class LimitRow(View):
    """One monthly limit and this month's use against it (spend at the page's prices, tokens in and out). `level`:
    `ok` below `warn_at` of every measure, `warn` from there, `over` once a measure is reached. A limit only warns."""

    id: str
    scope: str
    tenant_id: str
    subject: str
    label: str
    usd: float | None
    tokens: int | None
    used_usd: float
    used_tokens: int
    usd_share: float | None
    tokens_share: float | None
    level: str
    set_by: str
    set_at: str
    reason: str


class Overview(View):
    """Every company (tenant) with its people, projects and agent use; the platform's state; the limits this month's use
    has reached 80 % of, or passed (`warnings`, for the administrator only)."""

    companies: list[CompanyRow]
    total: Usage
    priced_as: str
    system: PlatformState
    month: str
    warnings: list[LimitRow]


class PersonRow(View):
    subject: str
    name: str
    projects: list[str]
    usage: Usage


class ProjectRow(View):
    id: str
    name: str
    compounds: list[str]
    archived: bool
    archived_reason: str | None
    members: list[str]
    usage: Usage


class DataGrant(View):
    """One cloud service a company's client files may be sent to: the client's written permission it rests on."""

    service: str               # groq, nvidia, bedrock, openai_compat
    label: str
    basis: str
    reference: str
    expires: str               # YYYY-MM-DD, "" for none
    by: str
    at: str
    in_force: bool


class DataService(View):
    service: str
    label: str


class DataChange(View):
    in_house_only: bool
    services: list[str]
    by: str
    at: str
    reason: str


class DataPermissionsView(View):
    """Where a company's client files may be sent for an AI model to read (the governance review, 2026-11-22), for every
    project of the company (the owner, 2026-11-24): in-house only unless a cloud service has the client's recorded
    permission. `services`: every cloud service there is; `history`: each change, newest first."""

    tenant_id: str
    in_house_only: bool
    grants: list[DataGrant]
    services: list[DataService]
    history: list[DataChange]


class CompanyPage(View):
    """One company: its people (each who has signed in) and its projects, archived ones included; its name, why it is
    disabled when it is, and where its client files may go."""

    tenant_id: str
    name: str
    disabled_reason: str | None
    people: list[PersonRow]
    projects: list[ProjectRow]
    usage: Usage
    priced_as: str
    data_permissions: DataPermissionsView     # where its client files may go, for all its projects (the owner, 2026-11-24)


class UsageRun(View):
    run_id: str
    tenant_id: str
    project_id: str | None
    agent: str
    model: str
    status: str
    started_at: str | None
    started_by: str | None
    started_by_name: str | None
    turns: int
    input_tokens: int
    output_tokens: int
    usd: float


class UsageGroup(View):
    key: str
    label: str
    usage: Usage


class UsagePage(View):
    """Agent use since a date, per agent, project, person, company and day, and the runs themselves (newest first, at
    most `limit`). `prices`: USD per million tokens of `priced_as` (input, cache write, cache read, output)."""

    since: str | None
    tenant_id: str | None
    priced_as: str
    prices: dict[str, float]
    total: Usage
    by_agent: list[UsageGroup]
    by_project: list[UsageGroup]
    by_person: list[UsageGroup]
    by_company: list[UsageGroup]
    by_day: list[UsageGroup]
    runs: list[UsageRun]
    limit: int


class AgentCheck(View):
    """What the agent's provider last answered about its model (plan 2026-11-28-one-journey P21): `ok` True (it serves
    the model and the fallback), False (it does not, in its own words, `said`) or None (not checked: no active key, no
    answer); `model` the id asked about, `at` when."""

    ok: bool | None
    said: str
    model: str
    at: str


class AgentRow(View):
    """One agent's model as the console sets it ("environment": the server's own configuration), and what it runs on
    now (`runs_on`, the model the next run would take, or why none). `choice`: the one-click choice the setting is (its
    provider and model), None for any other setting. `check`: its provider's last answer about the model as it is set
    (on save and on Test), None when it was never asked or the setting changed since."""

    agent: str
    label: str
    provider: str
    provider_label: str
    model: str
    effort: str
    fallback: str
    choice: str | None
    set_by: str | None
    set_at: str | None
    reason: str | None
    runs_on: AgentsStatus
    check: AgentCheck | None


class AgentProvider(View):
    id: str
    label: str
    needs_model: bool
    has_active_key: bool


class ModelChoice(View):
    """A one-click choice on an agent's row (plan 2026-11-21 v2 §9): Qwen Coder, Claude or gpt-oss-120b. `tools`: it
    calls tools; `reads_scans`: it reads a page image itself (Claude only); `has_active_key`: its provider has one."""

    id: str
    label: str
    provider: str
    model: str
    effort: str
    tools: bool
    reads_scans: bool
    terms: str
    has_active_key: bool


class AgentChange(View):
    agent: str
    provider: str
    model: str
    by: str
    at: str
    reason: str


class AgentChain(View):
    """The one-click choices, in order, an agent goes on with when its own model fails (empty: none), who set them and
    why, and the notice the console shows before they are saved."""

    choices: list[str]
    set_by: str | None
    set_at: str | None
    reason: str | None
    notice: str


class AgentPreset(View):
    """A one-click setting for every agent at once (plan 2026-11-24 §3): what it does, its estimated cost for one
    delivery of about ten files (0 for free and in-house models; an estimate until the calibration run measures it), the
    providers it needs, those with no active key, and whether the agents are on it now."""

    id: str
    label: str
    what: str
    usd_per_delivery: float
    providers: list[str]
    missing_keys: list[str]
    current: bool


class AgentsPage(View):
    """`efforts`, `claude_models` (Bedrock's model ids) and `claude_api_models` (the Claude API's): the choices for an agent
    on Claude, each provider's own ids (a Bedrock id saved for the Claude API answered 404, 2026-11-28); `groq_efforts`: on
    GroqCloud; `models`: each provider's pick list of model ids (P21: Claude's own; for the others, the ids its active
    key's last test listed, else its one-click model; `claude_models` and `claude_api_models` stay one release for
    clients that read them); `choices`: the one-click choices each agent's row offers; `chain`: what every agent goes on
    with when its model fails; `presets`: one click for every agent at once."""

    agents: list[AgentRow]
    chain: AgentChain
    providers: list[AgentProvider]
    choices: list[ModelChoice]
    environment: AgentsStatus
    history: list[AgentChange]
    efforts: list[str]
    groq_efforts: list[str]
    claude_models: list[str]
    claude_api_models: list[str]
    models: dict[str, list[str]]
    presets: list[AgentPreset]


class KeyField(View):
    name: str
    label: str
    secret: bool
    required: bool


class KeyProvider(View):
    id: str
    label: str
    fields: list[KeyField]


class KeyView(View):
    """A stored key, never its secret: the secret fields' last 4 characters and the plain fields (an address, a
    region). `due`: active for `rotate_after_days` or longer."""

    id: str
    provider: str
    label: str
    state: str
    plain: dict[str, str]
    last4: dict[str, str]
    added_by: str
    added_at: str
    activated_at: str | None
    retired_at: str | None
    tested_at: str | None
    test_ok: bool | None
    test_message: str | None
    active_days: int | None
    due: bool


class KeysPage(View):
    keys: list[KeyView]
    providers: list[KeyProvider]
    master_key: bool
    master_problem: str | None
    rotate_after_days: int


class LimitChange(View):
    id: str
    usd: float | None
    tokens: int | None
    by: str
    at: str
    reason: str


class LimitTargetProject(View):
    id: str
    name: str


class LimitTargetPerson(View):
    subject: str
    name: str


class LimitTarget(View):
    """A company, with the projects and people a limit can be set on."""

    tenant_id: str
    projects: list[LimitTargetProject]
    people: list[LimitTargetPerson]


class PaidCapChange(View):
    run_usd: float
    month_usd: float
    by: str
    at: str
    reason: str


class PaidCaps(View):
    """The hard cap on paid models only (the owner's decision D3, 2026-11-24; `providers`), platform-wide: a run's and a
    calendar month's spend in USD, at list prices. Reaching one pauses the Data room's run until the cap is raised or
    the agent switched to a free model. `set_by` null: the defaults ($10 a run, $90 a month)."""

    providers: list[str]
    run_usd: float
    month_usd: float
    month_spent_usd: float
    paused_runs: int                 # Data room runs the cap paused now
    set_by: str | None
    set_at: str | None
    reason: str
    history: list[PaidCapChange]


class LimitsPage(View):
    """The monthly limits (console, E): each with this month's use; those at 80 % or past; the changes; what a limit can
    be set on. A limit warns the administrator and never stops an agent; the companies' people never see it. `paid`:
    the hard cap on paid models, which does stop them (it pauses the run)."""

    month: str
    priced_as: str
    warn_at: float
    limits: list[LimitRow]
    warnings: list[LimitRow]
    history: list[LimitChange]
    targets: list[LimitTarget]
    paid: PaidCaps


class PersonView(View):
    """A person of the realm as Keycloak keeps them: their company (`tenant_id`), roles, whether they can sign in and
    have set up their authenticator, and what Keycloak will ask of them at their next sign-in."""

    id: str
    username: str
    name: str
    email: str
    tenant_id: str
    roles: list[str]
    enabled: bool
    authenticator: bool
    required_actions: list[str]
    created_at: str | None
    console_link: str


class PeoplePage(View):
    """The console's people (F). `ready` false: Keycloak is not set up for the console, `problem` says what to do.
    `smtp`: Keycloak can email a person their set-password link. Without it, the answer to adding a person (or a new
    password) carries `temporary_password` once, for `temporary_for`, to hand over; it is kept nowhere and the person
    replaces it at their first sign-in (the owner, 2026-11-27). `notice_link`: their page in Keycloak, when the console
    could set neither."""

    ready: bool
    problem: str | None
    smtp: bool
    service_client: str
    connect_command: str       # `keycloak.sh connect` from the administrator's own computer: ssh to this server
    authenticator: str         # who must use an authenticator: "everyone", or "admins" (TEMPORARY, the owner 2026-11-27)
    authenticator_on_command: str   # `keycloak.sh authenticator on`, from the administrator's own computer
    roles: list[str]
    companies: list[str]
    people: list[PersonView]
    notice: str | None
    notice_link: str | None
    temporary_password: str | None
    temporary_for: str | None


class PipelineStage(View):
    """A stage's times over the files' latest runs: how many timings, their median and their 90th percentile (seconds)."""

    n: int
    median: Number
    p90: Number


class PipelineCounts(View):
    """What the intake pipeline's own run lines add up to (`modeler_project.intake_health`): counts only, no file
    name, no value, no project name."""

    projects: int
    files: int
    runs: int
    files_by_state: dict[str, int]              # read, partly_read, unsupported, unreadable, failed, waiting
    mapping: dict[str, int]                     # tables mapped from the cache, by a rule, by the LLM, and left unread
    mapping_shares: dict[str, Number]           # the same as shares of their sum (the cache hit rate is `cache`)
    parser_failures: int
    unsupported_by_extension: dict[str, int]
    regions: int
    regions_unread: int
    silent_loss: int
    outside_items: int
    outside_numeric: int
    anchors_checked: int
    anchors_unresolved: int
    needs_ocr_pages: int
    values: int
    llm_runs: int
    stage_seconds: dict[str, PipelineStage]
    damaged_logs: int


class PipelineCompany(PipelineCounts):
    tenant: str
    name: str


class PipelineHealth(View):
    """Where the intake pipeline is blind, per company and in all (contracts 2026-11-12 §8.10; plan §7.8)."""

    since: str | None
    generated_at: str
    companies: list[PipelineCompany]
    all: PipelineCounts


class EngineStatus(View):
    """Whether the engine answers (R-N08, `engine_check`): its kind, the command's words, the engine id and image
    digest it records (null while the digest is the development placeholder), and what was checked, in words."""

    kind: str                          # pksim | software-fixture | unknown
    command: str | None
    engine_id: str | None
    image_digest: str | None
    reachable: bool
    detail: str
    checked_at: str
    timeout_s: int


class SystemStatus(View):
    """System status's own read (R-N08): the deployment, the execution backend and the engine."""

    deployment: str
    execution_backend: str
    engine: EngineStatus
