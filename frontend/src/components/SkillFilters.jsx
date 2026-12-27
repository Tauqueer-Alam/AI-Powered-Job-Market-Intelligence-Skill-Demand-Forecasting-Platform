import { useState } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import { formatDate } from "./Shared";

export const skillGroups = [
  { value: "", label: "All" },
  { value: "Technical Skills", label: "Technical" },
  { value: "Soft Skills", label: "Soft skills" },
];

export default function SkillFilters({
  category,
  onCategory,
  filters,
  dates,
  onApply,
}) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const { role, location, start_date: from, end_date: to } = filters;
  const customDates =
    (from || "") !== (dates.start_date || "") ||
    (to || "") !== (dates.end_date || "");
  const summary = [role !== dates.role && (role || "All roles"),location !== dates.location && (location || "All locations")];
  if (customDates) {
    if (from && to) summary.push(formatDate(from) + " – " + formatDate(to));
    else if (from) summary.push("From " + formatDate(from));
    else if (to) summary.push("Through " + formatDate(to));
    else summary.push("All dates");
  }
  const active = summary.filter(Boolean).join(" · ");

  function apply(values) {
    if (
      values.start_date &&
      values.end_date &&
      values.start_date > values.end_date
    ) {
      setError("Choose an end date on or after the start date.");
      return;
    }
    onApply(values);
    setOpen(false);
    setError("");
  }

  return (
    <>
      <div className="skill-controls">
        <div className="segmented" role="group" aria-label="Skill category">
          {skillGroups.map(({ value, label }) => (
            <button
              key={label}
              aria-pressed={category === value}
              onClick={() => onCategory(value)}
            >
              {label}
            </button>
          ))}
        </div>
        <button
          className="skill-filter-toggle"
          aria-label="Skill filters"
          aria-expanded={open}
          aria-controls="skill-filters"
          onClick={() => {
            setOpen(!open);
            setError("");
          }}
        >
          <SlidersHorizontal size={14} /> Filters
        </button>
      </div>
      {open && (
        <form
          id="skill-filters"
          className="skill-filters"
          aria-label="Filter skills"
          onSubmit={(e) => {
            e.preventDefault();
            const values = Object.fromEntries(new FormData(e.currentTarget));
            apply({
              ...values,
              role: values.role.trim(),
              location: values.location.trim(),
            });
          }}
        >
          <label>
            Role
            <input
              name="role"
              maxLength={200}
              placeholder="Any job title"
              defaultValue={role}
            />
          </label>
          <label>
            Location
            <input
              name="location"
              maxLength={160}
              placeholder="Any location"
              defaultValue={location}
            />
          </label>
          <label>
            Posted from
            <input name="start_date" type="date" defaultValue={from || ""} />
          </label>
          <label>
            Posted to
            <input name="end_date" type="date" defaultValue={to || ""} />
          </label>
          {error && <span role="alert">{error}</span>}
          <button type="button" className="textlink" onClick={() => apply({})}>
            Reset filters
          </button>
          <button className="primary" type="submit">
            Apply filters
          </button>
        </form>
      )}
      {!open && active && (
        <div className="skill-filter-summary">
          <span>{active}</span>
          <button
            type="button"
            aria-label="Clear skill filters"
            onClick={() => apply({})}
          >
            <X size={15} />
          </button>
        </div>
      )}
    </>
  );
}
