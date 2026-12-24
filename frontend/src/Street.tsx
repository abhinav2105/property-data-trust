import type { Status } from "./api";

const MAX_HOUSES = 600;
const GROUPS: { status: Status; label: string }[] = [
  { status: "ready", label: "Ready to use" },
  { status: "warning", label: "Usable, with a gap to fill" },
  { status: "blocked", label: "Held back until the price is settled" },
];

// Three house shapes, so a street doesn't look stamped out. Shape has no meaning.
const SHAPES = [
  { roof: "M1 17 16 4 31 17Z", walls: "M4 17H28V36H4Z", chimney: "M22 5h4v8h-4Z" },
  { roof: "M2 13 16 1 30 13Z", walls: "M6 13H26V36H6Z", chimney: "" },
  { roof: "M1 19 7 9H25L31 19Z", walls: "M4 19H28V36H4Z", chimney: "M8 5h4v6H8Z" },
];

/**
 * Lit windows: ready. One dark window: something is missing. Boarded up: blocked.
 * The windows repeat what the color says, so color is never the only clue.
 */
export function House({ status, shape = 0 }: { status: Status; shape?: number }) {
  const { roof, walls, chimney } = SHAPES[shape];
  return (
    <svg className={`house ${status}`} viewBox="0 0 32 36">
      {chimney && <path className="roof" d={chimney} />}
      <path className="walls" d={walls} />
      <path className="roof" d={roof} />
      {status === "blocked" ? (
        <path className="boards" d="M8 22l16 9M24 22 8 31" />
      ) : (
        <>
          <path className="lit" d="M8 22h6v6H8Z" />
          <path className={status === "ready" ? "lit" : "dark"} d="M18 22h6v6h-6Z" />
        </>
      )}
    </svg>
  );
}

/** One little house for every house in the file, grouped by what it needs. */
export function Street({ status }: { status: Record<Status, number> }) {
  const total = status.ready + status.warning + status.blocked;
  return (
    <section aria-label="Houses by status">
      <ul className="legend">
        {GROUPS.map(({ status: name, label }) => (
          <li key={name}>
            <span aria-hidden="true">
              <House status={name} />
            </span>
            <strong>{status[name].toLocaleString("en-US")}</strong>
            <span>{label}</span>
          </li>
        ))}
      </ul>
      {total > 0 && total <= MAX_HOUSES && (
        <div className="street" aria-hidden="true">
          {GROUPS.flatMap(({ status: name }) =>
            Array.from({ length: status[name] }, (_, i) => (
              <House key={`${name}${i}`} status={name} shape={(i * 7 + (i >> 2)) % 3} />
            )),
          )}
        </div>
      )}
    </section>
  );
}
