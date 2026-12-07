import type {
  AirReport,
  ChatResponse,
  CombinedImpact,
  HouseholdProfile,
  Location,
  PlanResponse,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    signal,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    let message = "Something went wrong. Please try again.";
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  return (await res.json()) as T;
}

const post = <T>(path: string, body: unknown, signal?: AbortSignal) =>
  request<T>(path, { method: "POST", body: JSON.stringify(body) }, signal);

export const api = {
  geocode: (q: string, signal?: AbortSignal) =>
    request<Location[]>(`/geocode?q=${encodeURIComponent(q)}`, undefined, signal),

  reverseGeocode: (lat: number, lon: number, signal?: AbortSignal) =>
    request<Location>(`/reverse-geocode?lat=${lat}&lon=${lon}`, undefined, signal),

  conditions: (location: Location, signal?: AbortSignal) =>
    post<AirReport>("/conditions", location, signal),

  plan: (location: Location, profile: HouseholdProfile, language: string, signal?: AbortSignal) =>
    post<PlanResponse>("/plan", { location, profile, language }, signal),

  impact: (
    location: Location,
    profile: HouseholdProfile,
    actionIds: string[],
    signal?: AbortSignal,
  ) => post<CombinedImpact>("/impact", { location, profile, action_ids: actionIds }, signal),

  chat: (
    message: string,
    sessionId: string | null,
    location: Location,
    profile: HouseholdProfile,
    language: string,
  ) =>
    post<ChatResponse>("/chat", {
      message,
      session_id: sessionId,
      location,
      profile,
      language,
    }),
};
