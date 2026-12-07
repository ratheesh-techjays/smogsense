import { useCallback, useMemo, useRef, useState } from "react";
import { api } from "./api/client";
import {
  DEFAULT_PROFILE,
  type HouseholdProfile,
  type Location,
  type PlanResponse,
} from "./api/types";
import { ActionsBoard } from "./components/ActionsBoard";
import { AqiHero } from "./components/AqiHero";
import { ChatPanel } from "./components/ChatPanel";
import { FamilyExposure } from "./components/FamilyExposure";
import { HourlyChart } from "./components/HourlyChart";
import { ImpactSummary } from "./components/ImpactSummary";
import { PlanOverview } from "./components/PlanOverview";
import { ProfileForm } from "./components/ProfileForm";
import { Icon } from "./components/ui/Icon";
import { PlanLoader } from "./components/PlanLoader";
import type { Step } from "./components/ui/Loaders";
import { impactKey, useCombinedImpact, type ImpactSeed } from "./hooks/useCombinedImpact";
import { usePersistentState, usePersistentValue } from "./hooks/usePersistentState";
import styles from "./App.module.css";

type Phase = "form" | "loading" | "ready";

const STEPS: Step[] = [
  { id: "air", label: "Fetching live air quality", detail: "Hourly PM2.5, PM10, wind and temperature" },
  {
    id: "model",
    label: "Simulating your family's day",
    detail: "15-minute indoor and outdoor exposure for each member, and the impact of each action",
  },
  { id: "plan", label: "Writing your personal plan", detail: "Gemini explains the numbers in plain language" },
  { id: "impact", label: "Adding up your impact", detail: "Combining the top picks without double counting" },
];

export default function App() {
  const [profile, setProfile] = usePersistentState<HouseholdProfile>("ss.profile", DEFAULT_PROFILE);
  const [location, setLocation] = usePersistentValue<Location | null>("ss.location", null);
  const [language, setLanguage] = usePersistentValue<string>("ss.language", "English");
  const [phase, setPhase] = useState<Phase>("form");
  const [step, setStep] = useState(0);
  const [seed, setSeed] = useState<ImpactSeed | null>(null);
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [planProfile, setPlanProfile] = useState<HouseholdProfile>(profile);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const buildPlan = useCallback(async () => {
    if (!location) return;
    abortRef.current?.abort();
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setPhase("loading");
    window.scrollTo({ top: 0, behavior: "smooth" });
    setStep(0);
    setError(null);
    try {
      // Everything is fetched before the dashboard renders, so it appears complete at once.
      await api.conditions(location, ctrl.signal); // warms the server cache; fails fast
      setStep(1);
      // The model itself runs in milliseconds; the indicator advances while Gemini writes.
      const modelTimer = setTimeout(() => setStep(2), 700);
      const res = await api.plan(location, profile, language, ctrl.signal);
      clearTimeout(modelTimer);
      setStep(3);
      const picks = res.narrative.priority_action_ids;
      let initial: ImpactSeed | null = null;
      if (picks.length) {
        try {
          const data = await api.impact(location, profile, picks, ctrl.signal);
          initial = { key: impactKey(picks), data };
        } catch (err) {
          if ((err as Error).name === "AbortError") throw err;
          // Non-fatal: the impact panel will retry on its own.
        }
      }
      setStep(STEPS.length);
      setPlan(res);
      setSeed(initial);
      setPlanProfile(profile);
      setSelected(new Set(picks));
      setPhase("ready");
      requestAnimationFrame(() => document.getElementById("main")?.focus());
    } catch (e) {
      if ((e as Error).name === "AbortError") return;
      setError((e as Error).message);
      setPhase(plan ? "ready" : "form");
    }
  }, [location, profile, language, plan]);

  const toggle = useCallback((id: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const selectedList = useMemo(() => [...selected], [selected]);
  const combined = useCombinedImpact(
    phase === "ready" ? location : null,
    planProfile,
    selectedList,
    seed,
  );

  return (
    <>
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <header className={styles.header}>
        <div className={styles.brand}>
          <span className={styles.logo} aria-hidden="true">
            <Icon name="lungs" size={26} />
          </span>
          <div>
            <h1>SmogSense</h1>
            <p className="muted">Your family's clean-air coach for smog season</p>
          </div>
        </div>
        {phase === "ready" && (
          <button className="btn btn-ghost" type="button" onClick={() => setPhase("form")}>
            <Icon name="edit" size={16} /> Edit household
          </button>
        )}
      </header>

      <main id="main" tabIndex={-1} className={styles.main}>
        {error && (
          <div className={styles.banner} role="alert">
            <Icon name="alert" />
            <p>{error}</p>
            <button className="btn btn-ghost" type="button" onClick={buildPlan}>
              <Icon name="refresh" size={16} /> Try again
            </button>
          </div>
        )}

        {phase === "form" && (
          <>
            {!plan && (
              <section className={`${styles.landing} fade-up`} aria-labelledby="landing-title">
                <div>
                  <p className={styles.eyebrow}>Winter smog season</p>
                  <h2 id="landing-title">Breathe easier, starting today.</h2>
                  <p className={styles.lede}>
                    Live air forecasts plus a model of your family's day give you a plan that cuts
                    what you breathe, with the impact of every choice shown in numbers.
                  </p>
                </div>
                <ul className={`${styles.features} stagger`}>
                  <li>
                    <Icon name="clock" /> <span><strong>Hour-by-hour timing.</strong> When to go out, air the home and exercise.</span>
                  </li>
                  <li>
                    <Icon name="home" /> <span><strong>Indoor air fixes.</strong> Purifiers, DIY filters, smoke-free habits.</span>
                  </li>
                  <li>
                    <Icon name="leaf" /> <span><strong>Greener swaps.</strong> Lower what your family adds to the smog.</span>
                  </li>
                </ul>
              </section>
            )}
            <ProfileForm
              profile={profile}
              location={location}
              language={language}
              busy={false}
              onProfile={setProfile}
              onLocation={setLocation}
              onLanguage={setLanguage}
              onSubmit={buildPlan}
            />
          </>
        )}

        {phase === "loading" && <PlanLoader steps={STEPS} current={step} place={location?.name} />}

        {phase === "ready" && plan && location && (
          <div className={`${styles.dashboard} stagger`}>
            <AqiHero report={plan.report} baseline={plan.baseline} />
            <div className={styles.columns}>
              <div className={styles.stack}>
                <PlanOverview
                  narrative={plan.narrative}
                  generatedBy={plan.generated_by}
                  groundingFixes={plan.grounding_fixes}
                />
                <HourlyChart
                  report={plan.report}
                  indoor={plan.baseline.indoor_hourly}
                  indoorAfter={combined.data?.after.indoor_hourly}
                />
                <FamilyExposure
                  baseline={plan.baseline}
                  after={combined.data?.after}
                  loading={combined.loading}
                />
                <ActionsBoard
                  actions={plan.actions}
                  narrative={plan.narrative}
                  selected={selected}
                  onToggle={toggle}
                />
              </div>
              <aside className={styles.side} aria-label="Impact and assistant">
                <ImpactSummary
                  data={combined.data}
                  loading={combined.loading}
                  error={combined.error}
                  selectedCount={selected.size}
                />
                <ChatPanel location={location} profile={planProfile} language={language} />
              </aside>
            </div>
          </div>
        )}
      </main>

      <footer className={styles.footer}>
        <p>
          Estimates are for guidance only and are not medical advice. If anyone is breathless or has
          chest pain, seek medical care.
        </p>
      </footer>
    </>
  );
}
