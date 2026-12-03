import { createContext } from "react";
import type { LoginRequest, UserMeResponse } from "../types/api";

export interface AuthContextValue {
  user: UserMeResponse | null;
  isLoading: boolean;
  login: (payload: LoginRequest) => Promise<UserMeResponse>;
  logout: () => Promise<void>;
}

export const AuthContext = createContext<AuthContextValue | null>(null);
