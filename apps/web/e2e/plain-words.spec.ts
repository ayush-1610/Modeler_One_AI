// Plain words for internal codes (UX-14: R13, C17, C39; docs/product-experience-audit/H1_PLAN.md task 11). Pure: no
// server, no browser. Agents by what they do (from the agents' registry), audit events as sentences that name the
// actor, the action and the record only (never a value: D-15), record statuses in words, check labels without their
// internal references; the owner's four status words of Inputs unchanged.
import { expect, test } from "@playwright/test";

import { agentName, auditSentence, checkLabel, recordStatusText, STATUS_WORD } from "../lib/words";

test.describe.configure({ mode: "parallel" });

test("an audit event reads as a sentence: who did what to which record", () => {
  expect(auditSentence({ action: "dataroom.upload", actor: "Dev User", resource_type: "dataroom", resource_id: "a".repeat(64) }))
    .toBe("Dev User uploaded a file to the Data room (aaaaaaaa…)");
  expect(auditSentence({ action: "artifact.create", actor: "Dev User", resource_type: "model_plan", resource_id: "main@v1" }))
    .toBe("Dev User created the model plan (main, version 1)");
  expect(auditSentence({ action: "signature.create", actor: "dev-user", resource_type: "map", resource_id: "plan-v2" }))
    .toBe("dev-user signed the Model Analysis Plan (plan-v2)");
  expect(auditSentence({ action: "project.archive", actor: "Dev User", resource_type: "project", resource_id: "p1" }))
    .toBe("Dev User archived the project");
  // the software's own entries are the system's, not a person's
  expect(auditSentence({ action: "dataroom.run.interrupted", actor: "system:dataroom-resume", resource_type: "dataroom",
                         resource_id: "run" })).toBe("The system (dataroom resume) recorded that the Data room run was interrupted");
  expect(auditSentence({ action: "artifact.revise", actor: "code:data-room", resource_type: "brief", resource_id: "main@v3" }))
    .toBe("The system (data room) revised the brief (main, version 3)");
  expect(auditSentence({ action: "intake.run", actor: "code", resource_type: "intake", resource_id: "run-1" }))
    .toBe("The system read a delivery");
});

test("an unknown action gives the action itself, never a blank", () => {
  const said = auditSentence({ action: "intake.override", actor: "Dev User", resource_type: "intake", resource_id: "r-1" });
  expect(said).toContain("intake.override");
  expect(said).toBe("Dev User: intake.override on the delivery (r-1)");
  expect(auditSentence({ action: "", actor: "", resource_type: "", resource_id: "" })).toBe("Someone: an unnamed action on a record");
});

test("an audit sentence never carries a value or a reason (D-15)", () => {
  // a blinded study's value entered in the Data room: the event's after and reason hold the number, the sentence does not
  const event = { action: "dataroom.enter", actor: "Dev User", resource_type: "dataroom", resource_id: "study.S-01.n_completed",
                  after: { value: 731, unit: "" }, reason: "731 completed, Table 2" };
  const said = auditSentence(event);
  expect(said).toBe("Dev User entered a value in the Data room (study.S-01.n_completed)");
  expect(said).not.toContain("731");
});

test("an agent's code in words, from the agents' registry", () => {
  expect(agentName("A5")).toBe("the plan agent");
  expect(agentName("A4")).toBe("the reading agent");
  expect(agentName("A2")).toBe("the literature agent");
  expect(agentName("A10")).toBe("the Data room's findings agent");
  // a code the registry does not hold is never given an invented name
  expect(agentName("A99")).toBe("A99");
});

test("a check's label drops its internal reference", () => {
  // the slot gate's check is known: its label in words, no "(slot-first decision 3)"
  expect(checkLabel("every required slot filled (slot-first decision 3)")).toBe("Every required model input filled");
  // a check with no words here is shown as sent, without the reference (lib/plain.ts)
  expect(checkLabel("every pathway kind named (slot-first decision 4)")).toBe("every pathway kind named");
  expect(checkLabel("some_new check (D-29)")).toBe("some new check");
});

test("a record's status in words; the owner's status words and UNVERIFIED unchanged", () => {
  expect(recordStatusText("AWAITING_SIGNATURE")).toBe("awaiting signature");
  expect(recordStatusText("IN_REVIEW")).toBe("in review");
  expect(recordStatusText("STALE")).toBe("out of date");
  expect(recordStatusText("PASSED")).toBe("passed");
  expect(recordStatusText("SOMETHING_NEW")).toBe("something new");
  expect(recordStatusText("UNVERIFIED")).toBe("UNVERIFIED");
  expect(STATUS_WORD).toEqual({ missing: "Missing", to_confirm: "To confirm", to_decide: "To decide", done: "Done" });
});
