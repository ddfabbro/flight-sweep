// The price slider ends at 500,000 yen for economy and twice that for other cabins.
const ECONOMY_YEN = 500000;
// Rough units per US dollar. They only size the slider for other currencies and never
// convert a fare.
const units = {
  AED: 3.67,
  ALL: 83,
  AMD: 385,
  ARS: 1450,
  AUD: 1.5,
  AWG: 1.79,
  AZN: 1.7,
  BAM: 1.7,
  BGN: 1.7,
  BHD: 0.377,
  BMD: 1,
  BRL: 5.5,
  BSD: 1,
  BYN: 3.2,
  CAD: 1.39,
  CHF: 0.8,
  CLP: 940,
  CNY: 7.1,
  COP: 4000,
  CRC: 505,
  CUP: 25,
  CZK: 21,
  DKK: 6.4,
  DOP: 62,
  DZD: 130,
  EGP: 48,
  EUR: 0.86,
  GBP: 0.75,
  GEL: 2.7,
  HKD: 7.8,
  HUF: 335,
  IDR: 16600,
  ILS: 3.3,
  INR: 88,
  IRR: 42000,
  ISK: 125,
  JMD: 160,
  JOD: 0.71,
  JPY: 155,
  KRW: 1430,
  KWD: 0.306,
  KZT: 530,
  LBP: 89500,
  MAD: 9.2,
  MDL: 17,
  MKD: 53,
  MXN: 18.5,
  MYR: 4.2,
  NOK: 10,
  NZD: 1.74,
  OMR: 0.385,
  PAB: 1,
  PEN: 3.5,
  PHP: 58,
  PKR: 281,
  PLN: 3.65,
  QAR: 3.64,
  RON: 4.4,
  RSD: 101,
  RUB: 80,
  SAR: 3.75,
  SEK: 9.5,
  SGD: 1.3,
  THB: 32.5,
  TRY: 42,
  TWD: 31,
  UAH: 42,
  USD: 1,
  VND: 26300,
  XPF: 103,
  ZAR: 17.3,
};

// The slider's last position means any price, which is stored as 0.
export function priceRange(currency, cabin) {
  const top = (ECONOMY_YEN * (units[currency] ?? 1)) / units.JPY;
  // Two significant digits give round ends such as 500,000 yen or 3,200 dollars.
  const digit = 10 ** (Math.floor(Math.log10(top)) - 1);
  const economy = Math.round(top / digit) * digit;
  // Between 40 and 100 round steps, shared by every cabin so a chosen price stays on a step.
  const step = [0.1, 0.2, 0.5, 1].map((n) => n * digit).find((n) => economy / n <= 100);
  return { min: step, max: cabin === "Economy" ? economy : economy * 2, step };
}

// Move a price onto the slider. Rounding up never hides a fare the saved limit allowed.
export function fitPrice(price, { max, step }) {
  const fitted = Math.ceil(price / step) * step;
  return fitted < max ? fitted : 0;
}
