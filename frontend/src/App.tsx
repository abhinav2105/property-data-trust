import { useEffect, useState } from "react";

type Checks = { total: number; latest: { id: number; created_at: string }[] };

async function request<T>(method: "GET" | "POST"): Promise<T> {
  const response = await fetch("/api/checks", { method });
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return response.json();
}

// Step 1 only: proves that data survives a redeploy. Replaced by the real app.
export function App() {
  const [checks, setChecks] = useState<Checks | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function load() {
    try {
      setChecks(await request<Checks>("GET"));
      setError("");
    } catch (e) {
      setError(`Couldn't load the saved rows. ${(e as Error).message}`);
    }
  }

  async function save() {
    setSaving(true);
    try {
      await request("POST");
      await load();
    } catch (e) {
      setError(`Couldn't save the row. ${(e as Error).message}`);
    } finally {
      setSaving(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  return (
    <main>
      <h1>Property Data Trust</h1>
      <p>Deployment check: save a row, redeploy, then confirm it's still here.</p>
      <button onClick={save} disabled={saving}>
        {saving ? "Saving…" : "Save a row"}
      </button>
      {error && <p role="alert">{error}</p>}
      {!checks && !error && <p>Loading…</p>}
      {checks && (
        <>
          <h2>{checks.total} saved</h2>
          <ul>
            {checks.latest.map((row) => (
              <li key={row.id}>
                Row {row.id}, {new Date(row.created_at).toLocaleString()}
              </li>
            ))}
          </ul>
        </>
      )}
    </main>
  );
}
