import type { Action, MemberRole } from "../api/types";
import { formatInr, formatNumber } from "../lib/format";
import styles from "./ActionCard.module.css";
import { Icon, type IconName } from "./ui/Icon";

const CATEGORY_ICON: Record<Action["category"], IconName> = {
  routine: "clock",
  indoor: "home",
  swap: "leaf",
};

const MEMBER_NAME: Record<MemberRole, string> = {
  commuter: "the working adult",
  home_adult: "the adult at home",
  child: "children",
  elderly: "elderly members",
};

function helpsMost(impact: Action["impact"]): string | null {
  const entries = Object.entries(impact.member_reductions ?? {}) as [MemberRole, number][];
  if (entries.length < 2) return null;
  const [role, pct] = entries.reduce((a, b) => (b[1] > a[1] ? b : a));
  return pct > impact.exposure_reduction_pct + 1 ? `Helps ${MEMBER_NAME[role]} most (−${formatNumber(pct, 0)}%)` : null;
}

interface Props {
  action: Action;
  explanation?: string;
  priority: boolean;
  selected: boolean;
  onToggle: (id: string) => void;
}

export function ImpactBadges({ impact }: { impact: Action["impact"] }) {
  const badges: { key: string; text: string; tone: "health" | "planet" | "cost" }[] = [];
  if (impact.exposure_reduction_pct > 0) {
    const [lo, hi] = impact.exposure_reduction_range ?? [0, 0];
    const range = hi - lo >= 1 ? ` (${formatNumber(lo, 0)}–${formatNumber(hi, 0)}%)` : "";
    badges.push({
      key: "exp",
      tone: "health",
      text: `−${formatNumber(impact.exposure_reduction_pct, 1)}% family PM2.5 dose${range}`,
    });
  }
  if (impact.cigarettes_avoided_per_day >= 0.05) {
    badges.push({
      key: "cig",
      tone: "health",
      text: `≈ ${formatNumber(impact.cigarettes_avoided_per_day, 1)} fewer cigarettes/day`,
    });
  }
  if (impact.exposure_reduction_pct < 0) {
    badges.push({
      key: "exp-up",
      tone: "cost",
      text: `+${formatNumber(-impact.exposure_reduction_pct, 1)}% family dose`,
    });
  }
  if (impact.co2_avoided_kg_per_year >= 1) {
    badges.push({
      key: "co2",
      tone: "planet",
      text: `${formatNumber(impact.co2_avoided_kg_per_year)} kg CO₂/yr avoided`,
    });
  }
  if (impact.pm25_emissions_avoided_g_per_year >= 1) {
    badges.push({
      key: "pm",
      tone: "planet",
      text: `${formatNumber(impact.pm25_emissions_avoided_g_per_year)} g PM2.5/yr not emitted`,
    });
  }
  badges.push({
    key: "cost",
    tone: "cost",
    text: impact.one_time_cost_inr ? formatInr(impact.one_time_cost_inr) : "Free",
  });
  return (
    <ul className={styles.badges} aria-label="Impact">
      {badges.map((b) => (
        <li key={b.key} className={styles[b.tone]}>
          {b.text}
        </li>
      ))}
    </ul>
  );
}

export function ActionCard({ action, explanation, priority, selected, onToggle }: Props) {
  const checkboxId = `act-${action.id}`;
  const most = helpsMost(action.impact);
  return (
    <article className={`${styles.card} ${selected ? styles.selected : ""}`} data-category={action.category}>
      <div className={styles.top}>
        <span className={styles.catIcon} aria-hidden="true">
          <Icon name={CATEGORY_ICON[action.category]} size={18} />
        </span>
        <input
          id={checkboxId}
          type="checkbox"
          className={styles.check}
          checked={selected}
          onChange={() => onToggle(action.id)}
        />
        <label htmlFor={checkboxId} className={styles.title}>
          {action.title}
        </label>
        {priority && <span className={styles.priority}>Top pick</span>}
      </div>
      {explanation && <p className={styles.why}>{explanation}</p>}
      <p className="muted">{action.how_to}</p>
      <ImpactBadges impact={action.impact} />
      {most && (
        <p className={styles.most}>
          <Icon name="users" size={14} /> {most}
        </p>
      )}
      <p className={styles.effort}>Effort: {action.effort}</p>
    </article>
  );
}
