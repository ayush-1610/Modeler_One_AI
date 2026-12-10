"use client";

// The realm's people, kept in Keycloak and changed here as its service account (docs/plans/2026-11-10-admin-console.md,
// F): added to a company with their roles, disabled, given or taken roles, moved, a lost authenticator reset. Every
// change needs a reason and a fresh step-up. No password is typed here: a new person sets their own through Keycloak's
// email, or, when Keycloak cannot email, with a temporary one the console sets and shows here once to hand over (the
// owner, 2026-11-27). On a company's page (`tenantId`) the same panels hold only that company's people. A person is a
// row; choosing one opens the kit's side panel with their facts, history and changes, the actions that end or reset how
// they sign in last, each confirmed as a danger with its reason typed in the dialog (H1 plan Task 17, UX-20).

import { useCallback, useMemo, useRef, useState } from "react";

import { ConfirmAction } from "@/components/admin/Confirm";
import { Panel } from "@/components/kit/Panel";
import { SidePanel } from "@/components/kit/SidePanel";
import { send, type Schema } from "@/lib/api";
import { when } from "@/lib/admin";

type Page = Schema<"PeoplePage">;
type Person = Page["people"][number];

const ROLE_LABEL: Record<string, string> = {
  "modeler-viewer": "viewer", "modeler-curator": "curator", "modeler-reviewer": "reviewer", "modeler-qa": "QA",
  "modeler-admin": "platform owner",
};
const ACTION_LABEL: Record<string, string> = {
  UPDATE_PASSWORD: "set a password", CONFIGURE_TOTP: "set up the authenticator", VERIFY_EMAIL: "verify their email",
};

function Problem({ text }: { text: string | null }) {
  return text ? <div className="banner err mt-10" data-testid="people-problem">{text}</div> : null;
}

function RoleBoxes({ roles, chosen, onChange, prefix }: {
  roles: string[]; chosen: string[]; onChange: (r: string[]) => void; prefix: string;
}) {
  return (
    <>
      {roles.map((r) => (
        <label key={r} className="check">
          <input type="checkbox" checked={chosen.includes(r)} data-testid={`${prefix}-${r}`}
                 onChange={(e) => onChange(e.target.checked ? [...chosen, r] : chosen.filter((x) => x !== r))} />
          {ROLE_LABEL[r] ?? r}
        </label>
      ))}
    </>
  );
}

function AddPerson({ page, onDone, tenantId }: { page: Page; onDone: (p: Page) => void; tenantId?: string }) {
  const [tenant, setTenant] = useState(tenantId ?? page.companies[0] ?? "");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [roles, setRoles] = useState<string[]>(["modeler-viewer", "modeler-curator"]);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const ready = tenant && username.trim() && email.includes("@") && first.trim() && last.trim() && roles.length && reason.trim();

  async function add() {
    setBusy(true);
    setProblem(null);
    const env = await send("post", "/api/v1/admin/people", {}, {
      username: username.trim().toLowerCase(), email: email.trim(), first_name: first.trim(), last_name: last.trim(),
      tenant_id: tenant, roles, reason: reason.trim() });
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    setUsername(""); setEmail(""); setFirst(""); setLast(""); setReason("");
    onDone(env.data);
  }

  return (
    <Panel title={tenantId ? "Add a person to this company" : "Add a person"}>
      <p className="muted mt-0">
        They are created in Keycloak and set their own password{page.authenticator === "admins" ? "" : " and authenticator"} at
        their first sign-in.{" "}
        {page.smtp ? "Keycloak emails them the link."
          : "Keycloak has no mail server: you get a temporary password here, shown once, to give them in person or by phone."}
      </p>
      <form className="admin-filter" autoComplete="off" onSubmit={(e) => { e.preventDefault(); void add(); }} data-testid="person-add">
        {!tenantId && (
          <label>Company
            <select value={tenant} onChange={(e) => setTenant(e.target.value)} data-testid="person-tenant">
              {page.companies.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
        )}
        <label>Username<input value={username} onChange={(e) => setUsername(e.target.value)} data-testid="person-username" /></label>
        <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} data-testid="person-email" /></label>
        <label>First name<input value={first} onChange={(e) => setFirst(e.target.value)} data-testid="person-first" /></label>
        <label>Last name<input value={last} onChange={(e) => setLast(e.target.value)} data-testid="person-last" /></label>
        <RoleBoxes roles={page.roles} chosen={roles} onChange={setRoles} prefix="person-role" />
        <label>Why<input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="kept on the company's audit trail"
                         data-testid="person-reason" /></label>
        <button type="submit" className="btn primary" disabled={busy || !ready} data-testid="person-add-submit">Add the person</button>
      </form>
      <Problem text={problem} />
    </Panel>
  );
}

/** A company's name, linked to its page (the audit's A06); plain on that company's own page, and "none" when absent. */
function CompanyName({ tenant, here }: { tenant: string; here?: string }) {
  if (!tenant) return <span className="muted">none</span>;
  if (tenant === here) return <>{tenant}</>;
  return <a href={`/admin/companies/${encodeURIComponent(tenant)}`} data-testid={`company-link-${tenant}`}>{tenant}</a>;
}

function signInWords(p: Person, page: Page): string {
  return p.authenticator ? "authenticator set up"
    : page.authenticator === "admins" && !p.roles.includes("modeler-admin") ? "no authenticator (not needed for now)"
      : "no authenticator yet";
}

function SignInChip({ person }: { person: Person }) {
  return <span className={`chip ${person.enabled ? "low" : "high"}`}><span className="chip-dot" />{person.enabled ? "can sign in" : "disabled"}</span>;
}

/** A person's actions in their panel (UX-20's preservation list): the routine ones, sent with the reason typed beside
 *  them, and the danger section's, each confirmed as a danger with its reason in the dialog. Enabling gives nothing away
 *  and is not confirmed; disabling, resetting the authenticator and a new password end or change how they sign in. */
export function personActions(enabled: boolean): { routine: ("save" | "enable")[]; danger: ("disable" | "totp" | "password")[] } {
  return enabled ? { routine: ["save"], danger: ["disable", "totp", "password"] }
    : { routine: ["save", "enable"], danger: ["totp", "password"] };
}

type Why = { disable: string; totp: string; password: string };

/** One person in the side panel (H1 plan Task 17, UX-20): who they are and how they sign in, what is known of their
 *  history, the routine changes (roles, company, enable) with their reason typed here, then the danger section: the three
 *  actions that end or reset how they sign in, each confirmed in a danger dialog that asks for its own reason. The
 *  requests, their reasons and the API's step-up are those the row's editor sent. */
function PersonDetail({ person, page, tenantId, onDone }: {
  person: Person; page: Page; tenantId?: string; onDone: (p: Page) => void;
}) {
  const u = person.username;
  const given = person.roles.filter((r) => page.roles.includes(r));
  const [roles, setRoles] = useState<string[]>(given);
  const [tenant, setTenant] = useState(person.tenant_id);
  const [reason, setReason] = useState("");
  const [why, setWhy] = useState<Why>({ disable: "", totp: "", password: "" });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const box = useRef<HTMLDivElement>(null);

  async function act(path: "/api/v1/admin/people/{user_id}:change" | "/api/v1/admin/people/{user_id}:reset", body: object,
                     because: string, what: string, clear: () => void) {
    setBusy(true);
    setProblem(null);
    setDone(null);
    const env = await send("post", path, { user_id: person.id }, { ...body, reason: because.trim() } as never);
    setBusy(false);
    if (env.errors?.length || !env.data) { setProblem(env.errors?.[0]?.message ?? "no answer"); return; }
    clear();
    setDone(what);
    onDone(env.data);
    // the button pressed may be gone (Disable becomes Enable): the focus stays in the panel, so Tab and Escape still work
    requestAnimationFrame(() => {
      const aside = box.current?.closest("aside");
      if (aside && !aside.contains(document.activeElement)) aside.querySelector<HTMLElement>("h2")?.focus();
    });
  }
  const danger = (k: keyof Why) => ({ value: why[k], onChange: (v: string) => setWhy((w) => ({ ...w, [k]: v })) });
  const cleared = (k: keyof Why) => () => setWhy((w) => ({ ...w, [k]: "" }));
  const changes = {
    add_roles: roles.filter((r) => !given.includes(r)), remove_roles: given.filter((r) => !roles.includes(r)),
    ...(tenant !== person.tenant_id ? { tenant_id: tenant } : {}),
  };
  const changed = changes.add_roles.length > 0 || changes.remove_roles.length > 0 || tenant !== person.tenant_id;
  const typed = Boolean(reason.trim()) && !busy;
  const acts = personActions(person.enabled);

  return (
    <div ref={box} data-testid={`person-editor-${u}`}>
      <dl className="kv-list" data-testid={`person-${u}-facts`}>
        <dt>Username</dt><dd>{u}</dd>
        <dt>Email</dt><dd>{person.email || <span className="muted">no email</span>}</dd>
        <dt>Company</dt><dd><CompanyName tenant={person.tenant_id} here={tenantId} /></dd>
        <dt>Roles</dt><dd>{person.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "—"}</dd>
        <dt>Sign-in</dt><dd><SignInChip person={person} /> <span className="muted">{signInWords(person, page)}</span></dd>
        {person.required_actions.length > 0 && (
          <><dt>Next sign-in</dt><dd>{person.required_actions.map((a) => ACTION_LABEL[a] ?? a).join(", ")}</dd></>
        )}
        <dt>Keycloak</dt>
        <dd><a href={person.console_link} target="_blank" rel="noreferrer" data-testid={`person-${u}-keycloak`}>Open their page in Keycloak</a></dd>
      </dl>

      <h3 className="mt-16 mb-8">History</h3>
      <ul className="m-0" data-testid={`person-${u}-history`}>
        <li>Added {when(person.created_at)}</li>
        {done && <li role="status" data-testid={`person-${u}-done`}>{done}, just now</li>}
      </ul>
      <p className="muted fs-13 mt-6 mb-0">Each change made here is kept, with its reason, on the company&apos;s audit trail.</p>

      <h3 className="mt-16 mb-8">Roles and company</h3>
      <div className="admin-filter">
        <RoleBoxes roles={page.roles} chosen={roles} onChange={setRoles} prefix={`person-${u}-role`} />
        <label>Company
          <select value={tenant} onChange={(e) => setTenant(e.target.value)} data-testid={`person-${u}-tenant`}>
            {[...new Set([person.tenant_id, ...page.companies])].filter(Boolean).map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <label>Why<input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="kept with the change"
                         data-testid={`person-${u}-reason`} /></label>
        <button type="button" className="btn primary" disabled={!typed || !changed}
                onClick={() => void act("/api/v1/admin/people/{user_id}:change", changes, reason, "Roles or company changed", () => setReason(""))}
                data-testid={`person-${u}-save`}>Save</button>
        {/* enabling gives nothing away and is not confirmed: it stays with the routine changes and their reason */}
        {acts.routine.includes("enable") && (
          <button type="button" className="btn" disabled={!typed} data-testid={`person-${u}-enable`}
                  onClick={() => void act("/api/v1/admin/people/{user_id}:change", { enabled: true }, reason, "Enabled", () => setReason(""))}>
            Enable</button>
        )}
      </div>

      {/* the three that end or change how this person signs in: confirmed in a danger dialog, the reason typed there */}
      <section className="danger-zone" aria-labelledby={`person-${u}-danger-title`} data-testid={`person-${u}-danger`}>
        <div className="card">
          <h3 id={`person-${u}-danger-title`} className="mt-0 mb-8">Sign-in: disable or reset</h3>
          <div className="admin-filter">
            {acts.danger.includes("disable") && (
              <ConfirmAction disabled={busy} testId={`person-${u}-enable`} label="Disable" tone="danger" reason={danger("disable")}
                             title={`Disable ${person.name}?`} confirmLabel="Disable"
                             consequence="They cannot sign in, and their open session ends within minutes. Nothing of theirs is erased; they can be enabled again."
                             onConfirm={() => act("/api/v1/admin/people/{user_id}:change", { enabled: false }, why.disable, "Disabled", cleared("disable"))} />
            )}
            <ConfirmAction disabled={busy} testId={`person-${u}-reset-totp`} label="Reset authenticator" tone="danger" reason={danger("totp")}
                           title={`Reset ${person.name}'s authenticator?`} confirmLabel="Reset it"
                           consequence="Their authenticator app stops working here; they set up a new one at their next sign-in."
                           onConfirm={() => act("/api/v1/admin/people/{user_id}:reset", { authenticator: true }, why.totp, "Authenticator reset", cleared("totp"))} />
            <ConfirmAction disabled={busy} testId={`person-${u}-reset-password`} label="New password" tone="danger" reason={danger("password")}
                           title={`Give ${person.name} a new password?`} confirmLabel="Give a new password"
                           consequence="Keycloak emails them a link to set a new password. Without a mail server, a temporary password replaces their current one and is shown here once, for you to hand over."
                           onConfirm={() => act("/api/v1/admin/people/{user_id}:reset", { password: true }, why.password, "New password given", cleared("password"))} />
          </div>
        </div>
      </section>
      <Problem text={problem} />
    </div>
  );
}

/** Puts the focus on the element with this test id once the page has drawn (the row a closed panel was opened from). */
function focusTestId(id: string) {
  requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-testid="${id}"]`)?.focus());
}

/** A temporary first password, shown this once: the platform keeps it nowhere (the owner, 2026-11-27). */
function TemporaryPassword({ page, onHide }: { page: Page; onHide: () => void }) {
  const [copied, setCopied] = useState(false);
  if (!page.temporary_password) return null;
  async function copy() {
    try { await navigator.clipboard.writeText(page.temporary_password ?? ""); setCopied(true); } catch { setCopied(false); }
  }
  return (
    <div className="banner warn temp-password" role="status" data-testid="people-temporary">
      <div>Temporary password for <strong>{page.temporary_for}</strong>:</div>
      <div className="temp-password-row">
        <code data-testid="people-temporary-password">{page.temporary_password}</code>
        <button type="button" className="btn small" onClick={() => void copy()} data-testid="people-temporary-copy">
          {copied ? "Copied" : "Copy"}</button>
        <button type="button" className="btn small" onClick={onHide} data-testid="people-temporary-hide">I have given it, hide it</button>
      </div>
      <div className="muted">
        Shown only now: it is not kept anywhere, and leaving this page loses it (then choose &ldquo;New password&rdquo;). Give
        it in person or by phone, not by email or chat. Keycloak makes them choose their own at their first sign-in.
      </div>
    </div>
  );
}

export function NotConnected({ page }: { page: Page }) {
  return (
    <Panel title="The console is not connected to Keycloak yet">
      <div className="banner warn" data-testid="people-not-ready">{page.problem}</div>
      <p className="muted">Once, in a terminal on your own computer. It connects to the server, where Keycloak runs, and there
        creates the console&apos;s service account <code>{page.service_client}</code>, its roles and a new secret, stores the
        secret here as the active key and tests it:</p>
      <pre className="code-block" data-testid="people-connect-command">{page.connect_command}</pre>
      <p className="muted mb-0">
        If you reach the server under another name, use that name after <code>ssh -t</code>. Keycloak asks for its own
        administrator&apos;s password in that terminal; it never reaches this app. Then reload this page: adding people,
        roles, moving, disabling and resets all happen here.
      </p>
    </Panel>
  );
}

export function People({ initial, tenantId }: { initial: Page; tenantId?: string }) {
  const [page, setPage] = useState(initial);
  const [company, setCompany] = useState(tenantId ?? "");
  const [open, setOpen] = useState<string | null>(null);
  const shown = useMemo(() => page.people.filter((p) => !company || p.tenant_id === company), [page.people, company]);
  // the person in the panel is found in every person, so one moved to another company stays in view
  const openPerson = page.people.find((p) => p.id === open) ?? null;
  const at = openPerson ? shown.findIndex((p) => p.id === openPerson.id) : -1;
  const close = useCallback(() => {
    const who = page.people.find((p) => p.id === open)?.username;
    setOpen(null);
    if (who) focusTestId(`person-${who}-open`);              // back to the row it was opened from
  }, [open, page.people]);
  // a reset answers with a notice or a temporary password, shown once above the list: the panel makes way for it
  function applied(next: Page) {
    setPage(next);
    if (!next.temporary_password && !next.notice) return;
    setOpen(null);
    focusTestId(next.temporary_password ? "people-temporary-copy" : "people-notice");
  }

  if (!page.ready) return <NotConnected page={page} />;

  return (
    <>
      {page.notice && (
        <div className="banner ok mb-16" tabIndex={-1} data-testid="people-notice">
          {page.notice}{" "}
          {page.notice_link && <a href={page.notice_link} target="_blank" rel="noreferrer" data-testid="people-notice-link">Open their page in Keycloak</a>}
        </div>
      )}
      {page.authenticator === "admins" && (
        <div className="banner warn mb-16" data-testid="people-authenticator-off">
          <strong>Authenticator off for now</strong> for everyone but platform administrators: others sign in and sign with
          their password alone (administrators still give the code). To turn it back on for everyone, from your computer:
          <pre className="code-block" data-testid="people-authenticator-on">{page.authenticator_on_command}</pre>
        </div>
      )}
      <TemporaryPassword page={page} onHide={() => setPage({ ...page, temporary_password: null, temporary_for: null })} />
      <AddPerson page={page} onDone={setPage} tenantId={tenantId} />
      <Panel title={tenantId ? "Its people in Keycloak" : "People"}>
        {!tenantId && (
          <div className="admin-filter mb-10">
            <label>Company
              <select value={company} onChange={(e) => setCompany(e.target.value)} data-testid="people-filter">
                <option value="">every company</option>
                {page.companies.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
          </div>
        )}
        <div className="table-scroll">
          <table data-testid="admin-people-list">
            <thead><tr><th>Person</th><th>Company</th><th>Roles</th><th>Sign-in</th><th>Added</th></tr></thead>
            <tbody>
              {shown.map((p) => (
                <tr key={p.id} data-testid={`person-${p.username}`}>
                  <td>
                    {/* the row opens the person's panel: their facts, history, changes and the danger section */}
                    <button type="button" className="link-btn" aria-expanded={open === p.id} onClick={() => setOpen(p.id)}
                            data-testid={`person-${p.username}-open`}>{p.name}</button>
                    <div className="muted">{p.username} · {p.email || "no email"}</div>
                  </td>
                  <td><CompanyName tenant={p.tenant_id} here={tenantId} /></td>
                  <td>{p.roles.map((r) => ROLE_LABEL[r] ?? r).join(", ") || "—"}</td>
                  <td>
                    <SignInChip person={p} />
                    <div className="muted">{signInWords(p, page)}</div>
                    {p.required_actions.length > 0 && (
                      <div className="muted">next sign-in: {p.required_actions.map((a) => ACTION_LABEL[a] ?? a).join(", ")}</div>
                    )}
                  </td>
                  <td>{when(p.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted mb-0">
          Choose a person to see their details and change, disable or reset them. The platform owner&apos;s role
          (<code>modeler-admin</code>) is given only in Keycloak&apos;s own console. People are disabled, never deleted. You
          cannot disable or move yourself here.
        </p>
      </Panel>
      {openPerson && (
        <SidePanel title={openPerson.name} label={`Person ${openPerson.name}`} testId="person-panel" onClose={close}
                   position={at >= 0 ? `${at + 1} of ${shown.length}` : undefined}
                   onPrev={at > 0 ? () => setOpen(shown[at - 1].id) : null}
                   onNext={at >= 0 && at < shown.length - 1 ? () => setOpen(shown[at + 1].id) : null}>
          <PersonDetail key={openPerson.id} person={openPerson} page={page} tenantId={tenantId} onDone={applied} />
        </SidePanel>
      )}
    </>
  );
}
