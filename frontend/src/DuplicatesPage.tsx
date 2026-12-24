import { useEffect, useState } from "react";
import {
  type DuplicatePair, type PairChoice, askAboutDuplicates, decideDuplicate, listDuplicates,
} from "./api";
import { ReviewTabs } from "./ReviewTabs";
import { useReviewer } from "./reviewer";
import { count, fieldName, fieldValue, sentenceCase } from "./words";

const ROWS = [
  "city", "zip", "property_type", "beds", "baths", "sqft", "year_built", "lot_sqft", "list_price",
  "arv_estimate", "sources",
];
const VERDICT = {
  same_house: "Probably the same house",
  different_houses: "Probably different houses",
  unsure: "Can't tell",
};

export function DuplicatesPage({ onDecided }: { onDecided: () => void }) {
  const [pairs, setPairs] = useState<DuplicatePair[] | null>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [asking, setAsking] = useState(false);
  const [reviewer, setReviewer] = useReviewer();

  useEffect(() => {
    listDuplicates().then(setPairs, (e: Error) => setError(e.message));
  }, []);

  async function ask() {
    setAsking(true);
    setError("");
    try {
      setPairs(await askAboutDuplicates());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAsking(false);
    }
  }

  async function decide(pair: DuplicatePair, choice: PairChoice) {
    await decideDuplicate(pair.id, choice, reviewer);
    const [a, b] = [pair.first.address, pair.second.address];
    setPairs(await listDuplicates());
    setSaved(
      choice === "separate"
        ? `Saved. ${a} and ${b} stay separate.`
        : `Saved. ${a} and ${b} are now one house.${
            choice === "unsure" ? " Questions now asks which address is right." : ""
          }`,
    );
    onDecided();
    window.scrollTo(0, 0);
  }

  const waiting = pairs?.filter((p) => !p.ai_verdict).length ?? 0;
  return (
    <>
      <div className="hero">
        <div className="inner">
          <h1>
            {pairs?.length ? count(pairs.length, "Possible Duplicate") : "Possible Duplicates"}
          </h1>
          <p>
            {pairs?.length
              ? "These addresses are close but not equal, so we didn't merge them. Nothing is joined until you say so."
              : pairs
                ? "No two addresses look like the same house written differently."
                : "Loading…"}
          </p>
        </div>
      </div>
      <ReviewTabs current="duplicates" />
      <p role="status" className={saved ? "saved" : undefined}>
        {saved}
      </p>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}

      {!!pairs?.length && (
        <>
          <div className="pair-tools">
            <label className="field">
              Your name
              <input
                value={reviewer}
                maxLength={100}
                autoComplete="name"
                onChange={(event) => setReviewer(event.target.value)}
              />
            </label>
            {waiting > 0 && (
              <button className="button" disabled={asking} onClick={() => void ask()}>
                {asking ? "Comparing the houses…" : `Ask AI about ${count(waiting, "pair")}`}
              </button>
            )}
          </div>
          {pairs.map((pair) => (
            <Pair key={pair.id} pair={pair} hasName={!!reviewer.trim()} onDecide={decide} />
          ))}
        </>
      )}
    </>
  );
}

function Pair(props: {
  pair: DuplicatePair;
  hasName: boolean;
  onDecide: (pair: DuplicatePair, choice: PairChoice) => Promise<void>;
}) {
  const { pair, hasName } = props;
  const { first, second } = pair;
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function decide(choice: PairChoice) {
    if (!hasName) {
      setError("Add your name at the top first, so the history shows who decided.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      await props.onDecide(pair, choice);
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }

  const show = (name: string, value: string | null) =>
    value === null ? <span className="blank">blank</span> : fieldValue(name, value);
  return (
    <section className="panel sources pair">
      <h2>
        {first.address} and {second.address}
      </h2>
      <p>{pair.why}</p>
      {pair.ai_verdict && (
        <p className={`verdict ${pair.ai_verdict}`}>
          <strong>
            AI: {VERDICT[pair.ai_verdict]}, {pair.ai_confidence} confidence.
          </strong>{" "}
          {pair.ai_reason}
        </p>
      )}
      <div className="records" tabIndex={0} role="region" aria-label="The two houses side by side">
        <table>
          <thead>
            <tr>
              <th scope="col">Compared</th>
              <th scope="col">
                <a href={`#/houses/${pair.first_id}`}>{first.address}</a>
              </th>
              <th scope="col">
                <a href={`#/houses/${pair.second_id}`}>{second.address}</a>
              </th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map((name) => {
              const [a, b] = [first[name] ?? null, second[name] ?? null];
              // A blank isn't a disagreement, and sources are expected to differ.
              const differs = name !== "sources" && a !== null && b !== null && a !== b;
              return (
                <tr key={name} className={differs ? "in-question" : undefined}>
                  <th scope="row">
                    {sentenceCase(fieldName(name))}
                    {differs && <span className="hidden"> (different)</span>}
                  </th>
                  <td>{show(name, a)}</td>
                  <td>{show(name, b)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
      <div className="actions">
        <button className="button" disabled={saving} onClick={() => void decide(pair.first_id)}>
          Same house: {first.address}
        </button>
        <button className="button" disabled={saving} onClick={() => void decide(pair.second_id)}>
          Same house: {second.address}
        </button>
        <button className="button" disabled={saving} onClick={() => void decide("unsure")}>
          Same house, not sure which address
        </button>
        <button className="button quiet" disabled={saving} onClick={() => void decide("separate")}>
          Different houses
        </button>
      </div>
      <p className="note">
        If it's the same house, choose the address that's written correctly. Joining can't be undone
        here, but the address can be changed later if you're not sure.
      </p>
    </section>
  );
}
