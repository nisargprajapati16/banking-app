import { apiFetch } from "./client";
import type {
  LoginRequest,
  LoginResponse,
  LogoutResponse,
  RegisterRequest,
  RegisterResponse,
  User,
} from "../types/api";

export function registerUser(
  payload: RegisterRequest,
): Promise<RegisterResponse> {
  return apiFetch<RegisterResponse>("/auth/register", {
    method: "POST",
    body: payload,
    skipAuth: true,
    skipUnauthorizedHandler: true,
  });
}

export function loginUser(payload: LoginRequest): Promise<LoginResponse> {
  return apiFetch<LoginResponse>("/auth/login", {
    method: "POST",
    body: payload,
    skipAuth: true,
    skipUnauthorizedHandler: true,
  });
}

export function getCurrentUser(): Promise<User> {
  return apiFetch<User>("/auth/me", {
    method: "GET",
    skipUnauthorizedHandler: true,
  });
}

export function logoutUser(): Promise<LogoutResponse> {
  return apiFetch<LogoutResponse>("/auth/logout", {
    method: "POST",
    skipUnauthorizedHandler: true,
  });
}
