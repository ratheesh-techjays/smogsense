import type { CombinedImpact } from "../api/types";
import { formatInr, formatNumber } from "../lib/format";
import styles from "./ImpactSummary.module.css";
import { Icon } from "./ui/Icon";
import { Skeleton, Spinner } from "./ui/Loaders";

interface Props {
  data: CombinedImpact | null;
  loading: boolean;
  error: string | null;
  selectedCount: number;
}

function Ring({ pct }: { pct: number }) {
  const r = 44;
  const c = 2 * Math.PI * r;
  const v = Math.max(0, Math.min(100, pct));
  return (
    <svg viewBox="0 0 110 110" className={styles.ring} aria-hidden="true">
      <circle cx="55" cy="55" r={r} fill="none" stroke="var(--color-surface-muted)" strokeWidth="10" />
      <circle
        cx="55"
        cy="55"
        r={r}
        fill="none"
        stroke="var(--series-2)"
        strokeWidth="10"
        strokeLinecap="round"
        strokeDasharray={`${(v / 100) * c} ${c}`}
        transform="rotate(-90 55 55)"
        className={styles.ringArc}
      />
    </svg>
  );
}

export function ImpactSummary({ data, loading, error, selectedCount }: Props) {
  const skipped = data ? selectedCount - data.action_ids.length : 0;

  return (
    <section
      className={`card ${styles.wrap}`}
      aria-labelledby="impact-title"
      aria-live="polite"
      aria-busy={loading}
    >
      <div className={styles.head}>
        <h2 id="impact-title">
          <Icon name="sparkles" /> Your impact
        </h2>
        {loading && (
          <span className={styles.updating}>
            <Spinner size={14} /> Recalculating
          </span>
        )}
      </div>

      {selectedCount === 0 && (
        <p className="muted">Tick actions to see how much cleaner your family's air gets.</p>
      )}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}

      {selectedCount > 0 && !data && !error && (
        <div className={styles.loading} aria-hidden="true">
          <Skeleton width={110} height={110} radius="50%" />
          <div className={styles.loadingCol}>
            <Skeleton height={14} />
            <Skeleton width="70%" height={14} />
            <Skeleton width="50%" height={14} />
          </div>
        </div>
      )}

      {data && (
        <div className={`${styles.content} ${loading ? styles.dim : ""}`}>
          <div className={styles.hero}>
            <div className={styles.ringBox}>
              <Ring pct={data.impact.exposure_reduction_pct} />
              <div className={styles.ringLabel}>
                <strong>{formatNumber(data.impact.exposure_reduction_pct, 0)}%</strong>
                <span>less PM2.5</span>
              </div>
            </div>
            <div className={styles.heroText}>
              <p>
                From <strong>{formatNumber(data.baseline.cigarettes_per_day, 1)}</strong> to{" "}
                <strong className={styles.good}>{formatNumber(data.after.cigarettes_per_day, 1)}</strong>{" "}
                cigarette-equivalents per person per day.
              </p>
              <p className={styles.range}>
                Likely range {formatNumber(data.impact.exposure_reduction_range[0], 0)}–
                {formatNumber(data.impact.exposure_reduction_range[1], 0)}%, depending on how
                leaky your home is.
              </p>
            </div>
          </div>

          <dl className={styles.stats}>
            <div>
              <dt>CO₂ avoided</dt>
              <dd>
                {formatNumber(data.impact.co2_avoided_kg_per_year)} <small>kg/yr</small>
              </dd>
            </div>
            <div>
              <dt>PM2.5 not emitted</dt>
              <dd>
                {formatNumber(data.impact.pm25_emissions_avoided_g_per_year)} <small>g/yr</small>
              </dd>
            </div>
            <div>
              <dt>Daily dose avoided</dt>
              <dd>
                {formatNumber(data.impact.daily_dose_avoided_ug)} <small>µg</small>
              </dd>
            </div>
            <div>
              <dt>One-time cost</dt>
              <dd>{data.impact.one_time_cost_inr ? formatInr(data.impact.one_time_cost_inr) : "Free"}</dd>
            </div>
          </dl>

          {skipped > 0 && (
            <p className={styles.note}>
              <Icon name="info" size={16} /> Some picks overlap (for example two commute switches),
              so only the first of each is counted.
            </p>
          )}
          <details className={styles.assumptions}>
            <summary>How we calculate this</summary>
            <ul>
              <li>
                Indoor air follows a time-resolved mass-balance model: leakage, deposition, purifier
                CADR, and smoke sources at realistic times (meals, evening incense, night heaters).
              </li>
              <li>Dose = concentration × breathing rate × time, for each family member's day.</li>
              <li>Cigarette equivalence: 22 µg/m³ of PM2.5 for a day ≈ 1 cigarette (Berkeley Earth).</li>
              {data.impact.assumptions.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          </details>
        </div>
      )}
    </section>
  );
}
