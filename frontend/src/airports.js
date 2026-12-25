export const clean = (s) =>
  s
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();

export function airportItems(catalog) {
  return Object.entries(catalog)
    .map(([code, { city, name, country, metro }]) => ({
      code,
      title: city,
      detail: name + ", " + country,
      country,
      key: code.toLowerCase(),
      city: clean(city),
      metro: clean(metro?.name ?? ""),
      metroCode: metro ? metro.code.toLowerCase() : "",
      groupKey: metro ? metro.code : country + ":" + city,
      groupName: metro?.name ?? city,
      words: clean([code, city, name, country, metro?.code, metro?.name].join(" ")).split(" "),
    }))
    .sort((a, b) => a.code.localeCompare(b.code));
}
