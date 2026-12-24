/** Switches between the two kinds of review. */
export function ReviewTabs({ current }: { current: "questions" | "duplicates" }) {
  return (
    <nav className="tabs" aria-label="Review">
      <a href="#/review" aria-current={current === "questions" ? "page" : undefined}>
        Questions
      </a>
      <a href="#/duplicates" aria-current={current === "duplicates" ? "page" : undefined}>
        Possible duplicates
      </a>
    </nav>
  );
}
