import axios from "axios";
import type {
  AdminAttempt,
  AdminAttemptPage,
  AdminDashboard,
  AdminUserDetail,
  AdminUserList,
  ActiveAttempt,
  ApiErrorEnvelope,
  AttemptResult,
  AttemptSummary,
  AttemptReview,
  Category,
  CategoryInput,
  CertificateAdmin,
  CertificateVerification,
  Leaderboard,
  LeaderboardScope,
  LoginRequest,
  MessageResponse,
  QuestionAdmin,
  QuestionImportReport,
  QuestionInput,
  QuestionUpdate,
  QuizAdmin,
  QuizInput,
  QuizStudentDetail,
  QuizStudentList,
  QuizStatus,
  RegisterRequest,
  StudentDashboard,
  TokenResponse,
  UserMeResponse,
  UserStatus,
  UUID,
} from "../types/api";

export const TOKEN_KEY = "quiz_access_token";
export const AUTH_EXPIRED_EVENT = "quizboard:session-expired";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api";

export const http = axios.create({
  baseURL: API_BASE_URL.replace(/\/$/, ""),
  timeout: 20_000,
});

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

http.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError<ApiErrorEnvelope>(error) && error.response?.status === 401) {
      const requestUrl = error.config?.url ?? "";
      const isAuthForm =
        requestUrl.includes("/auth/login") ||
        requestUrl.includes("/auth/register") ||
        requestUrl.includes("/auth/forgot-password") ||
        requestUrl.includes("/auth/reset-password");
      if (!isAuthForm && localStorage.getItem(TOKEN_KEY)) {
        localStorage.removeItem(TOKEN_KEY);
        window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
      }
    }
    return Promise.reject(error);
  },
);

export const getApiErrorMessage = (error: unknown): string => {
  if (axios.isAxiosError<ApiErrorEnvelope>(error)) {
    const apiError = error.response?.data?.error;
    const details = apiError?.details
      ?.map((detail) => detail.message)
      .filter((message): message is string => Boolean(message));
    if (details?.length) return `${apiError?.message ?? "Request failed."} ${details.join(" ")}`;
    if (apiError?.message) return apiError.message;
    return error.message || "The request could not be completed.";
  }
  return error instanceof Error ? error.message : "The request could not be completed.";
};

const data = async <T>(request: Promise<{ data: T }>): Promise<T> =>
  (await request).data;

export const authApi = {
  login: (payload: LoginRequest) => data(http.post<TokenResponse>("/auth/login", payload)),
  me: () => data(http.get<UserMeResponse>("/auth/me")),
  logout: () => data(http.post<void>("/auth/logout")),
  register: (payload: RegisterRequest) =>
    data(http.post<UserMeResponse>("/auth/register", payload)),
  forgotPassword: (email: string) =>
    data(http.post<MessageResponse>("/auth/forgot-password", { email })),
  resetPassword: (token: string, new_password: string) =>
    data(http.post<MessageResponse>("/auth/reset-password", { token, new_password })),
};

export interface UserListParams {
  search?: string;
  status?: UserStatus;
  limit?: number;
  offset?: number;
}

export interface AttemptListParams {
  quiz_id?: UUID;
  user_id?: UUID;
  status?: AdminAttempt["status"];
  passed?: boolean;
  page: number;
  page_size: number;
}

export const adminApi = {
  dashboard: () => data(http.get<AdminDashboard>("/admin/dashboard")),
  users: (params: UserListParams) => data(http.get<AdminUserList>("/users", { params })),
  user: (id: UUID) => data(http.get<AdminUserDetail>(`/users/${id}`)),
  setUserStatus: (id: UUID, status: UserStatus) =>
    data(http.patch<void>(`/users/${id}/status`, { status })),
  deleteUser: (id: UUID) => data(http.delete<void>(`/users/${id}`)),
  categories: () => data(http.get<Category[]>("/categories")),
  createCategory: (payload: CategoryInput) =>
    data(http.post<Category>("/categories", payload)),
  updateCategory: (id: UUID, payload: CategoryInput) =>
    data(http.put<Category>(`/categories/${id}`, payload)),
  deleteCategory: (id: UUID) => data(http.delete<void>(`/categories/${id}`)),
  quizzes: () => data(http.get<QuizAdmin[]>("/quizzes")),
  quiz: (id: UUID) => data(http.get<QuizAdmin>(`/quizzes/${id}`)),
  createQuiz: (payload: QuizInput) => data(http.post<QuizAdmin>("/quizzes", payload)),
  updateQuiz: (id: UUID, payload: QuizInput) =>
    data(http.put<QuizAdmin>(`/quizzes/${id}`, payload)),
  setQuizStatus: (id: UUID, status: QuizStatus) =>
    data(http.patch<QuizAdmin>(`/quizzes/${id}/status`, { status })),
  deleteQuiz: (id: UUID) => data(http.delete<void>(`/quizzes/${id}`)),
  createQuestion: (quizId: UUID, payload: QuestionInput) =>
    data(http.post<QuestionAdmin>(`/quizzes/${quizId}/questions`, payload)),
  updateQuestion: (id: UUID, payload: QuestionUpdate) =>
    data(http.put<QuestionAdmin>(`/questions/${id}`, payload)),
  deleteQuestion: (id: UUID) => data(http.delete<void>(`/questions/${id}`)),
  importQuestions: (quizId: UUID, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return data(
      http.post<QuestionImportReport>(`/quizzes/${quizId}/questions/import`, form, {
        headers: { "Content-Type": "multipart/form-data" },
      }),
    );
  },
  attempts: (params: AttemptListParams) =>
    data(http.get<AdminAttemptPage>("/admin/attempts", { params })),
  attempt: (id: UUID) => data(http.get<AttemptReview>(`/admin/attempts/${id}`)),
  revokeCertificate: (id: UUID, reason?: string) =>
    data(
      http.patch<CertificateAdmin>(`/admin/certificates/${id}/revoke`, {
        reason: reason || null,
      }),
    ),
};

export const publicApi = {
  verifyCertificate: (code: string) =>
    data(http.get<CertificateVerification>(`/certificates/verify/${encodeURIComponent(code)}`)),
};

export const studentApi = {
  dashboard: () => data(http.get<StudentDashboard>("/student/dashboard")),
  categories: () => data(http.get<Category[]>("/categories")),
  quizzes: (params: {
    search?: string;
    category_id?: UUID;
    difficulty?: string;
    min_duration?: number;
    max_duration?: number;
    sort?: "newest" | "popularity";
  }) => data(http.get<QuizStudentList[]>("/quizzes", { params })),
  quiz: (id: UUID) => data(http.get<QuizStudentDetail>(`/quizzes/${id}`)),
  start: (quizId: UUID) => data(http.post<ActiveAttempt>(`/quizzes/${quizId}/start`)),
  activeAttempt: (attemptId: UUID) =>
    data(http.get<ActiveAttempt>(`/attempts/${attemptId}/active`)),
  saveAnswer: (attemptId: UUID, questionId: UUID, selectedOptionId: UUID | null) =>
    data(
      http.put<void>(`/attempts/${attemptId}/answers`, {
        question_id: questionId,
        selected_option_id: selectedOptionId,
      }),
    ),
  submit: (attemptId: UUID) =>
    data(http.post<AttemptResult>(`/attempts/${attemptId}/submit`)),
  attempts: () => data(http.get<AttemptSummary[]>("/attempts")),
  attempt: (attemptId: UUID) =>
    data(http.get<AttemptResult>(`/attempts/${attemptId}`)),
  downloadCertificate: (attemptId: UUID) =>
    http.get<Blob>(`/attempts/${attemptId}/certificate`, { responseType: "blob" }).then(
      (response) => response.data,
    ),
  leaderboard: (scope: LeaderboardScope, category_id?: UUID) =>
    data(http.get<Leaderboard>("/leaderboard", { params: { scope, category_id } })),
};
