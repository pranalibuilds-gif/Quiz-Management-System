import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { authApi, getApiErrorMessage } from "../../api/http";
import { Alert, AuthShell, Form, FormField } from "../../components/AuthShell";

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const response = await authApi.resetPassword(token, password);
      setMessage(response.message);
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell
      eyebrow="Account recovery"
      title="Choose a new password"
      description="Reset links are single-use and expire for your security."
      footer={
        <Link className="font-semibold text-cyan-300 hover:text-cyan-200" to="/login">
          Return to sign in
        </Link>
      }
    >
      {!token && <Alert>A reset token is missing. Request a new reset link.</Alert>}
      {error && <Alert>{error}</Alert>}
      {message && <Alert tone="success">{message}</Alert>}
      <Form onSubmit={(event) => void submit(event)}>
        <FormField
          autoComplete="new-password"
          label="New password"
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <p className="text-xs leading-5 text-slate-500">
          At least 12 characters, including lowercase, uppercase, a number, and a symbol.
        </p>
        <button className="button-primary w-full" disabled={busy || !token} type="submit">
          {busy ? "Updating password…" : "Update password"}
        </button>
      </Form>
    </AuthShell>
  );
}
