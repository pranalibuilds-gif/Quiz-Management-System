import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { authApi, getApiErrorMessage } from "../../api/http";
import { Alert, AuthShell, Form, FormField } from "../../components/AuthShell";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const response = await authApi.forgotPassword(email);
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
      title="Reset your password"
      description="Enter the email address associated with your account."
      footer={
        <Link className="font-semibold text-cyan-300 hover:text-cyan-200" to="/login">
          Return to sign in
        </Link>
      }
    >
      {error && <Alert>{error}</Alert>}
      {message && (
        <Alert tone="success">
          {message} In development, the reset link is written to the backend console.
        </Alert>
      )}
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
        <button className="button-primary w-full" disabled={busy} type="submit">
          {busy ? "Sending request…" : "Send reset instructions"}
        </button>
      </Form>
    </AuthShell>
  );
}
