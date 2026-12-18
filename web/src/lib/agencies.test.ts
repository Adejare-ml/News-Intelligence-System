import { test } from "node:test";
import assert from "node:assert/strict";
import { bodyName, actionOf, publicBodies, type AgencyRow } from "./agencies.ts";

test("folds the many spellings of one body to one name", () => {
  for (const raw of [
    "EFCC",
    "The Economic and Financial Crimes Commission",
    "Economic and Financial Crimes Commission (EFCC)",
    "Abuja The Economic and Financial Crimes Commission",
  ]) assert.equal(bodyName(raw), "EFCC", raw);
  assert.equal(bodyName("Nigeria Customs Service, Sokoto/Zamfara Area Command"), "Nigeria Customs Service");
  assert.equal(bodyName("Nigerian National Petroleum Company (NNPC)"), "NNPC");
  assert.equal(bodyName("the Planning and Budget Commission Archives"), "Planning and Budget Commission");
  assert.equal(bodyName("The North-West Development Commission’s"), "North-West Development Commission");
  assert.equal(bodyName("Federal Governments"), "Federal Government");
});

test("leaves out parties, unions, campaigners and fragments", () => {
  for (const raw of ["All Progressives Congress", "Academic Staff Union of Universities (ASUU)", "SERAP", "Airline Operators of Nigeria", "d’État de la Commission", "", "XY"])
    assert.equal(bodyName(raw), "", raw);
  assert.equal(bodyName("FG"), "Federal Government");
});

test("maps the extractor's events to what a reader calls them", () => {
  assert.equal(actionOf("Corruption"), "Investigation");
  assert.equal(actionOf("Procurement"), "Contract");
  assert.equal(actionOf("Earnings"), "Other");
  assert.equal(actionOf(undefined), "Other");
});

const row = (Agency: string, Event: string, Article: string, Date: string): AgencyRow => ({ Agency, Event, Article, Date });

test("ranks the bodies named most in the window, one count per story", () => {
  const rows = [
    row("EFCC", "Corruption", "EFCC arraigns ex-governor - Punch", "2026-12-02"),
    row("Economic and Financial Crimes Commission", "Corruption", "EFCC arraigns ex-governor - Punch", "2026-12-02"),
    row("EFCC", "Policy", "EFCC opens new office - Vanguard", "2026-11-20"),
    row("NNPC", "Audit", "NNPC accounts queried - ThisDay", "2026-11-30"),
    row("NNPC Limited", "Other", "NNPC raises petrol price - Punch", "2026-11-29"),
    row("Senate", "Policy", "Senate passes bill - Punch", "2026-11-28"),
    row("Nigerian Senate", "Appointment", "Senate confirms nominee - Punch", "2026-11-27"),
    row("CBN", "Policy", "CBN holds rate - Punch", "2026-09-01"),
    row("CBN", "Policy", "CBN cuts rate - Punch", "2026-09-02"),
    row("Lone Agency", "Policy", "One story - Punch", "2026-12-01"),
  ];
  const out = publicBodies(rows);
  assert.ok(out);
  assert.deepEqual(out.bodies.map((b) => [b.name, b.total]), [["EFCC", 2], ["NNPC", 2], ["Senate", 2]]);
  const efcc = out.bodies[0];
  assert.equal(efcc.actions.Investigation, 1);
  assert.equal(efcc.actions.Policy, 1);
  assert.deepEqual(efcc.latest, { headline: "EFCC arraigns ex-governor", date: "2026-12-02", action: "Investigation" });
  assert.equal(out.to, "2026-12-02");
  assert.equal(out.from, "2026-11-03");
  assert.equal(out.count, 4);
});

test("too little data gives nothing", () => {
  assert.equal(publicBodies([]), null);
  assert.equal(publicBodies(null), null);
  assert.equal(publicBodies([row("EFCC", "Policy", "A", "2026-12-01"), row("EFCC", "Policy", "B", "2026-12-01")]), null);
});
