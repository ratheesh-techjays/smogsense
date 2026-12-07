import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { CombinedImpact, HouseholdProfile, Location } from "../api/types";

interface State {
  data: CombinedImpact | null;
  loading: boolean;
  error: string | null;
}

export interface ImpactSeed {
  key: string; // selection the seed was computed for
  data: CombinedImpact;
}

const keyOf = (ids: string[]) => [...ids].sort().join(",");

/**
 * Debounced, abortable recomputation of the combined impact of the selected actions.
 * `seed` holds the result already fetched while the plan was loading, so the dashboard
 * shows complete numbers immediately instead of fetching them again.
 */
export function useCombinedImpact(
  location: Location | null,
  profile: HouseholdProfile,
  selected: string[],
  seed: ImpactSeed | null = null,
): State {
  const [state, setState] = useState<State>({
    data: seed?.data ?? null,
    loading: false,
    error: null,
  });
  const key = keyOf(selected);
  const seeded = seed !== null && seed.key === key;

  useEffect(() => {
    if (!location || selected.length === 0 || seeded) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      setState((s) => ({ ...s, loading: true }));
      api
        .impact(location, profile, selected, ctrl.signal)
        .then((data) => setState({ data, loading: false, error: null }))
        .catch((e: unknown) => {
          if ((e as Error).name !== "AbortError")
            setState((s) => ({ ...s, loading: false, error: (e as Error).message }));
        });
    }, 250);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `key` captures `selected`
  }, [location, profile, key, seeded]);

  if (selected.length === 0) return { data: null, loading: false, error: null };
  if (seeded) return { data: seed.data, loading: false, error: null };
  return state;
}

export { keyOf as impactKey };
