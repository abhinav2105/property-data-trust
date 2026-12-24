import type { HouseRecord } from "./api";
import { fieldName, sentenceCase } from "./words";

const ROWS = [
  "address", "list_price", "beds", "baths", "sqft", "zip", "city", "property_type", "status", "year_built",
  "lot_sqft", "arv_estimate", "repair_estimate", "rent_estimate_monthly", "days_listed",
  "listed_date", "id",
];

/** What each source sent, side by side and exactly as it arrived. */
export function Records({ records, field }: { records: HouseRecord[]; field?: string }) {
  const manyFiles = new Set(records.map((r) => r.import_id)).size > 1;
  const names = ROWS.filter((name) => records.some((r) => name in r.data));
  // The field in question goes first.
  names.sort((a, b) => Number(b === field) - Number(a === field));
  return (
    <div className="records" tabIndex={0} role="region" aria-label="Records side by side">
      <table>
        <thead>
          <tr>
            <th scope="col">As it arrived</th>
            {records.map((r) => (
              <th scope="col" key={r.id}>
                {r.source}
                <small>
                  Row {r.row_number}
                  {manyFiles && `, import ${r.import_id}`}
                </small>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {names.map((name) => (
            <tr key={name} className={name === field ? "in-question" : undefined}>
              <th scope="row">{name === "id" ? "Source ID" : sentenceCase(fieldName(name))}</th>
              {records.map((r) => (
                <td key={r.id}>{r.data[name]?.trim() || <span className="blank">blank</span>}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
