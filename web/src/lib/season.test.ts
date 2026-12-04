import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { seasonOn, resolveSeason } from "./season.ts";

// Local-time dates, as the reader's browser sees them.
const day = (y: number, m: number, d: number) => new Date(y, m - 1, d, 12);

describe("festive season window", () => {
  test("runs from 1 December to 6 January", () => {
    assert.equal(seasonOn(day(2026, 11, 30)), null);
    assert.equal(seasonOn(day(2026, 12, 1))?.id, "festive");
    assert.equal(seasonOn(day(2026, 12, 25))?.id, "festive");
    assert.equal(seasonOn(day(2027, 1, 6))?.id, "festive");
    assert.equal(seasonOn(day(2027, 1, 7)), null);
  });

  test("New Year's Eve and New Year's Day add glitter", () => {
    assert.deepEqual(seasonOn(day(2026, 12, 30)), { id: "festive", glitter: false });
    assert.deepEqual(seasonOn(day(2026, 12, 31)), { id: "new-year", glitter: true });
    assert.deepEqual(seasonOn(day(2027, 1, 1)), { id: "new-year", glitter: true });
    assert.deepEqual(seasonOn(day(2027, 1, 2)), { id: "festive", glitter: false });
  });

  test("nothing in midsummer", () => {
    assert.equal(seasonOn(day(2026, 7, 15)), null);
  });
});

describe("reader choice and previews", () => {
  test("in season it shows unless the reader turned it off", () => {
    assert.equal(resolveSeason(day(2026, 12, 4)).enabled, true);
    const off = resolveSeason(day(2026, 12, 4), { optedOut: true });
    assert.equal(off.enabled, false);
    // The season is still known, so the footer can offer to turn it back on.
    assert.equal(off.season?.id, "festive");
  });

  test("out of season it stays off", () => {
    assert.deepEqual(resolveSeason(day(2026, 3, 4)), { season: null, enabled: false });
  });

  test("?season=on previews it any time, even after an opt-out", () => {
    const s = resolveSeason(day(2026, 3, 4), { override: "on", optedOut: true });
    assert.equal(s.enabled, true);
    assert.equal(s.season?.id, "festive");
  });

  test("?season=new-year previews the glitter", () => {
    assert.deepEqual(resolveSeason(day(2026, 3, 4), { override: "New-Year" }), {
      season: { id: "new-year", glitter: true },
      enabled: true,
    });
  });

  test("?season=off hides it for this visit", () => {
    assert.equal(resolveSeason(day(2026, 12, 4), { override: "off" }).enabled, false);
  });

  test("an unknown preview value is ignored", () => {
    assert.equal(resolveSeason(day(2026, 12, 4), { override: "summer" }).enabled, true);
  });
});
