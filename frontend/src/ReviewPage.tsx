import { type FormEvent, useEffect, useState } from "react";
import { type House, type Question, answerQuestion, getHouse, listQuestions } from "./api";
import { AiOpinion } from "./AiOpinion";
import { Records } from "./Records";
import { ReviewTabs } from "./ReviewTabs";
import { useReviewer } from "./reviewer";
import { count, fieldName, fieldValue, problemName, sentenceCase } from "./words";

// A longer list slows the page down. Answering questions brings the next ones in.
const MAX_LISTED = 200;

export function ReviewPage({ selectedId }: { selectedId: number | null }) {
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [field, setField] = useState("");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [reviewer, setReviewer] = useReviewer();

  async function load() {
    try {
      const items = await listQuestions();
      setQuestions(items);
      setError("");
      return items;
    } catch (e) {
      setError((e as Error).message);
      return null;
    }
  }
  useEffect(() => {
    void load();
  }, []);

  if (!questions) {
    return (
      <>
        <Hero title="Review" text={error ? "" : "Loading the questions…"} />
        {error && <p role="alert" className="alert">{error}</p>}
      </>
    );
  }

  const blocked = new Set(questions.filter((q) => q.blocks_export).map((q) => q.property_id)).size;
  const houses = new Set(questions.map((q) => q.property_id)).size;
  const fields = [...new Set(questions.map((q) => q.field))];
  const shown = questions.filter((q) => !field || q.field === field);
  const selected = questions.find((q) => q.id === selectedId) ?? shown[0];

  function next(after: Question, items: Question[] = shown) {
    const place = shown.findIndex((q) => q.id === after.id);
    const following = [...shown.slice(place + 1), ...shown.slice(0, Math.max(place, 0))].find((q) =>
      items.some((item) => item.id === q.id),
    );
    window.location.hash = following ? `#/review/${following.id}` : "#/review";
  }

  async function answered(question: Question, message: string) {
    setSaved(message);
    const items = await load();
    if (items) next(question, items);
  }

  return (
    <>
      <Hero
        title={questions.length ? `${count(questions.length, "Question")} to Answer` : "All Caught Up"}
        text={
          questions.length
            ? `${questions.length === 1 ? "It's" : "They're"} about ${count(houses, "house")}${
                houses < questions.length ? ", because some houses have more than one decision to review" : ""
              }. ${
                blocked
                  ? `${blocked} of those ${houses} can't be exported until the price is settled, so they appear first.`
                  : "None of those are held back from the export."
              }`
            : "No house is waiting for a decision."
        }
      />
      <ReviewTabs current="questions" />
      <p role="status" className={saved ? "saved" : undefined}>
        {saved}
      </p>
      {error && <p role="alert" className="alert">{error}</p>}

      {selected ? (
        <div className={selectedId ? "review picked" : "review"}>
          <section className="queue" aria-label="Questions">
            <label>
              Show
              <select value={field} onChange={(event) => setField(event.target.value)}>
                <option value="">All questions ({questions.length})</option>
                {fields.map((name) => (
                  <option key={name} value={name}>
                    {sentenceCase(fieldName(name))} (
                    {questions.filter((q) => q.field === name).length})
                  </option>
                ))}
              </select>
            </label>
            <ul>
              {shown.slice(0, MAX_LISTED).map((q) => (
                <li key={q.id}>
                  <a
                    href={`#/review/${q.id}`}
                    aria-current={q.id === selected.id ? "true" : undefined}
                    className={q.blocks_export ? "blocks" : undefined}
                  >
                    <strong>{q.address}</strong>
                    <span>{problemName(q.problem)}</span>
                  </a>
                </li>
              ))}
            </ul>
            {shown.length > MAX_LISTED && <p className="note">Showing the first {MAX_LISTED}.</p>}
          </section>
          <Detail
            key={selected.id}
            question={selected}
            reviewer={reviewer}
            onRename={setReviewer}
            onAnswered={answered}
            onStale={() => void load()}
            onSkip={() => {
              setSaved("");
              next(selected);
            }}
          />
        </div>
      ) : (
        <div className="actions">
          <a className="button" href="#/houses">
            See and export the houses
          </a>
          <a className="button quiet" href="#/">
            Import a file
          </a>
        </div>
      )}
    </>
  );
}

function Hero({ title, text }: { title: string; text: string }) {
  return (
    <div className="hero">
      <div className="inner">
        <h1>{title}</h1>
        <p>{text}</p>
      </div>
    </div>
  );
}

type Option = { value: string; from: string; warnings: string[] };

/** One option per value, listing every source that gave it. */
function toOptions(question: Question): Option[] {
  const options = new Map<string, Option>();
  for (const c of question.candidates) {
    const from = c.source
      ? `${c.source}${c.listed_date ? `, listed ${c.listed_date}` : ""}`
      : (c.note ?? "");
    const known = options.get(c.value);
    if (known) known.from += `; ${from}`;
    else options.set(c.value, { value: c.value, from, warnings: [...(c.warnings ?? [])] });
  }
  const suggested = question.suggested_value;
  if (suggested && !options.has(suggested)) {
    options.set(suggested, { value: suggested, from: "Suggested", warnings: [] });
  }
  return [...options.values()];
}

const OTHER = "other";

function Detail(props: {
  question: Question;
  reviewer: string;
  onRename: (name: string) => void;
  onAnswered: (question: Question, message: string) => void;
  onStale: () => void;
  onSkip: () => void;
}) {
  const { question: q, reviewer } = props;
  const options = toOptions(q);
  const [house, setHouse] = useState<House | null>(null);
  // Only a strong suggestion is chosen in advance. A weak one needs a real choice.
  const [choice, setChoice] = useState(
    q.suggestion_strength === "strong" ? q.suggested_value! : options.length ? "" : OTHER,
  );
  const [typed, setTyped] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let current = true;
    getHouse(q.property_id).then(
      (found) => current && setHouse(found),
      () => current && setError("The original records couldn't be loaded. Refresh to try again."),
    );
    return () => {
      current = false;
    };
  }, [q.property_id]);

  const label = fieldName(q.field);
  const value = choice === OTHER ? typed.trim() : choice;
  const show = (v: string | null) => fieldValue(q.field, v);

  async function save(answer: string | null) {
    setError("");
    if (!reviewer.trim()) {
      setError("Add your name, so the history shows who decided.");
      return;
    }
    setSaving(true);
    try {
      const result = await answerQuestion(q.id, { value: answer, reviewer, note });
      const what =
        answer === null
          ? q.current_value === null
            ? `left the ${label} blank`
            : `kept the ${label} at ${show(result.value)}`
          : `set the ${label} to ${show(result.value)}`;
      props.onAnswered(q, `Saved. You ${what} for ${q.address}.`);
    } catch (e) {
      const message = (e as Error).message;
      setError(message);
      setSaving(false);
      if (message.includes("already answered")) props.onStale();
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (value) void save(value);
    else setError(options.length ? "Choose an option first." : `Enter the ${label} first.`);
  }

  const approving = value !== "" && value === q.suggested_value;
  return (
    <section className="detail" aria-label="Question">
      <a className="back" href="#/review">
        Back to all questions
      </a>
      <h2>
        {q.address}, {q.city}, {q.state}
      </h2>
      <p>
        {q.message}
        {q.current_value !== null && q.field !== "city" && ` It's ${show(q.current_value)} now.`}
      </p>

      {q.suggestion_strength !== "none" && q.field !== "city" && (
        <p className={`suggestion ${q.suggestion_strength}`}>
          <strong>
            {q.suggestion_strength === "strong"
              ? `We suggest ${show(q.suggested_value)}.`
              : `We lean toward ${show(q.suggested_value)}, but the evidence is weak.`}
          </strong>{" "}
          {q.suggestion_reason}
        </p>
      )}
      {q.suggestion_strength === "none" && options.length > 1 && (
        <p className="suggestion none">
          <strong>We can't suggest one.</strong> {q.suggestion_reason}
        </p>
      )}

      <AiOpinion question={q} />

      <form onSubmit={submit}>
        <fieldset disabled={saving}>
          <legend>What's the right {label}?</legend>
          {options.map((o) => (
            <label className="option" key={o.value}>
              <input
                type="radio"
                name="value"
                checked={choice === o.value}
                onChange={() => setChoice(o.value)}
              />
              <span>
                <strong>{show(o.value)}</strong>
                <small>{o.from}</small>
                {o.warnings.map((w) => (
                  <small className="caution" key={w}>
                    {w}
                  </small>
                ))}
              </span>
            </label>
          ))}
          {options.length > 0 && (
            <label className="option">
              <input
                type="radio"
                name="value"
                checked={choice === OTHER}
                onChange={() => setChoice(OTHER)}
              />
              <span>
                <strong>A different value</strong>
              </span>
            </label>
          )}
          {choice === OTHER && (
            <label className="field">
              {sentenceCase(label)}
              <input
                type={q.field === "listed_date" ? "date" : "text"}
                value={typed}
                maxLength={200}
                autoComplete="off"
                onChange={(event) => setTyped(event.target.value)}
              />
            </label>
          )}
          <div className="who">
            <label className="field">
              Your name
              <input
                value={reviewer}
                maxLength={100}
                autoComplete="name"
                onChange={(event) => props.onRename(event.target.value)}
              />
            </label>
            <label className="field">
              How do you know? (optional)
              <input
                value={note}
                maxLength={1000}
                placeholder="Called the agent"
                onChange={(event) => setNote(event.target.value)}
              />
            </label>
          </div>
          {error && <p role="alert" className="alert">{error}</p>}
          <div className="actions">
            <button className="button" type="submit">
              {approving ? `Approve ${show(value)}` : "Save this value"}
            </button>
            <button className="button quiet" type="button" onClick={() => void save(null)}>
              {q.current_value === null ? "Reject and leave blank" : "Reject and keep current"}
            </button>
            <button className="button plain" type="button" onClick={props.onSkip}>
              Skip for now
            </button>
          </div>
        </fieldset>
      </form>

      <section className="panel sources">
        <h3>What Each Record Says</h3>
        {house ? <Records records={house.records} field={q.field} /> : <p>Loading the records…</p>}
        <p>
          <a href={`#/houses/${q.property_id}`}>See this house's full history</a>
        </p>
      </section>
    </section>
  );
}
