import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { getApiErrorMessage } from "../../api/http";
import { Alert, AuthShell, Form, FormField } from "../../components/AuthShell";
import { useAuth } from "../../context/useAuth";

interface LoginLocationState {
  notice?: string;
}

export function LoginPage() {
  const { login, user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as LoginLocationState | null;
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (user) navigate(user.role === "ADMIN" ? "/admin" : "/student", { replace: true });
  }, [navigate, user]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const profile = await login({ email, password });
      navigate(profile.role === "ADMIN" ? "/admin" : "/student", { replace: true });
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell
      eyebrow="Welcome back"
      title="Sign in to Quizboard"
      description="Manage assessments and student progress from one secure workspace."
      footer={
        <>
          New to Quizboard?{" "}
          <Link className="font-semibold text-cyan-300 hover:text-cyan-200" to="/register">
            Create a student account
          </Link>
        </>
      }
    >
      {state?.notice && <Alert tone="success">{state.notice}</Alert>}
      {error && <Alert>{error}</Alert>}
      <Form onSubmit={(event) => void submit(event)}>
        <FormField
          autoComplete="email"
          label="Email address"
          onChange={(event) => setEmail(event.target.value)}
          placeholder="you@example.com"
          required
          type="email"
          value={email}
        />
        <FormField
          autoComplete="current-password"
          label="Password"
          onChange={(event) => setPassword(event.target.value)}
          placeholder="Enter your password"
          required
          type="password"
          value={password}
        />
        <div className="flex justify-end">
          <Link className="text-xs font-medium text-cyan-300 hover:text-cyan-200" to="/forgot-password">
            Forgot password?
          </Link>
        </div>
        <button className="button-primary w-full" disabled={busy} type="submit">
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </Form>
    </AuthShell>
  );
}
