import { ApiRequestOptions, NomadGridApiClient } from "@nomadgrid/api-client";

export const apiClient = new NomadGridApiClient(
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000",
);

export function browserAuthOptions(signal?: AbortSignal): ApiRequestOptions {
  if (typeof window === "undefined" || process.env.NEXT_PUBLIC_PILOT_DEV_AUTH !== "true") {
    return { signal };
  }

  const subject = window.localStorage.getItem("nomadgrid-pilot-subject")?.trim();
  if (!subject) return { signal };
  const normalized = subject.toLowerCase().replace(/[^a-z0-9-]/g, "-");
  return {
    signal,
    headers: {
      "X-Dev-Auth-Subject": normalized,
      "X-Dev-Auth-Email": `${normalized}@pilot.local`,
    },
  };
}

export function getApiErrorMessage(reason: unknown, fallback: string) {
  if (reason instanceof Error && reason.message) return reason.message;
  return fallback;
}
