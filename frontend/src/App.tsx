import { useCallback, useEffect, useState } from "react";
import { listDuplicates, listQuestions } from "./api";
import { DuplicatesPage } from "./DuplicatesPage";
import { HousePage } from "./HousePage";
import { HousesPage } from "./HousesPage";
import { ImportPage } from "./ImportPage";
import { ImportsPage } from "./ImportsPage";
import { ReviewPage } from "./ReviewPage";

function useHash(): string {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const update = () => {
      setHash(window.location.hash);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return hash;
}

export function App() {
  const hash = useHash();
  const [open, setOpen] = useState<number | null>(null);
  const [, page = "", id] = hash.split("/");

  // The count in the menu is a convenience, so a failure here stays quiet.
  const refreshCount = useCallback(() => {
    Promise.all([listQuestions(), listDuplicates()]).then(
      ([questions, pairs]) => setOpen(questions.length + pairs.length),
      () => setOpen(null),
    );
  }, []);
  useEffect(refreshCount, [hash, refreshCount]);

  let content = <ImportsPage />;
  if (page === "imports" && id) {
    content = <ImportPage key={id} id={Number(id)} onAdded={refreshCount} />;
  } else if (page === "review") {
    content = <ReviewPage selectedId={id ? Number(id) : null} />;
  } else if (page === "duplicates") {
    content = <DuplicatesPage onDecided={refreshCount} />;
  } else if (page === "houses") {
    content = id ? <HousePage key={id} id={Number(id)} /> : <HousesPage />;
  }

  // A single house belongs to no menu item, so nothing is highlighted there.
  let current = "import";
  if (page === "review" || page === "duplicates") current = "review";
  else if (page === "houses") current = id ? "" : "houses";
  return (
    <>
      <header className="site">
        <div>
          <a className="name" href="#/">
            Property Data Trust
          </a>
          <nav aria-label="Main">
            <a href="#/" aria-current={current === "import" ? "page" : undefined}>
              Import
            </a>
            <a href="#/review" aria-current={current === "review" ? "page" : undefined}>
              Review{open ? <span className="badge">{open}</span> : null}
            </a>
            <a href="#/houses" aria-current={current === "houses" ? "page" : undefined}>
              Export
            </a>
          </nav>
        </div>
      </header>
      <main>{content}</main>
    </>
  );
}
