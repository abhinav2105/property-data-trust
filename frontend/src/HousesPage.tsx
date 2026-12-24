import { useEffect, useState } from "react";
import { type HouseList, type Status, listHouses } from "./api";
import { House, Street } from "./Street";
import { count, fieldValue } from "./words";

const FILTERS: { status: Status | ""; label: string }[] = [
  { status: "", label: "All" },
  { status: "ready", label: "Ready" },
  { status: "warning", label: "Has a gap" },
  { status: "blocked", label: "Held back" },
];
const STATUS = { ready: "Ready", warning: "Has a gap", blocked: "Held back" };

export function HousesPage() {
  const [list, setList] = useState<HouseList | null>(null);
  const [status, setStatus] = useState<Status | "">("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    // Waits for a pause in typing, and ignores answers that arrive too late.
    const timer = setTimeout(
      () => {
        listHouses(status, search, page).then(
          (found) => {
            if (!current) return;
            setList(found);
            setError("");
          },
          (e: Error) => current && setError(e.message),
        );
      },
      search ? 250 : 0,
    );
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [status, search, page]);

  const alert = error && (
    <p role="alert" className="alert">
      {error}
    </p>
  );
  if (!list) return alert || <p className="loading">Loading the houses…</p>;

  const { counts } = list;
  const all = counts.ready + counts.warning + counts.blocked;
  const exported = counts.ready + counts.warning;
  if (!all) {
    return (
      <>
        <div className="hero">
          <div className="inner">
            <h1>No Houses Yet</h1>
            <p>Add a file, and the houses in it will be listed here.</p>
          </div>
        </div>
        <div className="actions">
          <a className="button" href="#/">
            Import a file
          </a>
        </div>
      </>
    );
  }

  const pages = Math.ceil(list.total / list.page_size);
  return (
    <>
      <div className="hero">
        <div className="inner">
          <h1>
            {exported.toLocaleString("en-US")} of {count(all, "House")} Can Be Exported
          </h1>
          <p>
            {Math.round((counts.ready / all) * 100)}% are complete, with nothing missing or in
            dispute.
          </p>
          <Street status={counts} />
        </div>
      </div>
      {alert}

      <section className="panel compared">
        <h2>Export Clean Data</h2>
        <p>
          The file has {count(exported, "house")}, combined from every file you've added (
          {list.files.toLocaleString("en-US")} so far).{" "}
          {counts.warning > 0 &&
            `${counts.warning.toLocaleString("en-US")} of them have a gap, named in the warnings column. `}
          {counts.blocked > 0 &&
            `${count(counts.blocked, "house")} ${counts.blocked === 1 ? "is" : "are"} left out until the price is settled.`}
        </p>
        <div className="actions">
          {exported > 0 && (
            <a className="button" href="/api/export.csv" download>
              Download CSV
            </a>
          )}
          {counts.warning > 0 && counts.ready > 0 && (
            <a className="button quiet" href="/api/export.csv?include_gaps=false" download>
              Only the {counts.ready.toLocaleString("en-US")} complete
            </a>
          )}
        </div>
      </section>

      <section className="panel sources">
        <h2>All Houses</h2>
        <div className="filters">
          <label className="field">
            Search by address, city or ZIP code
            <input
              type="search"
              value={search}
              maxLength={100}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
            />
          </label>
          <div role="group" aria-label="Filter by status">
            {FILTERS.map((f) => (
              <button
                key={f.status}
                className="filter"
                aria-pressed={status === f.status}
                onClick={() => {
                  setStatus(f.status);
                  setPage(1);
                }}
              >
                {f.label} {(f.status ? counts[f.status] : all).toLocaleString("en-US")}
              </button>
            ))}
          </div>
        </div>
        {list.houses.length === 0 ? (
          <p>No house matches. Try a different search or filter.</p>
        ) : (
          <table className="stack houses">
            <thead>
              <tr>
                <th scope="col">Address</th>
                <th scope="col">City</th>
                <th scope="col">ZIP code</th>
                <th scope="col" className="number">Price</th>
                <th scope="col" className="number">Beds</th>
                <th scope="col" className="number">Baths</th>
                <th scope="col" className="number">Sqft</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {list.houses.map((h) => (
                <tr key={h.id}>
                  <th scope="row">
                    <a href={`#/houses/${h.id}`}>{h.address}</a>
                  </th>
                  <td data-label="City">
                    {h.city}, {h.state}
                  </td>
                  <td data-label="ZIP code">{h.zip ?? <Blank />}</td>
                  <td data-label="Price" className="number">
                    {h.list_price ? fieldValue("list_price", h.list_price) : <Blank />}
                  </td>
                  <td data-label="Beds" className="number">{h.beds ?? <Blank />}</td>
                  <td data-label="Baths" className="number">{h.baths ?? <Blank />}</td>
                  <td data-label="Sqft" className="number">
                    {h.sqft?.toLocaleString("en-US") ?? <Blank />}
                  </td>
                  <td data-label="Status">
                    <span className="house-state">
                      <House status={h.export_status} />
                      {STATUS[h.export_status]}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {pages > 1 && (
          <nav className="pages" aria-label="Pages">
            <button className="button quiet" disabled={page === 1} onClick={() => setPage(page - 1)}>
              Previous
            </button>
            <span>
              Page {page} of {pages}
            </span>
            <button
              className="button quiet"
              disabled={page >= pages}
              onClick={() => setPage(page + 1)}
            >
              Next
            </button>
          </nav>
        )}
      </section>
    </>
  );
}

const Blank = () => <span className="blank">blank</span>;
