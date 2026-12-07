import { useEffect, useState } from "react";
import styles from "./PlanLoader.module.css";
import { Icon } from "./ui/Icon";
import { ProgressSteps, type Step } from "./ui/Loaders";

// General, well-established facts only (no figures that depend on today's data).
const TIPS = [
  "Winter smog is worst at night and early morning, when a cold-air lid traps pollution near the ground.",
  "Children breathe more air per kilogram of body weight than adults, so the same air affects them more.",
  "A purifier works best in a small room with the door shut. Bedrooms are the best place for one.",
  "Cloth and surgical masks filter little PM2.5. A well-fitted N95 does much better.",
  "Incense and mosquito coils can make indoor air dirtier than the street outside.",
  "Airing your home for 20 minutes in the cleanest hour beats keeping windows open all morning.",
];

interface Props {
  steps: Step[];
  current: number;
  place?: string;
}

export function PlanLoader({ steps, current, place }: Props) {
  const [tip, setTip] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setTip((t) => (t + 1) % TIPS.length), 4500);
    return () => clearInterval(id);
  }, []);

  const pct = Math.round((Math.min(current, steps.length) / steps.length) * 100);

  return (
    <section className={styles.overlay} aria-labelledby="loader-title" aria-busy="true">
      <div className={`${styles.panel} fade-up`}>
        <div className={styles.scene} aria-hidden="true">
          <span className={styles.halo} />
          <span className={styles.ring} />
          <span className={styles.core}>
            <Icon name="lungs" size={40} />
          </span>
          {Array.from({ length: 14 }, (_, i) => (
            <span
              key={i}
              className={styles.particle}
              style={
                {
                  "--angle": `${(360 / 14) * i}deg`,
                  "--delay": `${(i % 7) * 0.35}s`,
                  "--size": `${6 + (i % 4) * 3}px`,
                } as React.CSSProperties
              }
            />
          ))}
        </div>

        <h2 id="loader-title" className={styles.title}>
          Clearing the air{place ? ` for ${place}` : ""}…
        </h2>
        <p className={styles.sub}>Your plan appears as soon as everything is ready.</p>

        <div
          className={styles.bar}
          role="progressbar"
          aria-label="Plan progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={pct}
        >
          <span style={{ width: `${Math.max(6, pct)}%` }} />
        </div>

        <ProgressSteps steps={steps} current={current} />

        <p className={styles.tip} aria-live="polite" key={tip}>
          <Icon name="info" size={16} />
          <span>
            <strong>Did you know? </strong>
            {TIPS[tip]}
          </span>
        </p>
      </div>
    </section>
  );
}
