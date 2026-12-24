import { type DragEvent, useEffect, useRef, useState } from "react";
import { type ImportSummary, listImports, uploadFile } from "./api";
import { count, percent, when } from "./words";

const STATE = { staged: "Waiting for you", committed: "Added", discarded: "Discarded" };

export function ImportsPage() {
  const [imports, setImports] = useState<ImportSummary[] | null>(null);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    listImports().then(setImports, (e: Error) => setError(e.message));
  }, []);

  async function upload(file: File | undefined) {
    if (!file || uploading) return;
    setUploading(true);
    setError("");
    try {
      const { id } = await uploadFile(file);
      window.location.hash = `#/imports/${id}`;
    } catch (e) {
      setError((e as Error).message);
      setUploading(false);
    } finally {
      // Lets someone fix the file and choose the same one again.
      if (input.current) input.current.value = "";
    }
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    void upload(event.dataTransfer.files[0]);
  }

  return (
    <>
      <div className="hero">
        <div className="inner">
          <h1>Property Data You Can Trust</h1>
          <p>
            Upload a messy file. We fix what the data can prove, ask you about the rest, and keep a
            record of every change.
          </p>
        </div>
      </div>

      <div
        className={dragging ? "dropzone dragging" : "dropzone"}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
      >
        <input
          ref={input}
          id="file"
          type="file"
          accept=".csv,text/csv"
          disabled={uploading}
          onChange={(event) => void upload(event.target.files?.[0])}
        />
        <label htmlFor="file" className="button">
          {uploading ? "Checking the file…" : "Choose a CSV file"}
        </label>
        <p>Or drop one here, up to 4 MB. You'll see a report before anything is saved.</p>
      </div>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}

      <h2>Past Imports</h2>
      {!imports && !error && <p>Loading…</p>}
      {imports?.length === 0 && <p>None yet. Your first file will be listed here.</p>}
      {!!imports?.length && (
        <table className="stack">
          <thead>
            <tr>
              <th scope="col">File</th>
              <th scope="col">Uploaded</th>
              <th scope="col" className="number">Contents</th>
              <th scope="col" className="number">Usable on arrival</th>
              <th scope="col">Status</th>
            </tr>
          </thead>
          <tbody>
            {imports.map((item) => (
              <tr key={item.id}>
                <th scope="row">
                  <a href={`#/imports/${item.id}`}>{item.filename}</a>
                </th>
                <td data-label="Uploaded">{when(item.created_at)}</td>
                <td data-label="Contents" className="number">
                  {count(item.rows, "row")}, {count(item.houses, "house")}
                </td>
                <td data-label="Usable on arrival" className="number">
                  {percent(item.usable_on_arrival)}
                </td>
                <td data-label="Status">{STATE[item.status]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
