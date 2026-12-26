import { date, dow, range } from "./plan.js";

const locale = new Intl.Locale(Intl.DateTimeFormat().resolvedOptions().locale);
export const region = locale.region || locale.maximize().region || "";
const info = locale.getWeekInfo?.() ?? locale.weekInfo;
const firstDay = (info?.firstDay ?? 7) % 7;
export const defaultWeekend = (info?.weekend ?? [6, 7]).map((v) => v % 7);
export const calendarStart = (month) => month - ((dow(month) - firstDay + 7) % 7);

// Building an Intl formatter costs far more than using one, and result tables format every row.
const formats = new Map();
function formatter(Type, options) {
  const key = Type.name + JSON.stringify(options);
  if (!formats.has(key)) formats.set(key, new Type(undefined, options));
  return formats.get(key);
}

export const formatDay = (n, options = { month: "short", day: "numeric", year: "numeric" }) =>
  formatter(Intl.DateTimeFormat, { ...options, calendar: "gregory", timeZone: "UTC" }).format(
    date(n),
  );

// Store weekdays as Sunday = 0 regardless of the display order.
export const weekdays = range(7).map((i) => {
  const day = (firstDay + i) % 7;
  const label = formatDay(day - dow(0), { weekday: "short" });
  return { day, label };
});

export const decimal = (value, digits) =>
  formatter(Intl.NumberFormat, {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);

// Large prices in a narrow button, such as ¥195K.
export const brief = (value, currency) =>
  value < 10000
    ? money(value, currency)
    : formatter(Intl.NumberFormat, {
        style: "currency",
        currency,
        notation: "compact",
        minimumFractionDigits: 0,
        maximumFractionDigits: 2,
      }).format(value);

export const money = (value, currency) =>
  formatter(Intl.NumberFormat, {
    style: "currency",
    currency,
    minimumFractionDigits: 0,
  }).format(value);
