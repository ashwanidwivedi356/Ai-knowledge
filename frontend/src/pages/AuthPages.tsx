import { useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Button, ErrorBanner, Field, inputClass } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { Logo } from "../layouts/DashboardLayout";
import { authApi, errorMessage } from "../services/api";

function AuthShell({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-md">
        <Link to="/" className="mb-8 flex justify-center">
          <Logo />
        </Link>
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
          <p className="mt-1 mb-6 text-sm text-slate-500">{subtitle}</p>
          {children}
        </div>
      </div>
    </div>
  );
}

export function LoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      signIn(await authApi.login({ email: email.trim(), password }));
      navigate("/dashboard");
    } catch (err) {
      setError(errorMessage(err, "Login failed."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Log in" subtitle="Manage your organization's knowledge assistant.">
      <form onSubmit={submit} className="space-y-4">
        {error && <ErrorBanner message={error} />}
        <Field label="Email">
          <input className={inputClass} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password">
          <input className={inputClass} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button type="submit" loading={busy} className="w-full">
          Log in
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        New here?{" "}
        <Link to="/register" className="font-medium text-indigo-600 hover:underline">
          Create an organization account
        </Link>
      </p>
    </AuthShell>
  );
}

export function RegisterPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ organization_name: "", full_name: "", email: "", password: "", confirm: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  const validate = () => {
    const v: Record<string, string> = {};
    if (form.organization_name.trim().length < 2) v.organization_name = "Enter your organization's name.";
    if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) v.email = "Enter a valid email address.";
    if (form.password.length < 8) v.password = "Use at least 8 characters.";
    if (form.password.length > 72) v.password = "Use at most 72 characters.";
    if (form.confirm !== form.password) v.confirm = "Passwords do not match.";
    setErrors(v);
    return Object.keys(v).length === 0;
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!validate()) return;
    setBusy(true);
    try {
      signIn(
        await authApi.register({
          organization_name: form.organization_name.trim(),
          full_name: form.full_name.trim(),
          email: form.email.trim(),
          password: form.password,
        }),
      );
      navigate("/dashboard/knowledge-base");
    } catch (err) {
      setError(errorMessage(err, "Registration failed."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Create your organization" subtitle="You'll get a private knowledge base and your own assistant.">
      <form onSubmit={submit} className="space-y-4" noValidate>
        {error && <ErrorBanner message={error} />}
        <Field label="Organization name" error={errors.organization_name}>
          <input className={inputClass} value={form.organization_name} onChange={set("organization_name")} placeholder="Greenfield University" />
        </Field>
        <Field label="Your name">
          <input className={inputClass} value={form.full_name} onChange={set("full_name")} autoComplete="name" />
        </Field>
        <Field label="Work email" error={errors.email}>
          <input className={inputClass} type="email" value={form.email} onChange={set("email")} autoComplete="email" />
        </Field>
        <Field label="Password" error={errors.password} hint="8–72 characters">
          <input className={inputClass} type="password" value={form.password} onChange={set("password")} autoComplete="new-password" />
        </Field>
        <Field label="Confirm password" error={errors.confirm}>
          <input className={inputClass} type="password" value={form.confirm} onChange={set("confirm")} autoComplete="new-password" />
        </Field>
        <Button type="submit" loading={busy} className="w-full">
          Create account
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        Already have an account?{" "}
        <Link to="/login" className="font-medium text-indigo-600 hover:underline">
          Log in
        </Link>
      </p>
    </AuthShell>
  );
}
