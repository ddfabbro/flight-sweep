// All times in seconds. The delay is shared by workers, not divided by them.
export class SearchClock {
  constructor({ workers, delay, trip, return_limit, scan }, count) {
    this.delay = delay;
    this.workers = Math.min(workers, count);
    this.remaining = count;
    // Provisional estimate until we see the first uncached route/date: one outbound page
    // and up to five return pages. A scan loads only the outbound page.
    this.pages = trip === "Round trip" && !scan ? 1 + Math.min(5, return_limit || 5) : 1;
    this.latency = 2;
    this.average = 0;
    this.samples = 0;
    this.active = new Set();
    this.nextStart = 0;
  }
  start(now) {
    const job = { start: now };
    this.active.add(job);
    return job;
  }
  finish(job, now, data) {
    if (!this.active.delete(job)) return;
    this.remaining--;
    // Cache hits and immediate failures must not make live lookups look faster.
    if (data?.cached || data?.requests === 0 || !data) return;
    const elapsed = Math.max(0.01, now - job.start);
    const weight = 1 / Math.min(8, ++this.samples);
    this.average += weight * (elapsed - this.average);
    const requests = data.requests ?? 1;
    this.pages += weight * (requests - this.pages);
    const service = data.network_seconds > 0 ? data.network_seconds / requests : elapsed / requests;
    this.latency += weight * (service - this.latency);
    this.nextStart = now + Math.max(0, this.delay - service);
  }
  estimate(now) {
    if (!this.remaining) return 0;
    const { remaining, workers, pages, latency, delay } = this;
    const duration = Math.max(this.average, latency * pages, (pages - 1) * delay + latency);
    const slots = [];
    let used = 0;
    for (const job of this.active) {
      const age = Math.min(duration, Math.max(0, now - job.start));
      slots.push(duration - age);
      used += age;
    }
    // Assign outstanding work to the next available parallel search.
    while (slots.length < workers) slots.push(0);
    for (let i = this.active.size; i < remaining; i++) {
      const index = slots.indexOf(Math.min(...slots));
      slots[index] += duration;
    }
    // Only one upstream request can start in each global delay interval.
    const credit = used / Math.max(1, this.active.size);
    const paced =
      (remaining * pages - 1) * delay + latency - credit + Math.max(0, this.nextStart - now);
    return Math.ceil(Math.max(0, paced, ...slots));
  }
}

// A quick scan loads one page per date pair, then full lookups for the cheapest pairs.
export function searchSeconds(options, count) {
  const top = options.trip === "Round trip" ? Math.min(options.scan_top || 0, count) : 0;
  const pass = new SearchClock({ ...options, scan: !!top }, count).estimate(0);
  return top ? pass + new SearchClock(options, top).estimate(0) : pass;
}

export function etaLabel(seconds) {
  if (seconds <= 0) return "Finishing…";
  if (seconds < 5) return "Under 5s left";
  const mins = Math.ceil(seconds / 60);
  if (seconds >= 3600) return "≈ " + Math.floor(mins / 60) + "h " + (mins % 60) + "m left";
  if (seconds >= 600) return "≈ " + mins + "m left";
  const rounded = Math.ceil(seconds / 5) * 5;
  return (
    "≈ " +
    (rounded >= 60 ? Math.floor(rounded / 60) + "m " : "") +
    (rounded % 60 ? (rounded % 60) + "s " : "") +
    "left"
  );
}
