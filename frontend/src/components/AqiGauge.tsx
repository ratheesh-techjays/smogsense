import { aqiLevelVar } from "../lib/format";
import { aqiAngle, BANDS, CX, CY, polarPoint, R } from "../lib/gauge";
import styles from "./AqiGauge.module.css";

const GAP_DEG = 2;

function arc(from: number, to: number) {
  const [x1, y1] = polarPoint(from);
  const [x2, y2] = polarPoint(to);
  return `M ${x1} ${y1} A ${R} ${R} 0 0 1 ${x2} ${y2}`;
}

export function AqiGauge({ aqi, level, label }: { aqi: number; level: number; label: string }) {
  const per = 180 / BANDS.length;
  const angle = aqiAngle(aqi);
  const [nx, ny] = polarPoint(angle, R - 22);
  return (
    <figure className={styles.wrap} aria-label={`US AQI ${aqi}, ${label}`}>
      <svg viewBox="0 0 200 112" className={styles.svg} role="img" aria-hidden="true">
        {BANDS.map((_, i) => (
          <path
            key={i}
            d={arc(i * per + GAP_DEG / 2, (i + 1) * per - GAP_DEG / 2)}
            stroke={aqiLevelVar(i)}
            strokeWidth={i === level ? 16 : 12}
            strokeLinecap="butt"
            fill="none"
            opacity={i === level ? 1 : 0.35}
          />
        ))}
        <line
          className={styles.needle}
          x1={CX}
          y1={CY}
          x2={nx}
          y2={ny}
          stroke="var(--color-text)"
          strokeWidth={3}
          strokeLinecap="round"
        />
        <circle cx={CX} cy={CY} r={6} fill="var(--color-text)" stroke="var(--color-surface)" strokeWidth={2} />
      </svg>
      <figcaption className={styles.value}>
        <span className={styles.number} style={{ color: aqiLevelVar(level) }}>
          {aqi}
        </span>
        <span className={styles.unit}>US AQI</span>
      </figcaption>
    </figure>
  );
}
