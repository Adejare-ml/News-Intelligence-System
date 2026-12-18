import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { sectorOf, sectors, type SectorsPayload } from "./sectors.ts";

describe("sectorOf", () => {
  test("folds spellings of one sector together", () => {
    for (const s of ["Fintech", "FinTech", "Fintech / Payments", "Fintech/Payments", "Payments", "Crypto Exchange"]) {
      assert.equal(sectorOf(s), "Fintech and payments", s);
    }
    assert.equal(sectorOf("Oil & Gas Services"), "Oil and gas");
    assert.equal(sectorOf("Banking/Development Finance"), "Banking, finance and insurance");
    assert.equal(sectorOf("Power/Energy"), "Power and energy");
    assert.equal(sectorOf("Logistics & Port Operations"), "Transport and logistics");
  });

  test("drops what is not a business sector", () => {
    for (const s of ["General", "Political Party", "Politics", "Labor Union", "Labour Union", "Non-Profit/Legal Advocacy", "Civil Society", "Business Association", ""]) {
      assert.equal(sectorOf(s), null, s);
    }
  });

  test("anything unmatched keeps its first segment", () => {
    assert.equal(sectorOf("Hospitality"), "Hospitality");
    assert.equal(sectorOf("Education"), "Education");
  });
});

describe("sectors", () => {
  const payload: SectorsPayload = {
    generated: "2026-12-02 14:30:33",
    sectors: [
      { industry: "General", companies: 959, mentions: 1570, risk: { Low: 833, Critical: 56 } },
      { industry: "Fintech", companies: 3, mentions: 10, risk: { Low: 2, Medium: 1 } },
      { industry: "Payments", companies: 4, mentions: 5, risk: { High: 3, Low: 1 } },
      { industry: "Banking", companies: 6, mentions: 20, risk: { Critical: 1, Low: 4, Unknown: 1 } },
      { industry: "Political Party", companies: 9, mentions: 30, risk: { High: 9 } },
      { industry: "Cement", companies: 2, mentions: 5, risk: { Low: 2 } },
    ],
    classified: { inferred: 4, public: 10, civil: 3, not_entity: 7, unresolved: 959 },
  };

  test("merges, filters small and non-business sectors, orders by companies", () => {
    const s = sectors(payload)!;
    assert.deepEqual(s.sectors.map((x) => x.name), ["Fintech and payments", "Banking, finance and insurance"]);
    const fin = s.sectors[0];
    assert.equal(fin.companies, 7);
    assert.equal(fin.mentions, 15);
    assert.deepEqual(fin.risk, { Critical: 0, High: 3, Medium: 1, Low: 3 });
    assert.equal(Math.round(fin.highShare * 100), 43);
    assert.equal(s.unclassified, 959);
    assert.equal(s.asOf, "2026-12-02");
  });

  test("carries what the pipeline made of the General rows", () => {
    const s = sectors({ ...payload, sectors: [...payload.sectors!, { industry: "Banking", companies: 2, mentions: 2, risk: { Low: 2 }, inferred: 2 }] })!;
    assert.equal(s.inferred, 4);
    assert.deepEqual(s.notBusinesses, { public: 10, civil: 3, notEntity: 7 });
    assert.equal(s.sectors.find((x) => x.name.startsWith("Banking"))!.inferred, 2);
    // An export from before the classifier reads as all zeros.
    assert.deepEqual(sectors({ sectors: payload.sectors })!.notBusinesses, { public: 0, civil: 0, notEntity: 0 });
  });

  test("an unnamed level counts as Low", () => {
    assert.equal(sectors(payload)!.sectors[1].risk.Low, 5);
  });

  test("nothing to show is null", () => {
    assert.equal(sectors({ sectors: [{ industry: "General", companies: 10 }] }), null);
    assert.equal(sectors(null), null);
  });
});
