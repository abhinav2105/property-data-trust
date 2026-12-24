import { useState } from "react";
import { type Opinion, type Question, askOpinion } from "./api";
import { fieldName, fieldValue } from "./words";

/** Asks the AI only when someone wants it. It never fills in the answer. */
export function AiOpinion({ question: q }: { question: Question }) {
  const [opinion, setOpinion] = useState<Opinion | null>(null);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");

  async function ask() {
    setAsking(true);
    setError("");
    try {
      setOpinion(await askOpinion(q.id));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setAsking(false);
    }
  }

  if (!opinion) {
    return (
      <div className="ai">
        <button className="button quiet" type="button" disabled={asking} onClick={() => void ask()}>
          {asking ? "Reading the records…" : "Ask AI for a second opinion"}
        </button>
        {error && (
          <p role="alert" className="alert">
            {error}
          </p>
        )}
      </div>
    );
  }

  const undecided = opinion.choice === "not_enough_evidence";
  let compared = "";
  if (q.suggested_value && !undecided && q.field !== "city") {
    compared =
      opinion.choice === q.suggested_value
        ? " It agrees with our rule, without being told what the rule said."
        : " It disagrees with our rule, so look closely.";
  }
  return (
    <div className="ai answered" role="status">
      <h3>AI Second Opinion</h3>
      <p>
        <strong>
          {undecided
            ? `There isn't enough evidence to pick a ${fieldName(q.field)}.`
            : `${fieldValue(q.field, opinion.choice)}, with ${opinion.confidence} confidence.`}
        </strong>
        {compared}
      </p>
      <ul>
        {opinion.reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
      <p>
        <strong>To be sure:</strong> {opinion.next_step}
      </p>
      <small>From {opinion.model}. AI can be wrong, so the decision is yours.</small>
    </div>
  );
}
