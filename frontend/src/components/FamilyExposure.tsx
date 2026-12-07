import type { BaselineExposure, MemberRole } from "../api/types";
import { formatNumber } from "../lib/format";
import styles from "./FamilyExposure.module.css";
import { Icon, type IconName } from "./ui/Icon";

const ROLE_ICON: Record<MemberRole, IconName> = {
  commuter: "wind",
  home_adult: "home",
  child: "sun",
  elderly: "shield",
};

interface Props {
  baseline: BaselineExposure;
  after?: BaselineExposure | null;
  loading?: boolean;
}

/** Per-member daily exposure as cigarette-equivalents, now vs with the selected actions. */
export function FamilyExposure({ baseline, after, loading }: Props) {
  const max = Math.max(...baseline.members.map((m) => m.cigarettes_per_day), 0.5);
  const afterBy = new Map(after?.members.map((m) => [m.role, m]));

  return (
    <section className={`card ${styles.wrap} fade-up`} aria-labelledby="family-title" aria-busy={loading}>
      <div className={styles.head}>
        <div>
          <h2 id="family-title">
            <Icon name="users" /> Who breathes what
          </h2>
          <p className="muted">Each person's modelled daily PM2.5, in cigarette-equivalents</p>
        </div>
        <ul className={styles.legend} aria-label="Legend">
          <li>
            <span style={{ background: "var(--series-1)" }} aria-hidden="true" /> Today
          </li>
          {after && (
            <li>
              <span style={{ background: "var(--series-2)" }} aria-hidden="true" /> With your picks
            </li>
          )}
        </ul>
      </div>

      <ul className={styles.rows}>
        {baseline.members.map((m) => {
          const a = afterBy.get(m.role);
          const pct = a ? ((m.daily_dose_ug - a.daily_dose_ug) / m.daily_dose_ug) * 100 : 0;
          return (
            <li key={m.role} className={styles.row}>
              <div className={styles.who}>
                <span className={styles.avatar} aria-hidden="true">
                  <Icon name={ROLE_ICON[m.role]} size={18} />
                </span>
                <span>
                  <strong>{m.label}</strong>
                  {m.count > 1 && <span className="muted"> ×{m.count}</span>}
                </span>
              </div>
              <div className={styles.bars}>
                <div className={styles.track}>
                  <span
                    className={styles.bar}
                    style={{ width: `${(m.cigarettes_per_day / max) * 100}%`, background: "var(--series-1)" }}
                  />
                  <span className={styles.value}>{formatNumber(m.cigarettes_per_day, 1)}</span>
                </div>
                {a && (
                  <div className={styles.track}>
                    <span
                      className={styles.bar}
                      style={{ width: `${(a.cigarettes_per_day / max) * 100}%`, background: "var(--series-2)" }}
                    />
                    <span className={styles.value}>
                      {formatNumber(a.cigarettes_per_day, 1)}
                      {pct > 0.5 && <em className={styles.delta}> −{formatNumber(pct, 0)}%</em>}
                    </span>
                  </div>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
