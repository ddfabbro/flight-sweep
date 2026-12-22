import { WINDOW_DAYS } from "./comparison.js";
const day = 86400000,
  num = (s) => Date.parse(s) / day,
  date = (d) => new Date(day * d),
  iso = (d) => date(d).toISOString().slice(0, 10);

// Calendar values are whole days. Only "today" comes from the device time zone.
export function localDay(now = new Date()) {
  return Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) / day;
}

const dow = (d) => date(d).getUTCDay();
const first = (d) => d - date(d).getUTCDate() + 1;
const range = (n) => Array.from({ length: Math.max(0, n) }, (_, i) => i);
function pto(d, r, weekend, holidays) {
  return range(r - d + 1).filter((i) => !weekend.includes(dow(d + i)) && !holidays.includes(d + i))
    .length;
}
function exclusion(d, r, weekend, holidays, limit, minimum) {
  const leave = pto(d, r, weekend, holidays);
  if (leave > limit) return "limit";
  if (leave && (r - d + 1) / leave < minimum) return "efficiency";
  return null;
}
// Google prices a search in its departure country's market, so a combined search covers
// departures from one country only. country(code) comes from the airport catalog.
function buildPlan(options, weekend, holidays, limit, minEfficiency, country = () => "") {
  const { from, to, start, end, trip, min } = options;
  const invalid = (reason) => ({ reason, count: 0 });
  const each = from.flatMap((origin) =>
    to.filter((t) => t !== origin).map((destination) => ({ origin, destination })),
  );
  // One Google search can cover every selected airport that departs from the same country.
  // Overlapping choices stay separate.
  const together = options.combine && each.length > 1 && !from.some((code) => to.includes(code));
  const markets = new Map();
  for (const code of [...from].sort()) {
    const market = country(code);
    markets.set(market, [...(markets.get(market) || []), code]);
  }
  const destination = [...to].sort().join(",");
  const routes = together
    ? [...markets.values()].map((codes) => ({ origin: codes.join(","), destination }))
    : each;
  if (!from.length || !to.length) return invalid("Select both airports to estimate search time.");
  if (!routes.length) return invalid("Choose different departure and arrival airports.");
  if (!start || !end || num(end) < num(start) || num(end) - num(start) >= WINDOW_DAYS)
    return invalid("Select an ordered window of up to 90 dates.");
  if (num(start) < localDay()) return invalid("Choose a departure date today or later.");
  const rt = trip === "Round trip",
    nights = rt ? min - 1 : 0;
  const candidates = range(num(end) - num(start) + 1 - nights).flatMap((i) => {
    const d = num(start) + i;
    return range(rt ? num(end) - d - nights + 1 : 1).map((j) => [d, d + nights + j]);
  });
  // Same-day returns are valid when the minimum length is one day.
  const size = num(end) - num(start) + 1;
  const possible = rt ? (size * (size + 1)) / 2 : size;
  const breakdown = { possible, length: possible - candidates.length, limit: 0, efficiency: 0 };
  const pairs = [],
    excluded = [];
  for (const pair of candidates) {
    const [d, r] = pair;
    const reason = exclusion(d, r, weekend, holidays, limit, minEfficiency);
    if (reason) {
      breakdown[reason]++;
      excluded.push(pair);
    } else pairs.push(pair);
  }
  if (!pairs.length) {
    const reason = candidates.length
      ? "No dates fit your PTO filters. Lower the minimum efficiency, raise the PTO limit or adjust the holiday calendar."
      : "The date window is shorter than your minimum trip length.";
    return { ...invalid(reason), breakdown, pairs };
  }
  function jobAt(index) {
    const [d, r] = pairs[Math.floor(index / routes.length)];
    const route = routes[index % routes.length];
    return {
      d,
      r,
      body: {
        ...route,
        outbound: iso(d),
        inbound: rt ? iso(r) : null,
        people: options.people,
        cabin: options.cabin,
        hours: options.max,
        currency: options.currency,
        delay: options.delay,
        timeout: options.timeout,
        retention: options.retention,
        return_limit: options.return_limit,
        force_refresh: options.force_refresh,
      },
    };
  }
  return { breakdown, pairs, excluded, routes, count: pairs.length * routes.length, jobAt };
}

export { num, date, iso, first, dow, range, pto, exclusion, buildPlan };
