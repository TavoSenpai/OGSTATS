import type {
  CapturePicksResponse,
  HealthResponse,
  LeagueItem,
  MatchPredictionsParams,
  MatchPredictionsResponse,
  NbaGamesParams,
  NbaGamesResponse,
  PicksReportParams,
  PicksReportResponse,
  PlayerLeadersParams,
  PlayerLeadersResponse,
  SettlePicksResponse,
  SimulateCustomRequest,
  SimulateCustomResponse,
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
  return apiFetch<MatchPredictionsResponse>("/api/matches/predictions", {
    params: params ? { ...params } : undefined,
    signal,
    withTz: true,
  });
}

export function getNbaGames(
  params?: NbaGamesParams,
  signal?: AbortSignal
): Promise<NbaGamesResponse> {
  return apiFetch<NbaGamesResponse>("/api/nba/games", {
    params: params ? { ...params } : undefined,
    signal,
    withTz: true,
  });
}

export function getPlayerLeaders(
  params?: PlayerLeadersParams,
  signal?: AbortSignal
): Promise<PlayerLeadersResponse> {
  return apiFetch<PlayerLeadersResponse>("/api/players/leaders", {
    params: params ? { ...params } : undefined,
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
