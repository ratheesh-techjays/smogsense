import { useState } from "react";
import type { Action, ActionCategory, PlanNarrative } from "../api/types";
import { ActionCard } from "./ActionCard";
import styles from "./ActionsBoard.module.css";

interface Props {
  actions: Action[];
  narrative: PlanNarrative;
  selected: Set<string>;
  onToggle: (id: string) => void;
}

const TABS: { id: ActionCategory; label: string; hint: string }[] = [
  { id: "routine", label: "Daily routine", hint: "Lower your exposure by changing when and how you go out" },
  { id: "indoor", label: "Indoor air", hint: "Make your home a clean-air refuge" },
  { id: "swap", label: "Greener swaps", hint: "Cut the pollution you add to your city" },
];

export function ActionsBoard({ actions, narrative, selected, onToggle }: Props) {
  // Open on the tab that holds the top pick, so the most useful card is visible first.
  const [tab, setTab] = useState<ActionCategory>(
    () => actions.find((a) => a.id === narrative.priority_action_ids[0])?.category ?? "routine",
  );
  const priority = new Set(narrative.priority_action_ids);
  const visible = actions
    .filter((a) => a.category === tab)
    .sort((a, b) => Number(priority.has(b.id)) - Number(priority.has(a.id)));

  const onKeyDown = (e: React.KeyboardEvent, idx: number) => {
    const delta = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
    if (!delta) return;
    const next = TABS[(idx + delta + TABS.length) % TABS.length];
    setTab(next.id);
    document.getElementById(`tab-${next.id}`)?.focus();
  };

  return (
    <section className={`card ${styles.wrap} fade-up`} aria-labelledby="actions-title">
      <div>
        <h2 id="actions-title">What you can do</h2>
        <p className="muted">Tick the actions you'll try. The impact panel adds them up without counting anything twice.</p>
      </div>
      <div role="tablist" aria-label="Action categories" className={styles.tabs}>
        {TABS.map((t, i) => {
          const count = actions.filter((a) => a.category === t.id).length;
          return (
            <button
              key={t.id}
              id={`tab-${t.id}`}
              role="tab"
              type="button"
              aria-selected={tab === t.id}
              aria-controls={`panel-${t.id}`}
              tabIndex={tab === t.id ? 0 : -1}
              className={styles.tab}
              data-category={t.id}
              onClick={() => setTab(t.id)}
              onKeyDown={(e) => onKeyDown(e, i)}
            >
              {t.label} <span className={styles.count}>{count}</span>
            </button>
          );
        })}
      </div>
      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className={`${styles.panel} stagger`} key={tab}>
        <p className="muted">{TABS.find((t) => t.id === tab)?.hint}</p>
        {visible.length === 0 ? (
          <p>Nothing to change here for your household today. 🎉</p>
        ) : (
          visible.map((a) => (
            <ActionCard
              key={a.id}
              action={a}
              explanation={narrative.action_explanations[a.id]}
              priority={priority.has(a.id)}
              selected={selected.has(a.id)}
              onToggle={onToggle}
            />
          ))
        )}
      </div>
    </section>
  );
}
