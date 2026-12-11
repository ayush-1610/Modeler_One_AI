"use client";

import { useState } from "react";

import { apiFile } from "@/lib/api";

const LABELS: Record<string, string> = {
  "package.zip": "Submission package (.zip, with the PK-Sim project files)",
  "mar.pdf": "Report — PDF/A",
  "mar.docx": "Report — Word",
  "mar.md": "Report — Markdown",
};

/**
 * Download buttons for the S7 artifacts. The API needs the bearer token, which a plain link would not send, so
 * each download is fetched with it and handed to the browser as a file. The package itself is only offered when
 * its reproduction passed (decision D13) — the API refuses it otherwise. `label` says, beside the buttons and in each
 * button's name, when the files do not come from a real PK-Sim run on real data (a software fixture, an unrecorded
 * engine, TEST ONLY data; T92): a downloaded report or package carries no such label of its own.
 */
export function PackageDownloads({ campaignId, artifacts, label }: { campaignId: string; artifacts: string[]; label?: string | null }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function download(artifact: string) {
    setBusy(artifact);
    setError(null);
    const { file, problem } = await apiFile(`/api/v1/campaigns/${encodeURIComponent(campaignId)}/package/${encodeURIComponent(artifact)}`);
    setBusy(null);
    if (!file) {
      setError(`Could not download ${artifact}: ${problem}`);
      return;
    }
    const url = URL.createObjectURL(file);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${campaignId}-${artifact}`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div>
      {label && (
        <p className="banner err mb-8" data-testid="downloads-label">
          Not PBPK evidence: these files come from a campaign whose numbers are not a real PK-Sim result on real data ({label}).
        </p>
      )}
      <div className="row gap-8 flex-wrap">
        {artifacts.map((a) => (
          <button key={a} className={`btn${a === "package.zip" ? " primary" : ""}`} disabled={busy !== null}
                  onClick={() => download(a)} aria-label={label && busy !== a ? `${LABELS[a] ?? a} (${label})` : undefined}>
            {busy === a ? "Preparing…" : LABELS[a] ?? a}
          </button>
        ))}
      </div>
      {error && <p className="banner warn mt-10" role="alert">{error}</p>}
    </div>
  );
}
