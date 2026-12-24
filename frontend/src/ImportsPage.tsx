import { type DragEvent, useEffect, useRef, useState } from "react";
import { type ImportSummary, type Status, listImports, uploadFile } from "./api";
import { House } from "./Street";
import { count, percent, when } from "./words";

const STATE = { staged: "Waiting for you", committed: "Added", discarded: "Discarded" };
const SAMPLES = [
  { file: "sample-messy-properties.csv", label: "Try the sample file" },
  { file: "sample-similar-addresses.csv", label: "Try one with address typos" },
];
const SKYLINE: Status[] = ["ready", "warning", "ready", "blocked", "ready"];

const STEPS = [
  {
    title: "Check",
    text: "We tidy formats, match duplicate records and catch values that can't be right.",
  },
  {
    title: "Preview",
    text: "You see what was fixed and what would change before it touches your trusted data.",
  },
  {
    title: "Decide",
    text: "You answer what the data can't prove. Every change keeps its reason.",
  },
];

export function ImportsPage() {
  const [imports, setImports] = useState<ImportSummary[] | null>(null);
  const [error, setError] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    listImports().then(setImports, (e: Error) => setError(e.message));
  }, []);

  async function upload(getFile: () => File | Promise<File>) {
    if (uploading) return;
    setUploading(true);
    setError("");
    try {
      const { id } = await uploadFile(await getFile());
      window.location.hash = `#/imports/${id}`;
    } catch (e) {
      setError((e as Error).message);
      setUploading(false);
    } finally {
      // Lets someone fix the file and choose the same one again.
      if (input.current) input.current.value = "";
    }
  }

  function choose(file: File | undefined) {
    if (file) void upload(() => file);
  }

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    choose(event.dataTransfer.files[0]);
  }

  async function sampleFile(name: string) {
    const response = await fetch(`/${name}`);
    if (!response.ok) throw new Error("Couldn't load the sample file. Try again.");
    return new File([await response.blob()], name, { type: "text/csv" });
  }

  return (
    <>
      <div className="hero home">
        <div className="inner">
          <div>
            <h1>Property Data You Can Trust</h1>
            <p>
              Upload a messy file. We fix what the data can prove, ask you about the rest, and keep
              a record of every change.
            </p>
          </div>
          <div className="skyline" aria-hidden="true">
            {SKYLINE.map((status, i) => (
              <House key={i} status={status} shape={i % 3} />
            ))}
          </div>
        </div>
      </div>

      <section
        className={dragging ? "dropzone dragging" : "dropzone"}
        aria-label="Upload a file"
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
      >
        <svg className="file-icon" viewBox="0 0 48 56" aria-hidden="true">
          <path className="sheet" d="M4 2h27l13 13v39H4Z" />
          <path className="fold" d="M31 2v13h13Z" />
          <path className="arrow" d="M24 44V25m-8 8 8-8 8 8" />
        </svg>
        <div>
          <h2>{uploading ? "Checking Your File…" : "Drop a CSV File Here"}</h2>
          <p>Up to 4 MB. You'll see a full report before anything is added.</p>
          <div className="actions">
            <input
              ref={input}
              id="file"
              type="file"
              accept=".csv,text/csv"
              disabled={uploading}
              onChange={(event) => choose(event.target.files?.[0])}
            />
            <label htmlFor="file" className="button">
              Choose a file
            </label>
            {SAMPLES.map(({ file, label }) => (
              <button
                key={file}
                className="button quiet"
                disabled={uploading}
                onClick={() => void upload(() => sampleFile(file))}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </section>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}

      <ol className="steps">
        {STEPS.map(({ title, text }) => (
          <li key={title}>
            <h3>{title}</h3>
            <p>{text}</p>
          </li>
        ))}
      </ol>

      <section className="panel sources">
        <h2>Past Imports</h2>
        {!imports && !error && <p>Loading…</p>}
        {!imports && error && <p>The list couldn't be loaded.</p>}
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
                  <td data-label="Status">
                    <span className={`state ${item.status}`}>{STATE[item.status]}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </>
  );
}
