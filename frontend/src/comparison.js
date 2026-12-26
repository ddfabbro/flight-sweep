export const WINDOW_DAYS = 90;
export const ANY_PTO = 31;

// PTO efficiency runs from green (highest) through yellow and orange to red (lowest).
const accents = {
  light: [0x006b3b, 0x765700, 0x964305, 0xaa263e],
  lightBg: [0xdbf6e6, 0xfff4bd, 0xffe5cf, 0xffe4e9],
  dark: [0x63e6a5, 0xffe074, 0xffae67, 0xff939d],
  darkBg: [0x214939, 0x50472b, 0x543b2d, 0x582f3a],
};

function interpolate(stops, position) {
  const i = Math.min(2, Math.floor(position));
  const fraction = position - i;
  const channels = [16, 8, 0].map((shift) => {
    const from = (stops[i] >> shift) & 255;
    const to = (stops[i + 1] >> shift) & 255;
    return Math.round(from + (to - from) * fraction);
  });
  return `rgb(${channels.join(", ")})`;
}

export function ptoColors(rows) {
  const scores = [...new Set(rows.map((row) => row.efficiency))].sort((a, b) => b - a);
  const colors = new Map();
  for (const [index, score] of scores.entries()) {
    const position = (3 * index) / Math.max(1, scores.length - 1);
    colors.set(score, {
      light: interpolate(accents.light, position),
      lightBg: interpolate(accents.lightBg, position),
      dark: interpolate(accents.dark, position),
      darkBg: interpolate(accents.darkBg, position),
    });
  }
  return colors;
}

// Flights Google lists without a price go last. Two of them compare as NaN, which counts as a tie.
const cost = (row) => row.cost || Infinity;

// Equal prices rank by less PTO, then earlier dates.
export const byFare = (a, b) => cost(a) - cost(b) || a.leave - b.leave || a.d - b.d || a.r - b.r;

// At the same price, list a fare with a checked return before a quick scan estimate.
export const byPrice = (a, b) => cost(a) - cost(b) || !!a.estimate - !!b.estimate || byFare(a, b);

export function compareFlights(order) {
  return (a, b) => {
    const price = byPrice(a, b);
    if (order === "price") return price;
    if (order === "priceDesc") return !a.cost - !b.cost || b.cost - a.cost || price;
    if (order === "days") return a.days - b.days || price;
    if (order === "daysDesc") return b.days - a.days || price;
    if (order === "leave") return a.leave - b.leave || price;
    if (order === "leaveDesc") return b.leave - a.leave || price;
    if (a.efficiency === b.efficiency) return price;
    return order === "efficiency" ? b.efficiency - a.efficiency : a.efficiency - b.efficiency;
  };
}
