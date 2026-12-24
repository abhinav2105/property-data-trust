/** Plain-English names for the codes the API uses. */

const FIELDS: Record<string, string> = {
  list_price: "price",
  sqft: "square footage",
  sources: "sources",
  zip: "ZIP code",
  listed_date: "listing date",
  year_built: "year built",
  lot_sqft: "lot size",
  arv_estimate: "ARV estimate",
  repair_estimate: "repair estimate",
  rent_estimate_monthly: "rent estimate",
  days_listed: "days listed",
  property_type: "property type",
};

const PROBLEMS: Record<string, string> = {
  duplicate: "Duplicate record of the same house",
  text_format: "Messy spacing, capitals or street endings",
  number_format: "Numbers written with $ or units",
  date_format: "Mixed date formats",
  zip_format: "ZIP code longer than 5 digits",
  short_zip: "ZIP code cut short",
  city_misspelled: "City misspelled",
  city_unclear: "City may be misspelled",
  city_new: "City we haven't seen before",
  unclear_date: "Date could be read two ways",
  future_date: "Listing date in the future",
  date_mismatch: "Listing date and days listed don't fit together",
  address_unsure: "Two addresses, one house",
  lookalike: "Same details as a house at another address",
  rejected_row: "Row we couldn't use",
  match_by_address: "Matched by address",
  newer_import: "Newer file",
};

export const fieldName = (field: string) => FIELDS[field] ?? field.replace(/_/g, " ");

export function problemName(problem: string): string {
  if (PROBLEMS[problem]) return PROBLEMS[problem];
  const [kind, ...rest] = problem.split("_");
  const field = fieldName(rest.join("_"));
  if (kind === "missing") return `Missing ${field}`;
  if (kind === "invalid") return `Impossible ${field}`;
  if (kind === "conflict") return `Sources disagree on ${field}`;
  if (kind === "new") return `New information about ${fieldName(rest.slice(1).join("_"))}`;
  return problem.replace(/_/g, " ");
}

export const count = (n: number, one: string, many = `${one}s`) =>
  `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;

export const percent = (share: number) => `${(share * 100).toFixed(1)}%`;

export const when = (iso: string) =>
  new Date(iso).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });

export function fieldValue(field: string, value: string | null): string {
  if (value === null) return "blank";
  const isMoney = field === "list_price" || field.endsWith("estimate") || field.startsWith("rent");
  if (isMoney) return `$${Number(value).toLocaleString("en-US")}`;
  return field === "sqft" || field === "lot_sqft"
    ? `${Number(value).toLocaleString("en-US")} sqft`
    : value;
}

export const sentenceCase = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);
