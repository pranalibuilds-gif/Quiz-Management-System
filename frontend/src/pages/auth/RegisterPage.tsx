import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { authApi, getApiErrorMessage } from "../../api/http";
import { Alert, AuthShell, Form, FormField } from "../../components/AuthShell";

const passwordRequirements = [
  { label: "12 characters", test: (value: string) => value.length >= 12 },
  { label: "lowercase letter", test: (value: string) => /[a-z]/.test(value) },
  { label: "uppercase letter", test: (value: string) => /[A-Z]/.test(value) },
  { label: "number", test: (value: string) => /\d/.test(value) },
  { label: "special character", test: (value: string) => /[^A-Za-z0-9]/.test(value) },
];

export function RegisterPage() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    const missing = passwordRequirements
      .filter((requirement) => !requirement.test(password))
      .map((requirement) => requirement.label);
    if (missing.length) {
      setError(`Password must include a ${missing.join(", ")}.`);
      return;
    }
    setBusy(true);
    try {
      await authApi.register({ name, email, password });
      navigate("/login", {
        replace: true,
        state: { notice: "Your student account is ready. Sign in to continue." },
      });
    } catch (requestError) {
      setError(getApiErrorMessage(requestError));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell
      eyebrow="Student registration"
      title="Create your account"
      description="Join your learning workspace and keep your assessment history in one place."
      footer={
        <>
          Already registered?{" "}
          <Link className="font-semibold text-cyan-300 hover:text-cyan-200" to="/login">
            Sign in
          </Link>
        </>
      }
    >
      {error && <Alert>{error}</Alert>}
      <Form onSubmit={(event) => void submit(event)}>
        <FormField
          autoComplete="name"
          label="Full name"
          onChange={(event) => setName(event.target.value)}
          placeholder="Your name"
          required
          value={name}
        />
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
          autoComplete="new-password"
          label="Password"
          onChange={(event) => setPassword(event.target.value)}
          required
          type="password"
          value={password}
        />
        <FormField
          autoComplete="new-password"
          label="Confirm password"
          onChange={(event) => setConfirmPassword(event.target.value)}
          required
          type="password"
          value={confirmPassword}
        />
        <p className="text-xs leading-5 text-slate-500">
          Use at least 12 characters with lowercase, uppercase, a number, and a symbol.
        </p>
        <button className="button-primary w-full" disabled={busy} type="submit">
          {busy ? "Creating account…" : "Create student account"}
        </button>
      </Form>
    </AuthShell>
  );
}
