"use client";

// A file in the project as the source of a value typed on Inputs (T34, T3-S14): a client's own report has no DOI or URL,
// so it is cited by its stored document (its name and id in the project's library) and the page that states the value.
// `POST /evidence` takes it as `doc_sha256` and `page`, and checks the sentence given against that page, word for word.
// Offered: the files read into pages that are neither withdrawn (the API refuses them until restored) nor blinded (a
// held-out study's file, D-15, is not a source for a model input; its numbers are masked on screen anyway).

import { useEffect, useState } from "react";

import { useResource } from "@/lib/hooks";

export type FileRef = { sha256: string; name: string; page: number };

/** The fields `POST /evidence` takes for a cited source: a stored document's page, else a DOI or a URL. */
export function citation(file: FileRef | null, link: string): { doc_sha256?: string; page?: number; doi?: string; url?: string } {
  if (file) return { doc_sha256: file.sha256, page: file.page };
  return link.startsWith("10.") ? { doi: link } : link ? { url: link } : {};
}

export function FileCite({ projectId, file, onChange, label, testId, invalid, describedBy }: {
  projectId: string; file: FileRef | null; onChange: (f: FileRef | null) => void; label: string; testId: string;
  /** the form found no source: the picker is marked with the message it names */
  invalid?: boolean; describedBy?: string;
}) {
  const read = useResource("/api/v1/projects/{project_id}/documents", { project_id: projectId });
  const docs = (read.data?.documents ?? []).filter((d) => !d.withdrawn && !d.blinded && d.n_pages > 0);
  const chosen = file ? docs.find((d) => d.sha256 === file.sha256) : undefined;
  // a file withdrawn (or blinded) while the form is open is no longer cited
  useEffect(() => { if (file && read.data && !chosen) onChange(null); }, [file, read.data, chosen, onChange]);
  // the page as typed: a field cleared to type another number stays empty until a number is typed
  const [typed, setTyped] = useState<string | null>(null);
  const pages = chosen?.n_pages ?? 1;
  return (
    <>
      <label className="add-field">or its file in the project
        <select value={chosen ? file!.sha256 : ""} aria-label={label} data-testid={testId} aria-invalid={invalid || undefined}
                aria-describedby={describedBy}
                onChange={(e) => {
                  const d = docs.find((x) => x.sha256 === e.target.value);
                  setTyped(null);
                  onChange(d ? { sha256: d.sha256, name: d.name, page: 1 } : null);
                }}>
          <option value="">{docs.length ? "none" : "no files yet"}</option>
          {docs.map((d) => <option key={d.sha256} value={d.sha256}>{d.name} · {d.id}</option>)}
        </select></label>
      {file && chosen && pages > 1 && (
        <label className="add-field">Page (of {pages})
          <input inputMode="numeric" value={typed ?? String(file.page)} className="w-60" aria-label={`page of ${label}`}
                 data-testid={`${testId}-page`}
                 onChange={(e) => {
                   setTyped(e.target.value);
                   const n = Number(e.target.value);
                   if (Number.isInteger(n) && n >= 1 && n <= pages) onChange({ ...file, page: n });
                 }}
                 onBlur={() => setTyped(null)} /></label>
      )}
    </>
  );
}
