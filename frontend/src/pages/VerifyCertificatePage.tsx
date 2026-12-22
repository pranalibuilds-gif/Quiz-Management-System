import { useEffect, useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { getApiErrorMessage, publicApi } from "../api/http";
import { ThemeToggle } from "../components/ThemeToggle";
import { PageHeading } from "../components/Primitives";
import type { CertificateVerification } from "../types/api";
import { formatDateTime } from "../utils/datetime";

export function VerifyCertificatePage() {
  const { code } = useParams();
  return <VerifyCertificateLookup code={code} key={code ?? "verify"} />;
}

function VerifyCertificateLookup({ code }: { code?: string }) {
  const navigate = useNavigate();
  const [enteredCode, setEnteredCode] = useState(code ?? "");
  const [certificate, setCertificate] = useState<CertificateVerification | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(Boolean(code));

  useEffect(() => {
    if (!code) return;
    publicApi
      .verifyCertificate(code)
      .then(setCertificate)
      .catch((requestError: unknown) => setError(getApiErrorMessage(requestError)))
      .finally(() => setLoading(false));
  }, [code]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const trimmedCode = enteredCode.trim();
    if (trimmedCode) navigate(`/verify/${encodeURIComponent(trimmedCode)}`);
  };

  return (
    <main className="relative min-h-screen bg-slate-950 px-4 py-12 text-slate-200">
      <div className="absolute right-4 top-4">
        <ThemeToggle />
      </div>
      <div className="mx-auto max-w-2xl">
        <PageHeading
          eyebrow="Certificate validation"
          title="Verify a certificate"
          description="Enter the verification code printed on the certificate."
        />
        <form className="panel flex flex-col gap-3 p-5 sm:flex-row" onSubmit={submit}>
          <input
            aria-label="Certificate verification code"
            className="input-control flex-1 font-mono"
            maxLength={64}
            minLength={16}
            onChange={(event) => setEnteredCode(event.target.value)}
            placeholder="Verification code"
            required
            value={enteredCode}
          />
          <button className="button-primary" disabled={loading} type="submit">
            {loading ? "Checking…" : "Verify"}
          </button>
        </form>

        {error && (
          <p className="mt-4 rounded-xl border border-rose-300/20 bg-rose-300/[0.06] p-4 text-sm text-rose-200" role="alert">
            {error}
          </p>
        )}
        {certificate && (
          <section className="panel mt-5 p-6">
            <div className={`mb-5 inline-flex rounded-full px-3 py-1 text-xs font-bold ${
              certificate.status === "VALID"
                ? "bg-emerald-300/10 text-emerald-200"
                : "bg-rose-300/10 text-rose-200"
            }`}>
              {certificate.status}
            </div>
            <dl className="grid gap-4 sm:grid-cols-2">
              <Fact label="Recipient" value={certificate.recipient_name} />
              <Fact label="Quiz" value={certificate.quiz_title} />
              <Fact label="Result" value={`${certificate.percentage.toFixed(2)}% — passed`} />
              <Fact label="Issued" value={formatDateTime(certificate.issued_at)} />
              {certificate.revoked_at && <Fact label="Revoked" value={formatDateTime(certificate.revoked_at)} />}
              <Fact label="Verification code" value={certificate.verification_code} />
            </dl>
          </section>
        )}
      </div>
    </main>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-slate-500">{label}</dt>
      <dd className="mt-1 break-all text-sm text-white">{value}</dd>
    </div>
  );
}
