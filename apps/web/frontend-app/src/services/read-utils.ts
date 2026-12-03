import { ApiError } from "../lib/http-client";
import type { PageRequest, PaginatedResponse } from "../types/common.dto";

export function withQuery(path: string, params: object) {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) query.set(key, String(value));
  }
  return path + "?" + query.toString();
}

export function paginate<T>(
  items: T[],
  { page, pageSize }: PageRequest,
): PaginatedResponse<T> {
  if (
    !Number.isSafeInteger(page) ||
    page < 1 ||
    !Number.isInteger(pageSize) ||
    pageSize < 1 ||
    pageSize > 100
  ) {
    throw new ApiError(422, {
      code: "INVALID_PAGE",
      message: "Use a positive page number and a page size from 1 to 100.",
    });
  }
  const start = (page - 1) * pageSize;
  return {
    items: items.slice(start, start + pageSize),
    page,
    pageSize,
    total: items.length,
  };
}

export function missing(entity: string): never {
  throw new ApiError(404, {
    code: "NOT_FOUND",
    message: entity + " was not found.",
  });
}
