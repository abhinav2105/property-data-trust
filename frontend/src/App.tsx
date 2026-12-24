import { useEffect, useState } from "react";
import { ImportPage } from "./ImportPage";
import { ImportsPage } from "./ImportsPage";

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
  const importId = useHash().match(/^#\/imports\/(\d+)$/)?.[1];
  return (
    <>
      <header className="site">
        <a href="#/">Property Data Trust</a>
      </header>
      <main>
        {importId ? <ImportPage key={importId} id={Number(importId)} /> : <ImportsPage />}
      </main>
    </>
  );
}
