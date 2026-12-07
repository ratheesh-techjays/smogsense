import type { PlanNarrative } from "../api/types";
import styles from "./PlanOverview.module.css";
import { Icon } from "./ui/Icon";

interface Props {
  narrative: PlanNarrative;
  generatedBy: "gemini" | "rules";
  groundingFixes?: number;
}

export function PlanOverview({ narrative, generatedBy, groundingFixes = 0 }: Props) {
  return (
    <section className={`card ${styles.wrap} fade-up`} aria-labelledby="plan-title">
      <div className={styles.head}>
        <h2 id="plan-title">
          <Icon name="sun" /> Today's plan
        </h2>
        <div className={styles.badges}>
          <span className={styles.badge}>
            <Icon name="sparkles" size={14} />
            {generatedBy === "gemini" ? "Personalised by Gemini" : "Rule-based plan"}
          </span>
          <span
            className={`${styles.badge} ${styles.verified}`}
            title={
              groundingFixes
                ? `${groundingFixes} AI sentence(s) replaced because they cited numbers not in the model`
                : "Every number comes from the exposure model"
            }
          >
            <Icon name="shield" size={14} /> Numbers verified
          </span>
        </div>
      </div>
      <p className={styles.headline}>{narrative.headline}</p>
      <p className={styles.health} role="note">
        <strong>For your family: </strong>
        {narrative.health_note}
      </p>

      <ol className={styles.timeline} aria-label="Today's timeline">
        {narrative.timeline.map((item, i) => (
          <li key={`${item.time}-${i}`}>
            <time className={styles.time}>{item.time}</time>
            <div>
              <p className={styles.activity}>{item.activity}</p>
              <p className="muted">{item.reason}</p>
            </div>
          </li>
        ))}
      </ol>

      <p className={styles.community}>
        <strong>Do it together: </strong>
        {narrative.community_tip}
      </p>
    </section>
  );
}
