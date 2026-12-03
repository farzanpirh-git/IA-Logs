import type { EntityId, UtcDateTime } from "./common.dto";

export interface Account {
  id: EntityId;
  username: string;
  email: string | null;
  mustChangePassword: boolean;
}

export interface LoginRequest {
  username: string;
  password: string;
}

export interface SessionResponse {
  account: Account;
  csrfToken: string;
  expiresAt: UtcDateTime;
  accessToken?: string;
}

export interface UpdateAccountRequest {
  currentPassword: string;
  username?: string;
  email?: string;
  newPassword?: string;
}
