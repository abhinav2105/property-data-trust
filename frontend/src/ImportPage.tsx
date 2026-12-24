import { useEffect, useState } from "react";
import { type ImportReport, commitImport, discardImport, getImport } from "./api";
import { Street } from "./Street";
import { count, fieldName, fieldValue, percent, problemName, when } from "./words";

export function ImportPage({ id, onAdded }: { id: number; onAdded: () => void }) {
  const [item, setItem] = useState<ImportReport | null>(null);
  const [error, setError] = useState("");
  const [working, setWorking] = useState<"" | "commit" | "discard">("");

  useEffect(() => {
    getImport(id).then(setItem, (e: Error) => setError(e.message));
  }, [id]);

  async function finish(action: "commit" | "discard") {
    setWorking(action);
    setError("");
    try {
      setItem(await (action === "commit" ? commitImport(id) : discardImport(id)));
      if (action === "commit") onAdded();
      window.scrollTo(0, 0);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setWorking("");
    }
  }

  const alert = error && (
    <p role="alert" className="alert">
      {error}
    </p>
  );
  if (!item) return alert || <p>Loading the report…</p>;

  const { report } = item;
  return (
    <>
      <div className="hero">
        <div className="inner">
          <a href="#/">All imports</a>
          <h1>
            {count(report.rows, "Record")}, {count(report.houses, "Real House")}
          </h1>
          <p>
            {item.filename}, uploaded {when(item.created_at)}
          </p>
          <Street status={report.status} />
        </div>
      </div>

      <Decision item={item} working={working} onFinish={finish} />
      {alert}

      <section className="panel found">
        <h2>What We Found</h2>
        <Problems report={report} />
      </section>

      <section className="panel compared">
        <h2>Before and After</h2>
        <BeforeAfter report={report} />
      </section>

      <section className="panel sources">
        <h2>Quality by Source</h2>
        <Sources report={report} />
      </section>
    </>
  );
}

function Decision(props: {
  item: ImportReport;
  working: string;
  onFinish: (action: "commit" | "discard") => void;
}) {
  const { item, working, onFinish } = props;
  if (item.status === "discarded") {
    return (
      <section className="decision">
        <h2>You Discarded This File</h2>
        <p>None of it was added to your trusted data. This report is kept for the record.</p>
      </section>
    );
  }
  if (item.status === "committed") {
    const result = item.result!;
    return (
      <section className="decision">
        <h2>Added to Your Trusted Data</h2>
        <p>
          {count(result.new_houses, "new house")}, {count(result.changed_values, "updated value")}{" "}
          and {count(result.questions, "question")} for a person to answer.
        </p>
        {result.questions > 0 && (
          <div className="actions">
            <a className="button" href="#/review">
              Go to the review queue
            </a>
          </div>
        )}
      </section>
    );
  }

  const preview = item.preview!;
  return (
    <section className="decision">
      <h2>Nothing Is Added Yet</h2>
      {item.same_file_as && (
        <p>
          <strong>You've already added this exact file.</strong> Adding it again is safe and won't
          create duplicates.
        </p>
      )}
      <p>If you add this file to your trusted data:</p>
      <ul>
        <li>{count(preview.new_houses, "new house")} will be created</li>
        <li>
          {count(preview.changed_values, "trusted value")} will be updated
          {preview.changed_values > 0 && `, across ${count(preview.updated_houses, "house")}`}
        </li>
        <li>{count(preview.questions, "question")} will need a person</li>
      </ul>
      {preview.value_changes.length > 0 && (
        <details>
          <summary>See the values that will change</summary>
          <table className="stack">
            <thead>
              <tr>
                <th scope="col">House</th>
                <th scope="col">Value</th>
                <th scope="col">Now</th>
                <th scope="col">Will be</th>
                <th scope="col">Why</th>
              </tr>
            </thead>
            <tbody>
              {preview.value_changes.map((change) => (
                <tr key={`${change.address}${change.city}${change.field}`}>
                  <th scope="row">
                    {change.address}, {change.city}
                  </th>
                  <td data-label="Value">{fieldName(change.field)}</td>
                  <td data-label="Now">{fieldValue(change.field, change.old)}</td>
                  <td data-label="Will be">{fieldValue(change.field, change.new)}</td>
                  <td data-label="Why">{change.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {preview.changed_values > preview.value_changes.length && (
            <p>Showing the first {preview.value_changes.length}.</p>
          )}
        </details>
      )}
      <div className="actions">
        <button className="button" disabled={!!working} onClick={() => onFinish("commit")}>
          {working === "commit" ? "Adding…" : "Add to trusted data"}
        </button>
        <button className="button quiet" disabled={!!working} onClick={() => onFinish("discard")}>
          {working === "discard" ? "Discarding…" : "Discard this file"}
        </button>
      </div>
    </section>
  );
}

const ACTIONS = [
  { action: "rejected", title: "Rejected", note: "We couldn't tell which house these rows describe." },
  { action: "flagged", title: "Needs a Person", note: "The data can't prove the answer." },
  { action: "fixed", title: "Fixed for You", note: "The data proved the answer." },
  { action: "noted", title: "Worth Knowing", note: "Unusual, but nothing was changed." },
] as const;

function Problems({ report }: { report: ImportReport["report"] }) {
  if (!report.problems.length) return <p>No problems. Every row was usable as it arrived.</p>;
  return (
    <div className="findings">
      {ACTIONS.map(({ action, title, note }) => {
        const found = report.problems
          .filter((p) => p[action] > 0)
          .sort((a, b) => b[action] - a[action]);
        if (!found.length) return null;
        return (
          <section key={action} className={action}>
            <h3>{title}</h3>
            <p>{note}</p>
            <dl>
              {found.map((p) => (
                <div key={p.problem}>
                  <dt>{problemName(p.problem)}</dt>
                  <dd>{p[action].toLocaleString("en-US")}</dd>
                </div>
              ))}
            </dl>
          </section>
        );
      })}
    </div>
  );
}

function BeforeAfter({ report }: { report: ImportReport["report"] }) {
  const { city_spellings, badly_formatted, gaps } = report.before_after;
  const lines: [string, number, number][] = [
    ["Records, once copies of the same house are merged", report.rows, report.houses],
    ["Ways city names are written", ...city_spellings],
    ["Records with messy formatting", ...badly_formatted],
    ["Missing or impossible key values", ...gaps],
  ];
  return (
    <>
      <table className="compare">
        <thead>
          <tr>
            <th scope="col">Count</th>
            <th scope="col" className="number">Before</th>
            <th scope="col" className="number">After</th>
          </tr>
        </thead>
        <tbody>
          {lines.map(([label, before, after]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td className="number">{before.toLocaleString("en-US")}</td>
              <td className="number">{after.toLocaleString("en-US")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="note">
        Key values are price, beds, baths, square footage and ZIP code. We leave a gap rather than
        guess.
      </p>
    </>
  );
}

function Sources({ report }: { report: ImportReport["report"] }) {
  function trend(score: number, previous: number | null) {
    if (previous === null) return "First import";
    const points = Math.round((score - previous) * 1000) / 10;
    if (points === 0) return "No change";
    return points > 0 ? `Up ${points} points` : `Down ${-points} points`;
  }
  return (
    <>
      <table className="stack">
        <thead>
          <tr>
            <th scope="col">Source</th>
            <th scope="col" className="number">Records</th>
            <th scope="col">Usable on arrival</th>
            <th scope="col">Since its last import</th>
          </tr>
        </thead>
        <tbody>
          {report.sources.map((s) => (
            <tr key={s.source}>
              <th scope="row">{s.source}</th>
              <td data-label="Records" className="number">{s.rows}</td>
              <td data-label="Usable on arrival">
                <span className="score">
                  <span className="track" aria-hidden="true">
                    <span style={{ width: percent(s.score) }} />
                  </span>
                  {percent(s.score)}
                </span>
              </td>
              <td data-label="Since its last import">{trend(s.score, s.previous_score)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="note">
        The share of key values that arrived present and believable, before we fixed anything.
      </p>
    </>
  );
}
