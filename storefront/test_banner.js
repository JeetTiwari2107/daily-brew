"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { isBannerActive } = require("./banner.js");

const offer = {
  enabled: true,
  title: "Demo offer",
  message: "Save on a demo order.",
  code: "DEMO",
  start_date: "2026-12-01",
  end_date: "2026-12-31",
};

test("banner is hidden before its start date", () => {
  assert.equal(isBannerActive(offer, "2026-11-30"), false);
});

test("banner includes its start date", () => {
  assert.equal(isBannerActive(offer, "2026-12-01"), true);
});

test("banner includes its end date", () => {
  assert.equal(isBannerActive(offer, "2026-12-31"), true);
});

test("banner is hidden after its end date", () => {
  assert.equal(isBannerActive(offer, "2027-01-01"), false);
});

test("missing or invalid offer/date configuration is inactive", () => {
  assert.equal(isBannerActive(null, "2026-12-10"), false);
  assert.equal(isBannerActive({ ...offer, start_date: "2026-02-30" }, "2026-12-10"), false);
  assert.equal(isBannerActive({ ...offer, end_date: "2026-11-30" }, "2026-12-10"), false);
  assert.equal(isBannerActive(offer, "2026-02-30"), false);
  assert.equal(isBannerActive({ ...offer, code: "" }, "2026-12-10"), false);
});