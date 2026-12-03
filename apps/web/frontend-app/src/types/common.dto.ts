/** Opaque public identifier, independent of database keys. */
export type EntityId = string;
/** ISO 8601 UTC date-time, including the Z suffix. */
export type UtcDateTime = string;

export interface PageRequest {
  /** One-based page number. */
  page: number;
  /** Integer from 1 through 100. */
  pageSize: number;
}

export interface PaginatedResponse<T> extends PageRequest {
  items: T[];
  /** Total matches across all pages, including when this page is empty. */
  total: number;
}

export interface ApiFieldError {
  path: (string | number)[];
  message: string;
}

export interface ApiErrorResponse {
  code: string;
  message: string;
  details?: ApiFieldError[];
}
