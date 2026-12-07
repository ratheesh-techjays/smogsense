import type { CSSProperties } from "react";
import { Icon } from "./Icon";
import styles from "./Loaders.module.css";

export function Spinner({ size = 18, label }: { size?: number; label?: string }) {
  return (
    <span className={styles.spinner} style={{ width: size, height: size }} role={label ? "status" : undefined}>
      {label && <span className="visually-hidden">{label}</span>}
    </span>
  );
}

export function Skeleton({
  width = "100%",
  height = 16,
  radius,
  style,
}: {
  width?: string | number;
  height?: string | number;
  radius?: string;
  style?: CSSProperties;
}) {
  return (
    <span
      className={styles.skeleton}
      style={{ width, height, borderRadius: radius, ...style }}
      aria-hidden="true"
    />
  );
}

export function TypingDots({ label = "Thinking" }: { label?: string }) {
  return (
    <span className={styles.dots} role="status">
      <span />
      <span />
      <span />
      <span className="visually-hidden">{label}…</span>
    </span>
  );
}

export interface Step {
  id: string;
  label: string;
  detail: string;
}

/** Real progress: each step is marked done when the matching request actually finishes. */
export function ProgressSteps({ steps, current }: { steps: Step[]; current: number }) {
  return (
    <ol className={styles.steps} aria-label="Progress">
      {steps.map((s, i) => {
        const state = i < current ? "done" : i === current ? "active" : "todo";
        return (
          <li key={s.id} className={styles.step} data-state={state} aria-current={state === "active" ? "step" : undefined}>
            <span className={styles.stepIcon} aria-hidden="true">
              {state === "done" ? <Icon name="check" size={16} /> : state === "active" ? <Spinner size={16} /> : i + 1}
            </span>
            <span>
              <span className={styles.stepLabel}>{s.label}</span>
              <span className={styles.stepDetail}>{s.detail}</span>
            </span>
            <span className="visually-hidden">
              {state === "done" ? "completed" : state === "active" ? "in progress" : "pending"}
            </span>
          </li>
        );
      })}
    </ol>
  );
}
