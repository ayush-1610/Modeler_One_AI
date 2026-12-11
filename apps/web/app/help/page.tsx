// Help (the redesign's P-30; the owner, 2026-11-24: the pages we are missing, and the steps for the AI model keys):
// the user guide, docs/USING_THE_TOOL.md, drawn from the repository the server runs, so the page and the guide never
// differ. Its contents on the side; each section has its own address (/help#<section>). Each person reads the guide for
// their roles (audit R08): the sections marked for administrators (keys, people, the server) only an administrator sees,
// and only they get the link to the server's runbook (`helpSections`).

import { readFile } from "node:fs/promises";
import { join } from "node:path";

import { Hero } from "@/components/kit";
import { serverGet } from "@/lib/api";
import { helpSections } from "@/lib/help-sections";
import { markdown } from "@/lib/markdown";

export const metadata = { title: "Help · Modeler One" };

const GUIDE = "docs/USING_THE_TOOL.md";

async function guide(): Promise<string | null> {
  // `next start` runs in apps/web; the guide is two folders up, in the same checkout (or rsync copy) the server runs
  for (const root of [join(process.cwd(), "..", ".."), process.cwd()]) {
    try {
      return await readFile(join(root, GUIDE), "utf-8");
    } catch {
      /* try the next place */
    }
  }
  return null;
}

export default async function HelpPage() {
  const source = await guide();
  if (source === null) {
    return (
      <main data-testid="help-page">
        <Hero eyebrow="Help" title="Using Modeler One" />
        <div className="banner err" role="alert">The guide ({GUIDE}) is not on this server. It is in the repository.</div>
      </main>
    );
  }
  const me = await serverGet("/api/v1/me", {});          // no answer: the guide without the administrators' sections
  const roles = me.data?.roles ?? [];
  const admin = roles.includes("modeler-admin");
  const { body, headings } = markdown(helpSections(source.replace(/^# .*\n/, ""), roles));
  const sections = headings.filter((h) => h.level === 2);
  return (
    <main data-testid="help-page">
      <Hero eyebrow="Help" title="Using Modeler One"
            lede={admin ? "The user guide: the three steps (the Data room, the MAP, the Run), and for administrators the AI model keys, people and companies, and the server."
                        : "The user guide: the three steps, the Data room, the MAP and the Run."} />
      <div className="help-layout">
        <nav className="help-toc" aria-label="Sections of the guide" data-testid="help-toc">
          <ul>{sections.map((h) => <li key={h.id}><a href={`#${h.id}`}>{h.text}</a></li>)}</ul>
        </nav>
        <article className="help-body" data-testid="help-body">{body}</article>
      </div>
    </main>
  );
}
