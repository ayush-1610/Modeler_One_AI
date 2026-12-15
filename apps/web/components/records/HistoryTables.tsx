"use client";

// History's two lists of events (P-21, the console redesign's slice 7), as console tables with a text filter and
// sortable heads: the project's audit trail (`GET /audit`) and its signatures (`GET /signatures`, R-N09, which holds
// the decisions on its campaigns' escalations the audit trail's filter leaves out). Read only: nothing is decided here.
// An audit row opens on its before → after (UX-07), through D-15's rule: an event about a blinded study shows no value,
// says why, and has the digits of its reason masked, as the API masks an intake decision's reason. Each event reads as a
// sentence (UX-14, C17: `lib/words.ts` `auditSentence`, which names the actor, action and record only, never a value),
// its raw record (the action and the record's id as stored) one click away.

import { Fragment } from "react";

import { WITHHELD } from "@/components/delivery/shared";
import { Table } from "@/components/kit/Table";
import { Clip } from "@/components/kit/Clip";
import type { Schema } from "@/lib/api";
import { auditSentence, whenText } from "@/lib/words";

type AuditEvent = Schema<"AuditTrail">["events"][number];
type Signature = Schema<"SignatureRegister">["signatures"][number];

const when = (iso: string) => whenText(iso, { seconds: true });

/** What D-15 leaves of a person's words about a blinded study: every digit masked (the API's `intake_decisions.mask`). */
const masked = (text: string) => text.replace(/\d/g, "•");

/** The studies D-15 withholds now (`GET /blinding`'s `blinded`: none when blinding is off or the plan is signed), or
 *  null when they could not be read, and then no event's values are shown. */
export type Blinded = readonly string[] | null;

/** Why an event's before → after is withheld (D-15), or null when it may be shown: it names a blinded study (in its
 *  record, its values or its reason), or the API masked its reason (an intake decision about a blinded study's values
 *  or a file that holds them). `record`: the event's record without the project's id. The API returns an event's
 *  values as recorded, so the mask is applied here. */
function withheldWhy(e: AuditEvent, record: string, blinded: Blinded): string | null {
  if (blinded === null) return "whether a study is blinded could not be read, so no value is shown";
  if (!blinded.length) return null;
  const said = `${record} ${JSON.stringify(e.before ?? null)} ${JSON.stringify(e.after ?? null)} ${e.reason ?? ""}`.toLowerCase();
  const named = blinded.filter((s) => said.includes(s.toLowerCase()));
  if (named.length) return `it names ${named.length === 1 ? "study" : "studies"} ${named.join(", ")}, blinded until the plan is signed (D-15)`;
  if (e.resource_type === "intake" && e.reason?.includes("•")) return "it is about a blinded study's values, blinded until the plan is signed (D-15)";
  return null;
}

function show(value: unknown): string {
  if (value === null || value === undefined) return "—";
  return typeof value === "string" ? value : JSON.stringify(value);
}

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

/** An event's before → after, field by field when either side is an object (a field only one side has is "—" on the
 *  other), else as one line. */
function lines(before: unknown, after: unknown): { field: string; before: unknown; after: unknown }[] {
  const b = isRecord(before) ? before : null, a = isRecord(after) ? after : null;
  if ((b || a) && (b || before == null) && (a || after == null)) {
    return [...new Set([...Object.keys(b ?? {}), ...Object.keys(a ?? {})])].map((k) => ({ field: k, before: b?.[k], after: a?.[k] }));
  }
  return [{ field: "", before, after }];
}

/** One side of a field's before → after: "—" where that side has none; struck or marked only where the two differ. */
function Side({ value, tone, same }: { value: unknown; tone: string; same: boolean }) {
  if (value === undefined || value === null) return <span className="muted">—</span>;
  return <span className={same ? undefined : tone}><Clip text={show(value)} /></span>;
}

function AuditChange({ e, why }: { e: AuditEvent; why: string | null }) {
  if (e.before == null && e.after == null) return <span className="muted">—</span>;
  return (
    <details data-testid={`audit-change-${e.seq}`}>
      <summary className="nowrap">before → after</summary>
      {why ? <p className="delivery-withheld m-4-0" data-testid={`audit-withheld-${e.seq}`}>{WITHHELD}: {why}.</p> : (
        // a definition list, not a table: the audit table's rows stay its own (a filter or a count reads them)
        <dl className="kv-list m-4-0">
          {lines(e.before, e.after).map((l) => (
            <Fragment key={l.field}>
              <dt>{l.field ? <code>{l.field}</code> : "value"}</dt>
              <dd><Side value={l.before} tone="diff-del" same={show(l.before) === show(l.after)} /> → <Side value={l.after}
                    tone="diff-add" same={show(l.before) === show(l.after)} /></dd>
            </Fragment>
          ))}
        </dl>
      )}
    </details>
  );
}

export function AuditTable({ events, projectId, blinded }: { events: AuditEvent[]; projectId: string; blinded: Blinded }) {
  const own = (id: string) => (id.startsWith(`${projectId}/`) ? id.slice(projectId.length + 1) : id);
  const why = new Map(events.map((e) => [e.seq, withheldWhy(e, own(e.resource_id), blinded)]));
  // a withheld event's reason as the viewer may read it: its digits masked, in the row and in what the filter matches
  const reason = (e: AuditEvent) => (e.reason && why.get(e.seq) ? masked(e.reason) : e.reason);
  const said = (e: AuditEvent) => auditSentence({ ...e, resource_id: own(e.resource_id) });
  return (
    <Table caption="Audit trail" rows={events} rowKey={(e) => String(e.seq)} rowTestId={(e) => `audit-${e.seq}`} testId="audit-table"
           filter={{ placeholder: "Filter events (who, action, record, reason)", testId: "audit-filter",
                     text: (e) => `${said(e)} ${e.actor} ${e.action} ${e.resource_type} ${e.resource_id} ${reason(e) ?? ""}` }}
           columns={[
             { key: "seq", label: "#", num: true, sort: (e) => e.seq, render: (e) => e.seq },
             { key: "when", label: "When", sort: (e) => e.occurred_at, render: (e) => <span className="nowrap">{when(e.occurred_at)}</span> },
             { key: "what", label: "What happened", sort: (e) => said(e), render: (e) => (
               <>
                 <span data-testid={`audit-said-${e.seq}`}>{said(e)}</span>
                 <details className="fs-12" data-testid={`audit-raw-${e.seq}`}>
                   <summary className="muted nowrap">Raw record</summary>
                   <code>{e.action}</code> <code>{e.resource_type}:{own(e.resource_id)}</code>
                 </details>
               </>) },
             { key: "reason", label: "Reason", render: (e) => <Clip text={reason(e)} /> },
             { key: "change", label: "Change", render: (e) => <AuditChange e={e} why={why.get(e.seq) ?? null} /> },
           ]}
           empty="No events yet." />
  );
}

const MEANING_TONE: Record<string, string> = { Approved: "low", Reviewed: "brand", Authored: "neutral" };

export function SignatureTable({ signatures }: { signatures: Signature[] }) {
  return (
    <Table caption="Signatures" rows={signatures} rowKey={(s) => `${s.seq}-${s.signature_id}`} rowTestId={(s) => `signature-${s.signature_id}`}
           testId="signature-table"
           filter={{ placeholder: "Filter signatures (signer, meaning, record)", testId: "signature-filter",
                     text: (s) => `${s.printed_name ?? ""} ${s.signer_id} ${s.meaning} ${s.record_type} ${s.record_id}` }}
           columns={[
             { key: "when", label: "Signed", sort: (s) => s.signed_at, render: (s) => <span className="nowrap">{when(s.signed_at)}</span> },
             { key: "who", label: "Signer", sort: (s) => s.printed_name ?? s.signer_id,
               render: (s) => <>{s.printed_name ?? s.signer_id}{s.printed_name && <span className="muted fs-12"> · {s.signer_id}</span>}</> },
             { key: "meaning", label: "Meaning", sort: (s) => s.meaning,
               render: (s) => <span className={`chip ${MEANING_TONE[s.meaning] ?? "neutral"}`}>{s.meaning}</span> },
             { key: "record", label: "Record", sort: (s) => `${s.record_type} ${s.record_id}`,
               render: (s) => <><span className="muted">{s.record_type.replace(/[-_]/g, " ")}</span> <code>{s.record_id}</code></> },
             { key: "hash", label: "Record hash", render: (s) => <code title={s.record_sha256}>{s.record_sha256.slice(0, 12)}…</code> },
             { key: "id", label: "Signature", render: (s) => <code>{s.signature_id}</code> },
           ]}
           empty="No signature on this project's records yet." />
  );
}
