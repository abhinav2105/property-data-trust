import { useCallback, useEffect, useState } from "react";
import { type House as HouseData, getHouse, reopenQuestion } from "./api";
import { Records } from "./Records";
import { House as HouseIcon } from "./Street";
import { count, fieldName, fieldValue, problemName, sentenceCase, when } from "./words";

const STATUS = {
  ready: "Ready to use",
  warning: "Usable, with a gap to fill",
  blocked: "Held back until the price is settled",
};
const SHOWN = [
  "address", "city",
  "list_price", "beds", "baths", "sqft", "zip", "property_type", "status", "year_built",
  "lot_sqft", "arv_estimate", "repair_estimate", "rent_estimate_monthly", "listed_date",
  "days_listed",
];

export function HousePage({ id }: { id: number }) {
  const [house, setHouse] = useState<HouseData | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    getHouse(id).then(setHouse, (e: Error) => setError(e.message));
  }, [id]);
  useEffect(load, [load]);

  async function reopen(questionId: number) {
    try {
      const { id: opened } = await reopenQuestion(questionId);
      window.location.hash = `#/review/${opened}`;
    } catch (e) {
      setError((e as Error).message);
      load();
    }
  }

  const alert = error && (
    <p role="alert" className="alert">
      {error}
    </p>
  );
  if (!house) return alert || <p className="loading">Loading the house…</p>;

  const { values } = house;
  const open = new Map(house.questions.filter((q) => q.status === "open").map((q) => [q.field, q]));
  const decided = new Map<string, HouseData["questions"][number]>();
  for (const q of house.questions) {
    if (q.status !== "open" && !decided.has(q.field)) decided.set(q.field, q);
  }

  return (
    <>
      <div className="hero">
        <div className="inner">
          <a href="#/houses">All houses</a>
          <h1>{values.address}</h1>
          <p>
            {values.city}, {values.state} {values.zip}
          </p>
          <p className="house-status">
            <span aria-hidden="true">
              <HouseIcon status={house.export_status} />
            </span>
            {STATUS[house.export_status]}
          </p>
        </div>
      </div>
      {alert}

      <section className="panel compared">
        <h2>Trusted Values</h2>
        <dl className="values">
          {SHOWN.map((name) => {
            const question = open.get(name);
            const decision = decided.get(name);
            return (
              <div key={name}>
                <dt>{sentenceCase(fieldName(name))}</dt>
                <dd>
                  <strong className={values[name] === null ? "blank" : undefined}>
                    {fieldValue(name, values[name])}
                  </strong>
                  {question && <a href={`#/review/${question.id}`}>Answer this question</a>}
                  {!question && decision && (
                    <small>
                      Decided by {decision.decided_by}.{" "}
                      <button className="link" onClick={() => void reopen(decision.id)}>
                        Decide again
                      </button>
                    </small>
                  )}
                </dd>
              </div>
            );
          })}
        </dl>
      </section>

      <section className="panel sources">
        <h2>What Each Record Says</h2>
        <Records records={house.records} />
      </section>

      <section className="panel found">
        <h2>History</h2>
        <p>{count(house.history.length, "entry", "entries")}, newest first. Nothing here can be edited.</p>
        <ol className="history">
          {house.history.map((h) => (
            <li key={h.id} className={h.actor_type}>
              <h3>
                {h.field === "record" ? "House record" : sentenceCase(fieldName(h.field))}
                {h.field !== "record" && (
                  <span>
                    {" "}
                    {h.old_value ?? "blank"} <span aria-label="changed to">→</span>{" "}
                    {h.new_value ?? "blank"}
                  </span>
                )}
              </h3>
              <p>{h.reason}</p>
              <small>
                {h.actor_type === "person" ? h.actor : `Rule: ${problemName(h.actor)}`},{" "}
                {when(h.created_at)}
              </small>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}
