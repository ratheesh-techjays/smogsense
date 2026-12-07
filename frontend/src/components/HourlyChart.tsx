import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import type { AirReport } from "../api/types";
import { aqiLevelVar, formatNumber, hourLabel, pm25Level } from "../lib/format";
import styles from "./HourlyChart.module.css";

interface Props {
  report: AirReport;
  indoor?: number[]; // modelled home PM2.5 by clock hour (0-23)
  indoorAfter?: number[]; // with the selected actions
}

const H = 260;
const M = { top: 18, right: 16, bottom: 30, left: 40 };
const REF_LINES = [
  { value: 15, label: "WHO 24-h guideline" },
  { value: 60, label: "India standard" },
];
const AQI_LABELS = ["Good", "Moderate", "Unhealthy for sensitive", "Unhealthy", "Very unhealthy", "Hazardous"];

function niceMax(v: number): number {
  const step = v > 300 ? 100 : v > 120 ? 50 : v > 60 ? 20 : 10;
  return Math.ceil(v / step) * step;
}

function inWindow(hour: number, start?: number, end?: number) {
  if (start == null || end == null) return false;
  return start <= end ? hour >= start && hour < end : hour >= start || hour < end;
}

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(640);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(280, entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width] as const;
}

export function HourlyChart({ report, indoor, indoorAfter }: Props) {
  const [ref, width] = useWidth<HTMLDivElement>();
  const [active, setActive] = useState<number | null>(null);
  const pts = report.hourly;
  const n = pts.length;
  const values = [
    ...pts.map((p) => p.pm25),
    ...(indoor ?? []),
    ...(indoorAfter ?? []),
    REF_LINES[1].value + 10,
  ];
  const yMax = niceMax(Math.max(...values));
  const innerW = width - M.left - M.right;
  const innerH = H - M.top - M.bottom;
  const band = innerW / n;
  const barW = Math.min(18, Math.max(4, band - 2));
  const x = (i: number) => M.left + i * band + band / 2;
  const y = (v: number) => M.top + innerH - (v / yMax) * innerH;
  const ticks = Array.from({ length: 5 }, (_, i) => Math.round((yMax / 4) * i));

  const line = (series?: number[]) =>
    series
      ? pts.map((p, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(series[p.hour] ?? 0).toFixed(1)}`).join(" ")
      : "";

  const best = report.best_outdoor_window;
  const worst = report.worst_window;
  const activePoint = active != null ? pts[active] : null;

  const onKey = (e: KeyboardEvent) => {
    if (e.key === "ArrowRight") setActive((a) => Math.min(n - 1, (a ?? -1) + 1));
    else if (e.key === "ArrowLeft") setActive((a) => Math.max(0, (a ?? n) - 1));
    else if (e.key === "Escape") setActive(null);
    else return;
    e.preventDefault();
  };

  return (
    <section className={`card ${styles.wrap} fade-up`} aria-labelledby="hourly-title">
      <div className={styles.head}>
        <div>
          <h2 id="hourly-title">Next 24 hours</h2>
          <p className="muted">PM2.5 outside, and inside your home as modelled</p>
        </div>
        <ul className={styles.legend} aria-label="Legend">
          <li>
            <span className={styles.swatchBars} aria-hidden="true" /> Outdoor (colour = AQI band)
          </li>
          {indoor && (
            <li>
              <span className={styles.swatchLine} style={{ background: "var(--series-1)" }} aria-hidden="true" />
              Indoors now
            </li>
          )}
          {indoorAfter && (
            <li>
              <span className={styles.swatchLine} style={{ background: "var(--series-2)" }} aria-hidden="true" />
              Indoors with your picks
            </li>
          )}
        </ul>
      </div>

      <div
        ref={ref}
        className={styles.plot}
        tabIndex={0}
        role="group"
        aria-label="Hourly PM2.5 chart. Use left and right arrow keys to read each hour."
        onKeyDown={onKey}
        onMouseLeave={() => setActive(null)}
        onBlur={() => setActive(null)}
      >
        <svg width={width} height={H} aria-hidden="true">
          {/* clean / dirty windows */}
          {pts.map((p, i) =>
            inWindow(p.hour, best?.start_hour, best?.end_hour) ? (
              <rect key={`b${i}`} x={M.left + i * band} y={M.top} width={band} height={innerH} fill="var(--aqi-0-soft)" />
            ) : inWindow(p.hour, worst?.start_hour, worst?.end_hour) ? (
              <rect key={`w${i}`} x={M.left + i * band} y={M.top} width={band} height={innerH} fill="var(--aqi-3-soft)" />
            ) : null,
          )}

          {/* grid + y axis */}
          {ticks.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} stroke="var(--chart-grid)" strokeWidth={1} />
              <text x={M.left - 8} y={y(t)} className={styles.tick} textAnchor="end" dominantBaseline="middle">
                {t}
              </text>
            </g>
          ))}

          {/* bars: 4px rounded data-end, square at baseline */}
          {pts.map((p, i) => {
            const top = y(p.pm25);
            const h = Math.max(2, M.top + innerH - top);
            const r = Math.min(4, h / 2, barW / 2);
            const x0 = x(i) - barW / 2;
            const base = M.top + innerH;
            const d = `M${x0},${base} V${top + r} Q${x0},${top} ${x0 + r},${top} H${x0 + barW - r} Q${x0 + barW},${top} ${x0 + barW},${top + r} V${base} Z`;
            return (
              <path
                key={p.time}
                d={d}
                fill={aqiLevelVar(pm25Level(p.pm25))}
                opacity={active == null || active === i ? 1 : 0.55}
                className={styles.bar}
                style={{ animationDelay: `${i * 15}ms` }}
              />
            );
          })}

          {/* reference lines */}
          {REF_LINES.filter((r) => r.value < yMax).map((r) => (
            <g key={r.value}>
              <line x1={M.left} x2={width - M.right} y1={y(r.value)} y2={y(r.value)} stroke="var(--chart-ref)" strokeWidth={1} />
              <text x={M.left + 6} y={y(r.value) - 5} className={styles.refLabel} textAnchor="start">
                {r.label} ({r.value})
              </text>
            </g>
          ))}

          {/* indoor lines */}
          {indoor && (
            <path d={line(indoor)} fill="none" stroke="var(--series-1)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          )}
          {indoorAfter && (
            <path d={line(indoorAfter)} fill="none" stroke="var(--series-2)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          )}

          {/* x axis */}
          {pts.map((p, i) =>
            p.hour % 3 === 0 ? (
              <text key={`x${i}`} x={x(i)} y={H - 10} className={styles.tick} textAnchor="middle">
                {String(p.hour).padStart(2, "0")}
              </text>
            ) : null,
          )}

          {/* crosshair + markers */}
          {activePoint && active != null && (
            <g>
              <line x1={x(active)} x2={x(active)} y1={M.top} y2={M.top + innerH} stroke="var(--color-text-muted)" strokeWidth={1} />
              {indoor && (
                <circle cx={x(active)} cy={y(indoor[activePoint.hour])} r={5} fill="var(--series-1)" stroke="var(--color-surface)" strokeWidth={2} />
              )}
              {indoorAfter && (
                <circle cx={x(active)} cy={y(indoorAfter[activePoint.hour])} r={5} fill="var(--series-2)" stroke="var(--color-surface)" strokeWidth={2} />
              )}
            </g>
          )}

          {/* hit targets: full-height bands, bigger than the marks */}
          {pts.map((_, i) => (
            <rect
              key={`h${i}`}
              x={M.left + i * band}
              y={M.top}
              width={band}
              height={innerH}
              fill="transparent"
              onMouseEnter={() => setActive(i)}
            />
          ))}
        </svg>

        {activePoint && active != null && (
          <div
            className={styles.tooltip}
            style={{ left: Math.min(Math.max(x(active), 90), width - 90) }}
            role="status"
          >
            <strong>{hourLabel(activePoint.hour)}</strong>
            <span>
              <i className={styles.dot} style={{ background: aqiLevelVar(pm25Level(activePoint.pm25)) }} />
              Outdoor {formatNumber(activePoint.pm25, 1)} µg/m³
            </span>
            <span className={styles.ttMuted}>{AQI_LABELS[pm25Level(activePoint.pm25)]}</span>
            {indoor && (
              <span>
                <i className={styles.dot} style={{ background: "var(--series-1)" }} />
                Indoors {formatNumber(indoor[activePoint.hour], 1)}
              </span>
            )}
            {indoorAfter && (
              <span>
                <i className={styles.dot} style={{ background: "var(--series-2)" }} />
                With picks {formatNumber(indoorAfter[activePoint.hour], 1)}
              </span>
            )}
          </div>
        )}
      </div>

      <div className={styles.windows}>
        {best && (
          <span className={styles.pill} data-tone="good">
            Cleanest {hourLabel(best.start_hour)}–{hourLabel(best.end_hour)}
          </span>
        )}
        {worst && (
          <span className={styles.pill} data-tone="bad">
            Worst {hourLabel(worst.start_hour)}–{hourLabel(worst.end_hour)}
          </span>
        )}
      </div>

      <details className={styles.table}>
        <summary>Show as table</summary>
        <table>
          <caption className="visually-hidden">Hourly PM2.5, outdoor and modelled indoor</caption>
          <thead>
            <tr>
              <th scope="col">Time</th>
              <th scope="col">Outdoor PM2.5</th>
              {indoor && <th scope="col">Indoors</th>}
              {indoorAfter && <th scope="col">With picks</th>}
              <th scope="col">Temp °C</th>
              <th scope="col">Wind km/h</th>
            </tr>
          </thead>
          <tbody>
            {pts.map((p) => (
              <tr key={p.time}>
                <th scope="row">{hourLabel(p.hour)}</th>
                <td>{formatNumber(p.pm25, 1)}</td>
                {indoor && <td>{formatNumber(indoor[p.hour], 1)}</td>}
                {indoorAfter && <td>{formatNumber(indoorAfter[p.hour], 1)}</td>}
                <td>{p.temperature_c != null ? formatNumber(p.temperature_c, 0) : "—"}</td>
                <td>{p.wind_kmh != null ? formatNumber(p.wind_kmh, 0) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  );
}
