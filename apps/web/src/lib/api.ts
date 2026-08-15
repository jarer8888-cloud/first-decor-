/**
 * Server-side API access.
 *
 * Server components call the API directly over the internal URL and forward the
 * caller's session cookie. The browser never uses this module — it goes through the
 * Next.js rewrite so cookies stay same-origin.
 */
import { cookies } from "next/headers";

const API_URL = process.env.API_INTERNAL_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: unknown,
  ) {
    super(typeof detail === "string" ? detail : `API error ${status}`);
  }
}

export class UnauthenticatedError extends ApiError {
  constructor(detail: unknown = "Authentication required") {
    super(401, detail);
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const cookieStore = await cookies();
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...init.headers,
      cookie: cookieStore.toString(),
    },
    // Customs data must never be served from a stale cache.
    cache: "no-store",
  });

  if (response.status === 401) {
    throw new UnauthenticatedError();
  }
  if (!response.ok) {
    let detail: unknown;
    try {
      detail = (await response.json()).detail;
    } catch {
      detail = await response.text();
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string) => request<T>(path),
};

// --- Response shapes (mirror app/schemas.py) ---------------------------------

export type MemberRole = "owner" | "analyst" | "viewer";

export type Session = {
  user: { id: string; email: string; full_name: string; preferred_locale: string };
  organization: { id: string; name: string; slug: string; default_locale: string };
  role: MemberRole;
};

export type Country = {
  alpha2: string;
  alpha3: string;
  name_en: string;
  name_ar: string;
  is_supported_destination: boolean;
};

export type CaseStatus =
  | "draft"
  | "collecting_documents"
  | "under_analysis"
  | "reviewed"
  | "closed";

export type DocumentKind =
  | "commercial_invoice"
  | "packing_list"
  | "bill_of_lading"
  | "certificate_of_origin"
  | "product_catalog"
  | "technical_datasheet"
  | "other";

export type DocumentStatus = "uploaded" | "queued" | "processing" | "processed" | "failed";

export type CustomsDocument = {
  id: string;
  case_id: string;
  kind: DocumentKind;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  page_count: number | null;
  status: DocumentStatus;
  created_at: string;
};

export type CustomsCase = {
  id: string;
  reference: string;
  importer_name: string;
  importer_tax_id: string | null;
  destination_country: string;
  status: CaseStatus;
  notes: string | null;
  document_count: number;
  created_at: string;
  updated_at: string;
};

export type CustomsCaseDetail = CustomsCase & { documents: CustomsDocument[] };

export const getSession = () => api.get<Session>("/api/v1/auth/me");
export const getCases = () => api.get<CustomsCase[]>("/api/v1/cases");
export const getCase = (id: string) => api.get<CustomsCaseDetail>(`/api/v1/cases/${id}`);
export const getCountries = () => api.get<Country[]>("/api/v1/reference/countries");
export const getDestinationCountries = () =>
  api.get<Country[]>("/api/v1/reference/countries?destinations_only=true");

/** Localised country label, falling back to the bare code if it is not in reference data. */
export function countryLabel(
  countries: Country[],
  alpha2: string,
  locale: string,
): string {
  const match = countries.find((country) => country.alpha2 === alpha2);
  if (!match) return alpha2;
  return `${locale === "ar" ? match.name_ar : match.name_en} (${match.alpha2})`;
}
