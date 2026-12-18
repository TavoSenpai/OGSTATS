import type {
  AIPickSelectRequest,
  AIPickSelectResponse,
  AuthMeResponse,
  AuthUser,
  CapturePicksResponse,
  CustomParlayBuildRequest,
  CustomParlayBuildResponse,
  HealthResponse,
  LeagueItem,
  MatchPredictionsParams,
  MatchPredictionsResponse,
  NbaGamesParams,
  NbaGamesResponse,
  PastMatchStatsResponse,
  PicksReportParams,
  PicksReportResponse,
  PlayerLeadersParams,
  PlayerLeadersResponse,
  SettlePicksResponse,
  SimulateCustomRequest,
  SimulateCustomResponse,
  UserTrackerResponse,
  WelcomeOverviewParams,
  WelcomeOverviewResponse,
} from "../types/api";

const RAW_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";
const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getUserTimeZone(): string {
  try {
    const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
    return tz && tz.trim().length > 0 ? tz : "UTC";
  } catch {
    return "UTC";
  }
}

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

export function getTodayIsoInUserTz(tz: string = getUserTimeZone()): string {
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: tz,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(new Date());
    const year = parts.find((p) => p.type === "year")?.value;
    const month = parts.find((p) => p.type === "month")?.value;
    const day = parts.find((p) => p.type === "day")?.value;
    if (year && month && day) {
      return `${year}-${month}-${day}`;
    }
  } catch {
    // Fallback to UTC ISO date below
  }
  return new Date().toISOString().slice(0, 10);
}

export function normalizeIsoDateParam(value?: string): string | undefined {
  if (value === undefined || value === null) {
    return undefined;
  }
  const trimmed = value.trim();
  if (!trimmed) {
    return undefined;
  }
  if (!ISO_DATE_RE.test(trimmed)) {
    throw new ApiError(
      422,
      `Formato de fecha inválido (${trimmed}). Se requiere YYYY-MM-DD.`
    );
  }
  const [year, month, day] = trimmed.split("-").map(Number);
  const check = new Date(Date.UTC(year, month - 1, day));
  if (
    check.getUTCFullYear() !== year ||
    check.getUTCMonth() !== month - 1 ||
    check.getUTCDate() !== day
  ) {
    throw new ApiError(422, `Fecha inválida (${trimmed}).`);
  }
  return trimmed;
}

function normalizeDateRangeParams(params?: {
  from_date?: string;
  to_date?: string;
}): { from_date?: string; to_date?: string } {
  const from_date = normalizeIsoDateParam(params?.from_date);
  const to_date = normalizeIsoDateParam(params?.to_date);
  if (from_date && to_date && to_date < from_date) {
    throw new ApiError(
      422,
      "Rango de fechas inválido: to_date no puede ser menor que from_date."
    );
  }
  return { from_date, to_date };
}

export type QueryParamValue = string | number | boolean | null | undefined;

export interface ApiFetchOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  params?: Record<string, QueryParamValue>;
  body?: unknown;
  headers?: Record<string, string>;
  signal?: AbortSignal;
  withTz?: boolean;
}

function buildUrl(
  path: string,
  params?: Record<string, QueryParamValue>,
  withTz?: boolean
): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const searchParams = new URLSearchParams();

  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== null) {
        searchParams.set(key, String(value));
      }
    }
  }

  if (withTz && !searchParams.has("tz")) {
    searchParams.set("tz", getUserTimeZone());
  }

  const query = searchParams.toString();
  return `${API_BASE_URL}${normalizedPath}${query ? `?${query}` : ""}`;
}

export async function apiFetch<T>(
  path: string,
  options: ApiFetchOptions = {}
): Promise<T> {
  const {
    method = "GET",
    params,
    body,
    headers: customHeaders,
    signal,
    withTz = false,
  } = options;
  const url = buildUrl(path, params, withTz);

  const headers: Record<string, string> = {
    Accept: "application/json",
    ...customHeaders,
  };

  let serializedBody: string | undefined;
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    serializedBody = JSON.stringify(body);
  }

  const response = await fetch(url, {
    method,
    headers,
    body: serializedBody,
    credentials: "include",
    signal,
  });

  if (!response.ok) {
    let detail: unknown = null;
    let message = `Error HTTP ${response.status}`;

    try {
      const parsed: unknown = await response.json();
      if (
        parsed !== null &&
        typeof parsed === "object" &&
        "detail" in parsed
      ) {
        detail = (parsed as { detail: unknown }).detail;
        if (typeof detail === "string" && detail.trim().length > 0) {
          message = detail;
        }
      }
    } catch {
      // Ignore JSON parse errors on non-JSON error responses
    }

    throw new ApiError(response.status, message, detail);
  }

  return (await response.json()) as T;
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/api/health", { signal });
}

export function getLeagues(signal?: AbortSignal): Promise<LeagueItem[]> {
  return apiFetch<LeagueItem[]>("/api/leagues", { signal });
}

export function getWelcomeOverview(
  params?: WelcomeOverviewParams,
  signal?: AbortSignal
): Promise<WelcomeOverviewResponse> {
  return apiFetch<WelcomeOverviewResponse>("/api/overview/welcome", {
    params: params ? { ...params } : undefined,
    signal,
    withTz: true,
  });
}

export function getMatchPredictions(
  params?: MatchPredictionsParams,
  signal?: AbortSignal
): Promise<MatchPredictionsResponse> {
  const normalizedDates = normalizeDateRangeParams(params);
  return apiFetch<MatchPredictionsResponse>("/api/matches/predictions", {
    params: params ? { ...params, ...normalizedDates } : undefined,
    signal,
    withTz: true,
  });
}

export function getNbaGames(
  params?: NbaGamesParams,
  signal?: AbortSignal
): Promise<NbaGamesResponse> {
  const normalizedDates = normalizeDateRangeParams(params);
  return apiFetch<NbaGamesResponse>("/api/nba/games", {
    params: params ? { ...params, ...normalizedDates } : undefined,
    signal,
    withTz: true,
  });
}

export function getPlayerLeaders(
  params?: PlayerLeadersParams,
  signal?: AbortSignal
): Promise<PlayerLeadersResponse> {
  const normalizedDates = normalizeDateRangeParams(params);
  return apiFetch<PlayerLeadersResponse>("/api/players/leaders", {
    params: params ? { ...params, ...normalizedDates } : undefined,
    signal,
    withTz: true,
  });
}

export function simulateMatch(
  body: SimulateCustomRequest,
  signal?: AbortSignal
): Promise<SimulateCustomResponse> {
  return apiFetch<SimulateCustomResponse>("/api/simulate", {
    method: "POST",
    body,
    signal,
  });
}

export function getPicksReport(
  params?: PicksReportParams,
  signal?: AbortSignal
): Promise<PicksReportResponse> {
  return apiFetch<PicksReportResponse>("/api/reports/picks", {
    params: params ? { ...params } : undefined,
    signal,
  });
}

export function captureTodayPicks(
  adminToken: string,
  signal?: AbortSignal
): Promise<CapturePicksResponse> {
  return apiFetch<CapturePicksResponse>("/api/reports/capture", {
    method: "POST",
    headers: { "X-Admin-Token": adminToken },
    signal,
  });
}

export function settlePendingPicks(
  adminToken: string,
  signal?: AbortSignal
): Promise<SettlePicksResponse> {
  return apiFetch<SettlePicksResponse>("/api/reports/settle", {
    method: "POST",
    headers: { "X-Admin-Token": adminToken },
    signal,
  });
}

export function getUserTracker(
  signal?: AbortSignal
): Promise<UserTrackerResponse> {
  return apiFetch<UserTrackerResponse>("/api/reports/tracker", { signal });
}

export function addUserTrackerBet(body: {
  sport: string;
  league: string;
  match_id: number;
  home_team: string;
  away_team: string;
  match_date: string;
  category: string;
  market: string;
  selection: string;
  user_odd: number;
  stake_units?: number;
  pick_key?: string | null;
  spec?: Record<string, unknown> | null;
}): Promise<{ id: number; ok: boolean }> {
  return apiFetch<{ id: number; ok: boolean }>("/api/reports/tracker", {
    method: "POST",
    body,
  });
}

export function settleUserTrackerBet(
  betId: number,
  body: { status: "won" | "lost" | "void"; closing_odd?: number }
): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>(`/api/reports/tracker/${betId}`, {
    method: "PATCH",
    body,
  });
}

export function deleteUserTrackerBet(betId: number): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>(`/api/reports/tracker/${betId}`, {
    method: "DELETE",
  });
}

export function getAuthMe(signal?: AbortSignal): Promise<AuthMeResponse> {
  return apiFetch<AuthMeResponse>("/api/auth/me", { signal });
}

export function loginWithGoogle(
  credential: string
): Promise<{ ok: boolean; user: AuthUser }> {
  return apiFetch<{ ok: boolean; user: AuthUser }>("/api/auth/google", {
    method: "POST",
    body: { credential },
  });
}

export function logoutSession(): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>("/api/auth/logout", {
    method: "POST",
  });
}

export function buildCustomParlay(
  body: CustomParlayBuildRequest
): Promise<CustomParlayBuildResponse> {
  return apiFetch<CustomParlayBuildResponse>("/api/parlays/build", {
    method: "POST",
    body,
    withTz: true,
  });
}

export function addUserTrackerParlay(body: {
  title: string;
  stake_units: number;
  legs: Array<{
    sport: string;
    league: string;
    match_id: number;
    home_team: string;
    away_team: string;
    match_date: string;
    category: string;
    market: string;
    selection: string;
    user_odd: number;
    pick_key?: string | null;
    spec?: Record<string, unknown> | null;
  }>;
}): Promise<{ parlay_group_id: string; ids: number[]; ok: boolean }> {
  return apiFetch<{ parlay_group_id: string; ids: number[]; ok: boolean }>(
    "/api/reports/tracker/parlay",
    {
      method: "POST",
      body,
    }
  );
}

export function deleteUserTrackerParlay(
  parlayGroupId: string
): Promise<{ ok: boolean }> {
  return apiFetch<{ ok: boolean }>(
    `/api/reports/tracker/parlay/${encodeURIComponent(parlayGroupId)}`,
    {
      method: "DELETE",
    }
  );
}

export function getPastMatchStats(
  matchId: string | number,
  leagueCode?: string,
  signal?: AbortSignal
): Promise<PastMatchStatsResponse> {
  return apiFetch<PastMatchStatsResponse>(
    `/api/matches/${encodeURIComponent(String(matchId))}/stats`,
    {
      params: leagueCode ? { league_code: leagueCode } : undefined,
      signal,
    }
  );
}

export function aiSelectPicks(
  body: AIPickSelectRequest,
  signal?: AbortSignal
): Promise<AIPickSelectResponse> {
  return apiFetch<AIPickSelectResponse>("/api/picks/ai-select", {
    method: "POST",
    body: { ...body, tz: getUserTimeZone() },
    signal: signal instanceof AbortSignal ? signal : undefined,
  });
}
