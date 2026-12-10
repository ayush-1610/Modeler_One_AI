// The Run page's campaign start (T64, the owner 2026-12-10): the plan is prepared and shown before anyone signs it, only
// a MIDD lead (the reviewer role) signs it, and the start carries everything prepare staged, the model system included.
// Pure tests of lib/run-plan.ts: no page, no server.
import { expect, test } from "@playwright/test";

import { mapRecord, maySignMap, planFacts, startBody, type Prepared } from "../lib/run-plan";

const PREPARED: Prepared = {
  map_id: "map_1a2b3c4d", compound: "Exampleamide", cpf_uri: "file:///p/cpf.json", cpf_sha256: "c".repeat(64),
  map_uri: "file:///p/map.json", map_sha256: "d".repeat(64), observed_uri: "file:///p/observed.json",
  stages: ["S0", "S1", "S2"], tier: "medium", origins: {},
  studies: [{ study_id: "EX-01", assignment: "calibration" }, { study_id: "EX-02", assignment: "verification" }],
  not_evaluable: ["EX-03"],
};

test("the start carries the model system prepare staged", () => {
  const withSystem = { ...PREPARED, system_uri: "file:///p/system.json", system_sha256: "e".repeat(64) };
  const body = startBody(withSystem);
  expect(body.system_uri).toBe("file:///p/system.json");
  expect(body.system_sha256).toBe("e".repeat(64));
  expect(body).toMatchObject({ map_id: "map_1a2b3c4d", model_risk: "medium", cpf_sha256: "c".repeat(64) });
});

test("the MAP's approval names this project's MAP and signs the staged bytes", () => {
  expect(mapRecord("proj-a", PREPARED)).toEqual({ record_id: "proj-a/map_1a2b3c4d", record_sha256: "d".repeat(64) });
});

test("a single compound's start sends no model system", () => {
  const body = startBody(PREPARED);
  expect(body.system_uri ?? "").toBe("");
  expect(body.system_sha256 ?? "").toBe("");
});

test("the signer sees the studies, those not evaluable, and the model system before signing", () => {
  const facts = planFacts({ ...PREPARED, system_sha256: "e".repeat(64), not_evaluated: ["EX-04"] });
  expect(facts.studies).toEqual(["EX-01 (calibration)", "EX-02 (verification)"]);
  expect(facts.notEvaluable).toEqual(["EX-03"]);
  expect(facts.notEvaluated).toEqual(["EX-04"]);
  expect(facts.system).toBe("eeeeeeeeeeee");
  expect(facts.blockers).toEqual([]);
});

test("what the applications still need blocks the signature", () => {
  const facts = planFacts({ ...PREPARED, application_problems: ["virtual BE: the reference product's release is not set"] });
  expect(facts.blockers).toEqual(["virtual BE: the reference product's release is not set"]);
});

test("only a MIDD lead (the reviewer role) signs a MAP", () => {
  expect(maySignMap(["modeler-viewer", "modeler-reviewer"])).toBe(true);
  expect(maySignMap(["modeler-curator"])).toBe(false);
  expect(maySignMap(null)).toBe(false);
});

test("when the roles cannot be read, the signature is offered and the API decides", () => {
  expect(maySignMap(null, true)).toBe(true);                // the API refuses a MAP approval without the reviewer role
  expect(maySignMap(null, false)).toBe(false);              // still loading: not yet
});

