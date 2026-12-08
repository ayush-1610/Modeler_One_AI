"use client";

// A file in the project as the source of a value typed on Inputs (T34, T3-S14): a client's own report has no DOI or URL,
// so it is cited by its stored document (its name and id in the project's library) and the page that states the value.
// `POST /evidence` takes it as `doc_sha256` and `page`, and checks the sentence given against that page, word for word.
// A withdrawn document is not offered (the API refuses it until it is restored).

import { useResource } from "@/lib/hooks";

export type FileRef = { sha256: string; name: string; page: number };

/** The fields `POST /evidence` takes for a cited source: a stored document's page, else a DOI or a URL. */
export function citation(file: FileRef | null, link: string): { doc_sha256?: string; page?: number; doi?: string; url?: string } {
  if (file) return { doc_sha256: file.sha256, page: file.page };
  return link.startsWith("10.") ? { doi: link } : link ? { url: link } : {};
}

export function FileCite({ projectId, file, onChange, label, testId }: {
  projectId: string; file: FileRef | null; onChange: (f: FileRef | null) => void; label: string; testId: string;
}) {
  const docs = (useResource("/api/v1/projects/{project_id}/documents", { project_id: projectId }).data?.documents ?? [])
    .filter((d) => !d.withdrawn);
  const chosen = file ? docs.find((d) => d.sha256 === file.sha256) : undefined;
  return (
    <>
      <label className="add-field">or its file in the project
        <select value={file?.sha256 ?? ""} aria-label={label} data-testid={testId}
                onChange={(e) => {
                  const d = docs.find((x) => x.sha256 === e.target.value);
                  onChange(d ? { sha256: d.sha256, name: d.name, page: 1 } : null);
                }}>
          <option value="">{docs.length ? "none" : "no files yet"}</option>
          {docs.map((d) => <option key={d.sha256} value={d.sha256}>{d.name} · {d.id}</option>)}
        </select></label>
      {file && (chosen?.n_pages ?? 1) > 1 && (
        <label className="add-field">Page
          <input type="number" min={1} max={chosen?.n_pages} value={file.page} className="w-60" aria-label={`page of ${label}`}
                 data-testid={`${testId}-page`}
                 onChange={(e) => onChange({ ...file, page: Math.max(1, Math.min(Number(e.target.value) || 1, chosen?.n_pages ?? 1)) })} />
        </label>
      )}
    </>
  );
}
