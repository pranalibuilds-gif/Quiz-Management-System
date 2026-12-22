export type UUID = string;
export type ISODateTime = string;

export type UserRole = "ADMIN" | "STUDENT";
export type UserStatus = "ACTIVE" | "INACTIVE";
export type Difficulty = "EASY" | "MEDIUM" | "HARD";
export type QuizStatus = "DRAFT" | "PUBLISHED" | "UNPUBLISHED";
export type AttemptStatus = "IN_PROGRESS" | "COMPLETED" | "EXPIRED";

export interface UserMeResponse {
  id: UUID;
  name: string;
  email: string;
  role: UserRole;
  status: UserStatus;
  created_at: ISODateTime;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface MessageResponse {
  message: string;
}

export interface Category {
  id: UUID;
  name: string;
  description: string | null;
  created_at: ISODateTime;
  quiz_count: number;
}

export interface CategoryInput {
  name: string;
  description: string | null;
}

export interface AdminUserListItem {
  id: UUID;
  name: string;
  email: string;
  status: UserStatus;
  created_at: ISODateTime;
  quizzes_attempted: number;
  average_score: number | null;
  highest_score: number | null;
}

export interface AdminUserList {
  items: AdminUserListItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminUserAttemptHistory {
  attempt_id: UUID;
  quiz_id: UUID;
  quiz_title: string;
  status: AttemptStatus;
  score: number | null;
  percentage: number | null;
  completed_at: ISODateTime | null;
  finalized_at: ISODateTime | null;
}

export interface AdminUserDetail extends AdminUserListItem {
  attempts: AdminUserAttemptHistory[];
}

export interface OptionAdmin {
  id: UUID;
  option_text: string;
  is_correct: boolean;
  order_index: number;
}

export interface QuestionAdmin {
  id: UUID;
  question_text: string;
  marks: number;
  explanation: string | null;
  difficulty: Difficulty;
  order_index: number;
  options: OptionAdmin[];
}

export interface OptionInput {
  option_text: string;
  is_correct: boolean;
}

export interface OptionUpdate extends OptionInput {
  id?: UUID;
}

export interface QuestionInput {
  question_text: string;
  marks: number;
  explanation: string | null;
  difficulty: Difficulty;
  options: OptionInput[];
}

export interface QuestionUpdate extends QuestionInput {
  options: OptionUpdate[];
}

export interface QuizAdmin {
  id: UUID;
  title: string;
  description: string | null;
  category_id: UUID;
  category_name: string;
  difficulty: Difficulty;
  duration_minutes: number;
  passing_percentage: number;
  negative_mark_penalty: number;
  max_attempts: number;
  thumbnail_url: string | null;
  status: QuizStatus;
  starts_at: ISODateTime | null;
  ends_at: ISODateTime | null;
  current_version_id: UUID | null;
  question_count: number;
  total_marks: number;
  questions: QuestionAdmin[];
}

export interface QuizStudentList {
  id: UUID;
  title: string;
  description: string | null;
  category_id: UUID;
  category_name: string;
  difficulty: Difficulty;
  duration_minutes: number;
  passing_percentage: number;
  negative_mark_penalty: number;
  max_attempts: number;
  thumbnail_url: string | null;
  question_count: number;
  total_marks: number;
  popularity: number;
  created_at: ISODateTime;
}

export interface QuizStudentDetail extends QuizStudentList {
  starts_at: ISODateTime | null;
  ends_at: ISODateTime | null;
  attempts_used: number;
  attempts_remaining: number;
  has_active_attempt: boolean;
  active_attempt_id: UUID | null;
  questions: {
    id: UUID;
    question_text: string;
    marks: number;
    difficulty: Difficulty;
    order_index: number;
    options: { id: UUID; option_text: string; order_index: number }[];
  }[];
}

export interface StudentRecentAttempt {
  attempt_id: UUID;
  quiz_id: UUID;
  quiz_version_id: UUID;
  title: string;
  category_id: UUID;
  category_name: string;
  status: AttemptStatus;
  score: number;
  total_marks: number;
  percentage: number;
  passed: boolean;
  finalized_at: ISODateTime;
}

export interface StudentDashboard {
  total_finalized_attempts: number;
  distinct_quizzes_attempted: number;
  passed_count: number;
  failed_count: number;
  average_score: number | null;
  highest_score: number | null;
  total_questions_answered: number;
  recent_attempts: StudentRecentAttempt[];
}

export interface AttemptSummary {
  attempt_id: UUID;
  quiz_id: UUID;
  quiz_version_id: UUID;
  title: string;
  status: AttemptStatus;
  score: number | null;
  total_marks: number;
  percentage: number | null;
  passed: boolean | null;
  correct_count: number | null;
  incorrect_count: number | null;
  unanswered_count: number | null;
  time_taken_seconds: number | null;
  started_at: ISODateTime;
  completed_at: ISODateTime | null;
  finalized_at: ISODateTime | null;
}

export interface ActiveAttempt {
  attempt_id: UUID;
  quiz_id: UUID;
  quiz_version_id: UUID;
  title: string;
  status: "IN_PROGRESS";
  started_at: ISODateTime;
  expires_at: ISODateTime;
  server_now: ISODateTime;
  remaining_seconds: number;
  is_submittable: boolean;
  questions: {
    id: UUID;
    question_text: string;
    marks: number;
    difficulty: Difficulty;
    selected_option_id: UUID | null;
    options: { id: UUID; option_text: string }[];
  }[];
}

export interface AttemptResult extends AttemptSummary {
  certificate_id: UUID | null;
  certificate_verification_code: string | null;
  certificate_status: "VALID" | "REVOKED" | null;
  questions: AttemptReview["questions"];
}

export interface CertificateVerification {
  verification_code: string;
  status: "VALID" | "REVOKED";
  recipient_name: string;
  quiz_title: string;
  percentage: number;
  passed: true;
  issued_at: ISODateTime;
  revoked_at: ISODateTime | null;
}

export interface CertificateAdmin {
  id: UUID;
  attempt_id: UUID;
  verification_code: string;
  status: "VALID" | "REVOKED";
  recipient_name: string;
  quiz_title: string;
  percentage: number;
  issued_at: ISODateTime;
  revoked_at: ISODateTime | null;
  revocation_reason: string | null;
}

export type LeaderboardScope = "OVERALL" | "CATEGORY" | "MONTHLY" | "WEEKLY";

export interface LeaderboardEntry {
  rank: number;
  user_id: UUID;
  user_name: string;
  average_score: number;
  quizzes_completed: number;
  latest_best_finalized_at: ISODateTime;
}

export interface Leaderboard {
  scope: LeaderboardScope;
  category_id: UUID | null;
  window_start_utc: ISODateTime | null;
  window_end_utc: ISODateTime | null;
  entries: LeaderboardEntry[];
  current_user_entry: LeaderboardEntry | null;
}

export interface QuizInput {
  title: string;
  description: string | null;
  category_id: UUID;
  difficulty: Difficulty;
  duration_minutes: number;
  passing_percentage: number;
  negative_mark_penalty: number;
  max_attempts: number;
  thumbnail_url: string | null;
  starts_at: ISODateTime | null;
  ends_at: ISODateTime | null;
}

export interface QuestionImportRowError {
  row_number: number;
  error: string;
}

export interface QuestionImportReport {
  total_rows: number;
  imported_count: number;
  skipped_count: number;
  blank_rows_skipped: number;
  errors: QuestionImportRowError[];
}

export interface AdminDashboard {
  total_students: number;
  total_quizzes: number;
  published_quizzes: number;
  draft_quizzes: number;
  unpublished_quizzes: number;
  total_questions: number;
  total_attempts: number;
  average_score: number | null;
  passed_attempts: number;
  failed_attempts: number;
  attempts_over_time: {
    day: string;
    attempts_count: number;
    average_score: number | null;
  }[];
  registrations_over_time: {
    day: string;
    registrations_count: number;
  }[];
  average_quiz_scores: {
    quiz_id: UUID;
    title: string;
    attempts_count: number;
    average_score: number | null;
  }[];
  pass_fail_ratio: {
    passed_count: number;
    failed_count: number;
  };
  most_popular_quizzes: {
    quiz_id: UUID;
    title: string;
    attempts_count: number;
  }[];
  most_popular_categories: {
    category_id: UUID;
    category_name: string;
    attempts_count: number;
  }[];
}

export interface AdminAttempt {
  attempt_id: UUID;
  user_id: UUID;
  user_name: string;
  user_email: string;
  quiz_id: UUID;
  quiz_version_id: UUID;
  title: string;
  status: AttemptStatus;
  score: number | null;
  total_marks: number;
  percentage: number | null;
  passed: boolean | null;
  started_at: ISODateTime;
  completed_at: ISODateTime | null;
  finalized_at: ISODateTime | null;
}

export interface AdminAttemptPage {
  items: AdminAttempt[];
  total: number;
  page: number;
  page_size: number;
}

export interface AttemptReview
  extends Omit<AdminAttempt, "user_id" | "user_name" | "user_email"> {
  certificate_id: UUID | null;
  certificate_verification_code: string | null;
  certificate_status: "VALID" | "REVOKED" | null;
  correct_count: number | null;
  incorrect_count: number | null;
  unanswered_count: number | null;
  time_taken_seconds: number | null;
  questions: {
    id: UUID;
    question_text: string;
    marks: number;
    selected_option_id: UUID | null;
    correct_option_id: UUID;
    is_correct: boolean;
    explanation: string | null;
    options: {
      id: UUID;
      option_text: string;
      is_correct: boolean;
    }[];
  }[];
}

export interface ApiErrorEnvelope {
  error?: {
    code?: string;
    message?: string;
    details?: { location?: (string | number)[]; message?: string; type?: string }[];
  };
}
