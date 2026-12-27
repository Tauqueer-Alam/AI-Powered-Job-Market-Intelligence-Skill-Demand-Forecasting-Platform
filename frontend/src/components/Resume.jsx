import { useState } from "react";
import { api } from "../api/client";
import { endpoint } from "./Shared";

async function readResume(file) {
  if (file.size > 5 * 1024 * 1024) throw Error("Choose a file under 5 MB.");
  if (/\.txt$/i.test(file.name)) return file.text();
  if (!/\.pdf$/i.test(file.name))
    throw Error("Choose a text-based PDF or TXT file.");
  const pdf = await import("pdfjs-dist");
  pdf.GlobalWorkerOptions.workerSrc = (
    await import("pdfjs-dist/build/pdf.worker.min.mjs?url")
  ).default;
  const task = pdf.getDocument({
    data: await file.arrayBuffer(),
    isEvalSupported: false,
    useSystemFonts: false,
  });
  try {
    const doc = await task.promise;
    if (doc.numPages > 15) throw Error("Choose a résumé of 15 pages or fewer.");
    const pages = [];
    for (let i = 1; i <= doc.numPages; i++) {
      const page = await doc.getPage(i);
      pages.push(
        (await page.getTextContent()).items.map((item) => item.str).join(" "),
      );
    }
    return pages.join(" ");
  } finally {
    await task.destroy();
  }
}

export function matchResume(text, definitions) {
  const normalized = text.replace(/\s+/g, " ");
  return definitions
    .filter((d) =>
      d.aliases.some((alias) => {
        const escaped = alias.replace(/[.*+?^$()|[\]\\]/g, "\\$&");
        return new RegExp(
          "(^|[^a-z0-9])" + escaped + "(?=$|[^a-z0-9])",
          "i",
        ).test(normalized);
      }),
    )
    .map((d) => d.skill);
}

export function Resume({ onBusy }) {
  const [busy, setBusy] = useState(false),
    [note, show] = useState("");
  async function parse(e) {
    const file = e.target.files[0],
      form = e.target.form;
    if (!file) return;
    setBusy(true);
    onBusy(true);
    show("");
    try {
      const text = await readResume(file);
      const { data } = await api.get(endpoint("skills/vocabulary"));
      const found = matchResume(text, data);
      if (found.length) form.elements.skills.value = found.join(", ");
      show(
        found.length
          ? found.length +
              " recognized skills. Review and edit them before comparing."
          : "No skills found. Try a text-based PDF or enter your skills below.",
      );
    } catch (err) {
      show(
        err.message?.startsWith("Choose")
          ? err.message
          : "Unable to read this résumé. Try an unlocked text-based PDF or TXT file.",
      );
    } finally {
      setBusy(false);
      onBusy(false);
    }
  }
  return (
    <div className="resume-box">
      <label>
        Upload résumé (optional)
        <input
          type="file"
          accept=".pdf,.txt"
          disabled={busy}
          onChange={parse}
        />
      </label>
      <small>
        PDF or TXT · Up to 5 MB. Your file stays in this browser. Only the role
        and reviewed skill names are sent for comparison.
      </small>
      <div role="status">{busy ? "Reading résumé…" : note}</div>
    </div>
  );
}

export function Roadmap({ report: r }) {
  const total = r.matched_skills.length + r.missing_skills.length;
  const percent = total
    ? Math.round((r.matched_skills.length / total) * 100)
    : 0;
  const focus = r.missing_skills.slice(0, 3);
  const base = r.matched_skills.slice(0, 2).join(" and ");
  return (
    <div className="roadmap">
      <h2>{percent}% skill match</h2>
      <progress value={percent} max={100} />
      <p>
        You match {r.matched_skills.length} of {total} distinct skills mentioned
        across these jobs. Each skill has equal weight, including rare mentions.
        Individual employers usually ask for a subset.
      </p>
      {focus.length > 0 && (
        <>
          <h2>Your learning roadmap</h2>
          <ol>
            {focus.map((s, i) => (
              <li key={s.skill}>
                <strong>{s.skill}</strong> · {s.job_count} listings
                <p>
                  {s.category === "Soft Skills"
                    ? "Practise " +
                      s.skill +
                      " by explaining a " +
                      r.target_role +
                      " project to a teammate. Ask them for a concrete example of what to improve."
                    : i === 0
                      ? "Start with a small " +
                        r.target_role +
                        " project that shows " +
                        s.skill +
                        (base ? " alongside " + base : "") +
                        "."
                      : i === 1
                        ? "Add " +
                          s.skill +
                          " to the project. Write down what changed and how you tested it."
                        : "Demonstrate " +
                          s.skill +
                          " in a case study. Explain your decisions and the result to a reviewer."}
                </p>
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}
