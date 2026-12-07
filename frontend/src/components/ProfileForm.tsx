import type { FormEvent, ReactNode } from "react";
import { useId } from "react";
import type { HouseholdProfile, Location } from "../api/types";
import { LANGUAGES, hourLabel } from "../lib/format";
import { LocationSearch } from "./LocationSearch";
import styles from "./ProfileForm.module.css";
import { Icon } from "./ui/Icon";
import { Spinner } from "./ui/Loaders";

interface Props {
  profile: HouseholdProfile;
  location: Location | null;
  language: string;
  busy: boolean;
  onProfile: (p: HouseholdProfile) => void;
  onLocation: (l: Location) => void;
  onLanguage: (l: string) => void;
  onSubmit: () => void;
}

const COMMUTE = [
  ["two_wheeler", "Two-wheeler"],
  ["car", "Car"],
  ["auto_rickshaw", "Auto-rickshaw"],
  ["bus", "Bus"],
  ["metro", "Metro"],
  ["walk", "Walk"],
  ["cycle", "Cycle"],
  ["wfh", "Work/study from home"],
] as const;

const HOME = [
  ["one_room", "Single room"],
  ["1bhk", "1 BHK"],
  ["2bhk", "2 BHK"],
  ["3bhk", "3 BHK+"],
  ["house", "Independent house"],
] as const;

const HEATING = [
  ["none", "No heater"],
  ["electric", "Electric heater"],
  ["coal_or_wood", "Coal / wood (angithi)"],
  ["kerosene", "Kerosene heater"],
] as const;

const COOKING = [
  ["lpg", "LPG"],
  ["png", "Piped gas"],
  ["induction", "Induction / electric"],
  ["biomass", "Wood / dung (chulha)"],
] as const;

const HOURS = Array.from({ length: 24 }, (_, h) => h);

function Select<T extends string | number>(props: {
  label: string;
  value: T;
  options: readonly (readonly [T, string])[];
  onChange: (v: T) => void;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{props.label}</label>
      <select
        id={id}
        className="input"
        value={String(props.value)}
        onChange={(e) => {
          const raw = e.target.value;
          const match = props.options.find(([v]) => String(v) === raw);
          if (match) props.onChange(match[0]);
        }}
      >
        {props.options.map(([v, text]) => (
          <option key={String(v)} value={String(v)}>
            {text}
          </option>
        ))}
      </select>
    </div>
  );
}

function NumberField(props: {
  label: string;
  value: number;
  min: number;
  max: number;
  step?: number;
  suffix?: string;
  onChange: (v: number) => void;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>
        {props.label}
        {props.suffix && <span className="visually-hidden"> ({props.suffix})</span>}
      </label>
      <input
        id={id}
        className="input"
        type="number"
        inputMode="decimal"
        min={props.min}
        max={props.max}
        step={props.step ?? 1}
        value={props.value}
        onChange={(e) => {
          const v = Number(e.target.value);
          if (!Number.isNaN(v)) props.onChange(Math.min(props.max, Math.max(props.min, v)));
        }}
      />
    </div>
  );
}

function Toggle(props: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className={styles.toggle}>
      <input
        type="checkbox"
        checked={props.checked}
        onChange={(e) => props.onChange(e.target.checked)}
      />
      <span>{props.label}</span>
    </label>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className={styles.group}>
      <legend>{title}</legend>
      <div className={styles.grid}>{children}</div>
    </fieldset>
  );
}

export function ProfileForm(p: Props) {
  const set = <K extends keyof HouseholdProfile>(key: K, v: HouseholdProfile[K]) =>
    p.onProfile({ ...p.profile, [key]: v });
  const hourOptions = HOURS.map((h) => [h, hourLabel(h)] as const);
  const commuting = p.profile.commute_mode !== "wfh";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (p.location) p.onSubmit();
  };

  return (
    <form className={`card ${styles.form}`} onSubmit={submit} aria-labelledby="profile-title">
      <div>
        <h2 id="profile-title">Tell us about your household</h2>
        <p className="muted">
          We use this only to tailor your plan. It is stored in this browser, not on a server.
        </p>
      </div>

      <LocationSearch value={p.location} onChange={p.onLocation} />

      <Group title="Who lives here">
        <NumberField label="Adults" value={p.profile.adults} min={1} max={12} onChange={(v) => set("adults", v)} />
        <NumberField label="Children (under 14)" value={p.profile.children} min={0} max={12} onChange={(v) => set("children", v)} />
        <NumberField label="Elderly (65+)" value={p.profile.elderly} min={0} max={12} onChange={(v) => set("elderly", v)} />
        <div className={styles.toggles}>
          <Toggle label="Someone has asthma, COPD or heart disease" checked={p.profile.respiratory_condition} onChange={(v) => set("respiratory_condition", v)} />
          <Toggle label="Someone is pregnant" checked={p.profile.pregnant} onChange={(v) => set("pregnant", v)} />
        </div>
        {p.profile.children > 0 && (
          <>
            <NumberField label="Children's outdoor play (min/day)" value={p.profile.child_play_minutes} min={0} max={300} step={15} onChange={(v) => set("child_play_minutes", v)} />
            {p.profile.child_play_minutes > 0 && (
              <Select label="Kids usually play at" value={p.profile.child_play_hour} options={hourOptions} onChange={(v) => set("child_play_hour", v)} />
            )}
            <div className={styles.toggles}>
              <Toggle label="Children go to school (08:00–14:00)" checked={p.profile.children_attend_school} onChange={(v) => set("children_attend_school", v)} />
            </div>
          </>
        )}
        {p.profile.elderly > 0 && (
          <>
            <NumberField label="Elderly's daily walk (min)" value={p.profile.elderly_walk_minutes} min={0} max={240} step={5} onChange={(v) => set("elderly_walk_minutes", v)} />
            {p.profile.elderly_walk_minutes > 0 && (
              <Select label="They usually walk at" value={p.profile.elderly_walk_hour} options={hourOptions} onChange={(v) => set("elderly_walk_hour", v)} />
            )}
          </>
        )}
      </Group>

      <Group title="Your home">
        <Select label="Home size" value={p.profile.home_size} options={HOME} onChange={(v) => set("home_size", v)} />
        <Select label="Winter heating" value={p.profile.heating_fuel} options={HEATING} onChange={(v) => set("heating_fuel", v)} />
        <Select label="Cooking fuel" value={p.profile.cooking_fuel} options={COOKING} onChange={(v) => set("cooking_fuel", v)} />
        <Select label="We usually open windows at" value={p.profile.window_opening_hour} options={hourOptions} onChange={(v) => set("window_opening_hour", v)} />
        <Select
          label="Budget for changes"
          value={p.profile.budget}
          options={[["low", "Tight"], ["medium", "Moderate"], ["high", "Comfortable"]] as const}
          onChange={(v) => set("budget", v)}
        />
        <div className={styles.toggles}>
          <Toggle label="We own an air purifier" checked={p.profile.has_air_purifier} onChange={(v) => set("has_air_purifier", v)} />
          <Toggle label="Kitchen has an exhaust fan or chimney" checked={p.profile.has_kitchen_exhaust} onChange={(v) => set("has_kitchen_exhaust", v)} />
          <Toggle label="We burn incense or mosquito coils" checked={p.profile.burns_incense_or_coils} onChange={(v) => set("burns_incense_or_coils", v)} />
          <Toggle label="Leaves or waste get burned near us" checked={p.profile.burns_waste_or_leaves} onChange={(v) => set("burns_waste_or_leaves", v)} />
        </div>
      </Group>

      <Group title="Daily routine">
        <Select label="Main commute" value={p.profile.commute_mode} options={COMMUTE} onChange={(v) => set("commute_mode", v)} />
        {commuting && (
          <>
            <NumberField label="Distance one way (km)" suffix="kilometres" value={p.profile.commute_km_one_way} min={0} max={150} step={0.5} onChange={(v) => set("commute_km_one_way", v)} />
            <Select label="Usually leave at" value={p.profile.commute_departure_hour} options={hourOptions} onChange={(v) => set("commute_departure_hour", v)} />
            {p.profile.adults > 1 && (
              <NumberField label="Adults who commute" value={Math.min(p.profile.commuting_adults, p.profile.adults)} min={0} max={p.profile.adults} onChange={(v) => set("commuting_adults", v)} />
            )}
          </>
        )}
        <NumberField label="Outdoor exercise / play (min/day)" value={p.profile.outdoor_exercise_minutes} min={0} max={300} step={5} onChange={(v) => set("outdoor_exercise_minutes", v)} />
        {p.profile.outdoor_exercise_minutes > 0 && (
          <Select label="Usually at" value={p.profile.exercise_hour} options={hourOptions} onChange={(v) => set("exercise_hour", v)} />
        )}
      </Group>

      <div className={styles.footer}>
        <Select
          label="Plan language"
          value={p.language}
          options={LANGUAGES.map((l) => [l, l] as const)}
          onChange={p.onLanguage}
        />
        <button className="btn btn-lg" type="submit" disabled={!p.location || p.busy}>
          {p.busy ? <Spinner size={18} /> : <Icon name="sparkles" size={18} />}
          {p.busy ? "Building your plan…" : "Build my clean-air plan"}
        </button>
      </div>
    </form>
  );
}
