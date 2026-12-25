import test from "node:test";
import assert from "node:assert/strict";
import { buildPlan, pto, num } from "../../frontend/src/plan.js";

const input = {
  from: ["NRT", "HND"],
  to: ["TBS"],
  start: "2099-04-29",
  end: "2099-05-05",
  min: 3,
  trip: "Round trip",
};
test("each valid date pair is multiplied by distinct airport routes", () => {
  const plan = buildPlan(input, [0, 6], [], Infinity, 1);
  assert.equal(plan.count, 30);
  assert.deepEqual(plan.breakdown, { possible: 28, length: 13, limit: 0, efficiency: 0 });
  assert.equal(plan.jobAt(1).body.origin, "HND");
  assert.equal(plan.jobAt(29).body.inbound, input.end);
});
test("airports searched together make one route per date pair", () => {
  const plan = buildPlan({ ...input, combine: true }, [0, 6], [], Infinity, 1);
  assert.equal(plan.count, 15);
  assert.deepEqual(plan.routes, [{ origin: "HND,NRT", destination: "TBS" }]);
  const overlap = buildPlan(
    { ...input, combine: true, to: ["HND", "TBS"] },
    [0, 6],
    [],
    Infinity,
    1,
  );
  assert.equal(overlap.routes.length, 3);
});
test("airports searched together split by departure country", () => {
  const country = (code) => ({ GVA: "CH", ZRH: "CH", MLH: "FR", NRT: "JP" })[code];
  const plan = buildPlan(
    { ...input, combine: true, from: ["ZRH", "MLH", "GVA"], to: ["TBS", "NRT"] },
    [0, 6],
    [],
    Infinity,
    1,
    country,
  );
  // Destinations never set the market, so they stay together.
  assert.deepEqual(plan.routes, [
    { origin: "GVA,ZRH", destination: "NRT,TBS" },
    { origin: "MLH", destination: "NRT,TBS" },
  ]);
  assert.equal(plan.count, 30);
  assert.equal(plan.jobAt(1).body.origin, "MLH");
});
test("zero PTO always qualifies and overlapping holidays count only once", () => {
  const d = num(input.start);
  assert.equal(pto(d, d + 6, [0, 6], [d, d + 1, d + 2, d + 3, d + 4, d + 5, d + 6]), 0);
  const plan = buildPlan(input, [0, 1, 2, 3, 4, 5, 6], [], 0, 10);
  assert.equal(plan.count, 30);
});
test("a one-way search never pairs the same airport with itself", () => {
  const plan = buildPlan({ ...input, trip: "One way", to: ["HND"] }, [], [], Infinity, 1);
  assert.equal(plan.count, 7);
  assert.equal(plan.jobAt(0).body.inbound, null);
});
test("reject windows longer than 90 calendar days", () => {
  assert.equal(buildPlan({ ...input, end: "2100-01-01" }, [], [], Infinity, 1).count, 0);
});
test("Golden Week demo limits the 153 date pairs to 46 before fetching", (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: Date.UTC(2027, 2, 1) });
  const holidays = ["04-29", "05-03", "05-04", "05-05"].map((day) => num("2027-" + day));
  const plan = buildPlan(
    {
      ...input,
      from: ["HND"],
      to: ["LHR"],
      start: "2027-04-24",
      end: "2027-05-10",
      min: 7,
      max: 20,
    },
    [0, 6],
    holidays,
    4,
    1,
  );
  assert.deepEqual(plan.breakdown, { possible: 153, length: 87, limit: 20, efficiency: 0 });
  assert.equal(plan.count, 46);
  assert.equal(plan.jobAt(0).body.hours, 20);
  for (const [depart, back] of plan.pairs) {
    assert.ok(back - depart + 1 >= 7);
    assert.ok(pto(depart, back, [0, 6], holidays) <= 4);
  }
});
