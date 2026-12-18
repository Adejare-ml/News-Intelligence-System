import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { outletKey, outletName, outlets, feeds, explainError } from "./publishers.ts";

describe("outlet names", () => {
  test("folds the names feeds use for one outlet", () => {
    for (const n of ["Punch Newspapers", "The Punch", "punchng", "punchng.com"]) assert.equal(outletName(n), "Punch", n);
    for (const n of ["Vanguard News", "Vanguard", "vanguardngr"]) assert.equal(outletName(n), "Vanguard", n);
    assert.equal(outletName("Premium Times Nigeria"), "Premium Times");
    assert.equal(outletName("The Guardian Nigeria News"), "The Guardian Nigeria");
    assert.equal(outletName("guardian.ng"), "The Guardian Nigeria");
    assert.equal(outletName("The Guardian"), "The Guardian"); // the UK paper stays itself
    assert.equal(outletName("guardian"), "The Guardian"); // the Guardian API's label
  });

  test("an unknown name is kept as written", () => {
    assert.equal(outletName("Voice of Nigeria"), "Voice of Nigeria");
    assert.equal(outletKey("www.example.com.ng"), "example");
  });
});

describe("outlets", () => {
  const rows = [
    { source: "Punch Newspapers", total: 100, published: 40, avg_risk: 30, last_seen: "2026-12-01" },
    { source: "The Punch", total: 50, published: 25, avg_risk: 24, last_seen: "2026-12-02" },
    { source: "punchng.com", total: 10, published: 5, last_seen: "2026-10-05" },
    { source: "Nairametrics", total: 80, published: 40, avg_risk: 33.3, last_seen: "2026-12-02" },
    { source: "", total: 5 },
  ];

  test("merges aliases, weights risk by volume, keeps the latest sighting", () => {
    const [punch, naira] = outlets(rows);
    assert.equal(punch.name, "Punch");
    assert.equal(punch.screened, 160);
    assert.equal(punch.kept, 70);
    assert.equal(Math.round(punch.keepRate * 100), 44);
    assert.equal(punch.avgRisk, 28); // (30*100 + 24*50) / 150; the undated-risk row adds none
    assert.equal(punch.lastSeen, "2026-12-02");
    assert.deepEqual(punch.aliases, ["Punch Newspapers", "The Punch", "punchng.com"]);
    assert.equal(naira.name, "Nairametrics");
  });

  test("no rows, no outlets", () => {
    assert.deepEqual(outlets(null), []);
  });
});

describe("feeds", () => {
  const health = {
    sources: {
      "Google News RSS": { last_count: 911, empty_runs: 0, last_ok: "2026-12-04 09:22:03" },
      Guardian: { last_count: 0, empty_runs: 87, last_ok: "", last_error: "HTTP 401" },
      "Outlet: Vanguard": { last_count: 20, empty_runs: 0, last_ok: "2026-12-04 09:22:03" },
      "Outlet: Punch": { last_count: 0, empty_runs: 1, last_ok: "2026-12-03 09:00:00" },
    },
  };

  test("failing first, then quiet, then working; outlet prefix dropped", () => {
    const f = feeds(health);
    assert.deepEqual(f.map((x) => [x.name, x.status]), [
      ["Guardian", "failing"], ["Punch", "quiet"], ["Google News RSS", "ok"], ["Vanguard", "ok"],
    ]);
    assert.equal(f[0].lastError, "HTTP 401");
    assert.equal(f[0].kind, "api");
    assert.equal(f[2].kind, "search");
    assert.equal(f[3].kind, "outlet");
    assert.equal(f[1].lastOk, "2026-12-03");
  });

  test("reasons in plain words", () => {
    assert.equal(explainError("HTTP 401"), "refusing AURA's requests");
    assert.equal(explainError("HTTP 503"), "having server trouble");
    assert.equal(explainError("ReadTimeout"), "not answering in time");
    assert.equal(explainError(""), "");
  });
});
