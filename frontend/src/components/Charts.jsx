import { useId, useState } from "react";
import { Link } from "react-router-dom";
import {
  BrainCircuit,
  Users,
  Code2,
  Coffee,
  Cloud,
  MessagesSquare,
  Network,
  ArrowUpRight,
} from "lucide-react";
import {
  siPython,
  siTypescript,
  siCplusplus,
  siNodedotjs,
  siKubernetes,
  siLinux,
  siReact,
  siJavascript,
} from "simple-icons";
import { Empty, formatDate, count, withParams } from "./Shared";
const brands = {
  Python: siPython,
  TypeScript: siTypescript,
  "C++": siCplusplus,
  "Node.js": siNodedotjs,
  Kubernetes: siKubernetes,
  Linux: siLinux,
  React: siReact,
  JavaScript: siJavascript,
};
const symbols = {
  Communication: [MessagesSquare, "#198768"],
  Leadership: [Network, "#9872d3"],
  "Artificial Intelligence": [BrainCircuit, "#825acf"],
  Collaboration: [Users, "#1289b7"],
  Java: [Coffee, "#dd693b"],
  "Amazon Web Services": [Cloud, "#ea8e1d"],
};
export function SkillIcon({ name }) {
  const brand = brands[name],
    [Icon, color] = symbols[name] || [Code2, "#198768"];
  if (brand)
    return (
      <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
        <path
          fill={name === "Linux" ? "#333" : "#" + brand.hex}
          d={brand.path}
        />
      </svg>
    );
  return <Icon size={18} color={color} />;
}
export function Bars({ items, locations = false, params = {}, total }) {
  const max = Math.max(1, ...items.map((row) => row.job_count ?? row.count));
  if (!items.length) return <Empty>No matching records</Empty>;
  return (
    <div className="bars">
      {items.map((row) => {
        const name = row.skill || row.label,
          n = row.job_count ?? row.count,
          width = (n * 100) / (total || max);
        return (
          <Link
            className="bar"
            key={name}
            title={name + " · " + count(n) + " listings"}
            to={withParams("/jobs", {
              ...params,
              ...(locations
                ? { location: name, exact_location: "true" }
                : { skill: name }),
            })}
          >
            <div>
              {!locations && <SkillIcon name={name} />}
              <span>{name}</span>
              <ArrowUpRight size={13} />
            </div>
            <div className="track">
              <div style={{ width: width + "%" }} />
            </div>
            <b>{total ? Math.round(width) + "%" : count(n)}</b>
          </Link>
        );
      })}
    </div>
  );
}
function curve(pts) {
  return pts
    .map(([x, y], i) => {
      if (!i) return "M" + x + " " + y;
      const [px, py] = pts[i - 1],
        dx = (x - px) * 0.38;
      return (
        "C" +
        (px + dx) +
        " " +
        py +
        " " +
        (x - dx) +
        " " +
        y +
        " " +
        x +
        " " +
        y
      );
    })
    .join(" ");
}
export function Sparkline({ values }) {
  const id = useId();
  if (values.length < 2) return null;
  const max = Math.max(1, ...values),
    path = curve(
      values.map((n, i) => [
        (i * 98) / (values.length - 1) + 1,
        34 - (30 * n) / max,
      ]),
    );
  return (
    <svg
      className="spark"
      viewBox="0 0 100 36"
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      <defs>
        <linearGradient id={id} x2="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".2" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={path + " L99 36 H1Z"} fill={"url(#" + id + ")"} />
      <path
        d={path}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}
function periodLabel(value, interval) {
  if (interval === "monthly")
    return new Date(value.slice(0, 7) + "-01T00:00:00Z").toLocaleDateString(
      "en-GB",
      { month: "short", year: "2-digit", timeZone: "UTC" },
    );
  return formatDate(value.split("/")[0], false);
}
export function Chart({
  rows,
  interval = "daily",
  field = "count",
  label = "Job listings",
  comparison = false,
}) {
  const [hover, set] = useState(null),
    id = useId();
  if (!rows?.length) return <Empty>No dated observations in this range.</Empty>;
  const values = rows.map((row) => row[field]);
  const step = Math.max(
    1,
    Math.ceil(
      Math.max(...values, ...(comparison ? rows.map((r) => r.companies) : [])) /
        4,
    ),
  );
  const x = (i) => (rows.length === 1 ? 50 : (i / (rows.length - 1)) * 100),
    y = (v) => 100 - (v * 25) / step;
  const coords = values.map((n, i) => [x(i), y(n)]);
  const active = hover != null && hover < rows.length ? hover : null;
  const tooltip = active != null ? rows[active] : null;
  const ticks = Array.from(
    new Set(
      Array.from({ length: Math.min(6, rows.length) }, (_, i) =>
        Math.round(
          (i * (rows.length - 1)) / Math.max(1, Math.min(5, rows.length - 1)),
        ),
      ),
    ),
  );
  return (
    <div className="chart-wrap">
      <div
        className="plot"
        role="group"
        aria-label={label + " by posting period. Use arrow keys to inspect."}
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === "Escape") set(null);
          if (e.key.startsWith("Arrow")) {
            e.preventDefault();
            set(
              Math.min(
                rows.length - 1,
                Math.max(0, (active ?? -1) + (e.key === "ArrowLeft" ? -1 : 1)),
              ),
            );
          }
        }}
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          set(
            Math.max(
              0,
              Math.min(
                rows.length - 1,
                Math.round(
                  ((e.clientX - box.left) / box.width) * (rows.length - 1),
                ),
              ),
            ),
          );
        }}
        onPointerLeave={() => set(null)}
        onBlur={() => set(null)}
      >
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className="gridline" style={{ bottom: i * 25 + "%" }}>
            <span>{step * i}</span>
          </div>
        ))}
        <svg
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id={id} x2="0" y2="1">
              <stop stopColor="currentColor" stopOpacity=".28" />
              <stop offset="1" stopColor="currentColor" stopOpacity=".015" />
            </linearGradient>
          </defs>
          {rows.length > 1 && (
            <path
              d={curve(coords) + " L100 100 H0 Z"}
              fill={"url(#" + id + ")"}
            />
          )}
          <path
            d={curve(coords)}
            stroke="currentColor"
            fill="none"
            vectorEffect="non-scaling-stroke"
            strokeWidth="2.8"
          />
          {comparison && (
            <path
              d={curve(rows.map((row, i) => [x(i), y(row.companies)]))}
              stroke="#8872e9"
              fill="none"
              vectorEffect="non-scaling-stroke"
              strokeDasharray="5 4"
              strokeWidth="2"
            />
          )}
        </svg>
        {ticks.map((i) => (
          <span className="tick" style={{ left: x(i) + "%" }} key={i}>
            {periodLabel(rows[i].period, interval)}
          </span>
        ))}
        {coords.map(([a, b], i) => (
          <i
            className={
              "dot " + (i === active || i === rows.length - 1 ? "big" : "")
            }
            key={i}
            style={{ left: a + "%", top: b + "%" }}
          />
        ))}
        {tooltip && (
          <>
            <div className="cross" style={{ left: x(active) + "%" }} />
            <div
              role="status"
              className="tooltip"
              style={{
                left: x(active) + "%",
                transform:
                  x(active) > 58
                    ? "translateX(calc(-100% - 10px))"
                    : "translateX(10px)",
              }}
            >
              {tooltip.period}
              <b>
                {count(tooltip[field])} {label.toLowerCase()}
              </b>
              {comparison && <b>{tooltip.companies} companies</b>}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
