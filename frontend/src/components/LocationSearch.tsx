import { useEffect, useId, useState } from "react";
import { api } from "../api/client";
import type { Location } from "../api/types";
import styles from "./LocationSearch.module.css";

interface Props {
  value: Location | null;
  onChange: (location: Location) => void;
}

const describe = (l: Location) => [l.name, l.admin, l.country].filter(Boolean).join(", ");

export function LocationSearch({ value, onChange }: Props) {
  const [query, setQuery] = useState(value ? describe(value) : "");
  const [results, setResults] = useState<Location[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [locating, setLocating] = useState(false);
  const listId = useId();
  const inputId = useId();

  const q = query.trim();
  const searching = q.length >= 2 && !(value && q === describe(value));
  const visible = searching ? results : [];

  useEffect(() => {
    if (!searching) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      api
        .geocode(q, ctrl.signal)
        .then((r) => {
          setResults(r);
          setError(r.length ? null : "No matching places found.");
        })
        .catch((e: unknown) => {
          if ((e as Error).name !== "AbortError") setError((e as Error).message);
        });
    }, 300);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [q, searching]);

  const pick = (l: Location) => {
    onChange(l);
    setQuery(describe(l));
    setResults([]);
    setError(null);
  };

  const useMyLocation = () => {
    if (!("geolocation" in navigator)) {
      setError("Your browser does not support location access.");
      return;
    }
    setLocating(true);
    setError(null);
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const latitude = Number(pos.coords.latitude.toFixed(3));
        const longitude = Number(pos.coords.longitude.toFixed(3));
        try {
          // Coordinates -> city name (city-level only; the server rounds to ~1 km).
          const place = await api.reverseGeocode(latitude, longitude);
          pick({ ...place, latitude, longitude });
        } catch {
          // Still usable: air data only needs coordinates.
          pick({ name: "My location", latitude, longitude });
        } finally {
          setLocating(false);
        }
      },
      () => {
        setLocating(false);
        setError("Location permission was denied. Search for your city instead.");
      },
      { timeout: 10000 },
    );
  };

  return (
    <div className={styles.wrap}>
      <div className="field">
        <label htmlFor={inputId}>Your city or locality</label>
        <div className={styles.row}>
          <input
            id={inputId}
            className="input"
            type="search"
            autoComplete="off"
            placeholder="e.g. Delhi, Lahore, Kanpur…"
            value={query}
            maxLength={80}
            onChange={(e) => setQuery(e.target.value)}
            role="combobox"
            aria-expanded={visible.length > 0}
            aria-controls={listId}
            aria-autocomplete="list"
          />
          <button type="button" className="btn btn-ghost" onClick={useMyLocation} disabled={locating}>
            {locating ? "Finding your city…" : "Use my location"}
          </button>
        </div>
      </div>
      {visible.length > 0 && (
        <ul id={listId} role="listbox" className={styles.list} aria-label="Matching places">
          {visible.map((r) => (
            <li key={`${r.latitude},${r.longitude}`} role="option" aria-selected={false}>
              <button type="button" className={styles.option} onClick={() => pick(r)}>
                {describe(r)}
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p className="error-text" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
