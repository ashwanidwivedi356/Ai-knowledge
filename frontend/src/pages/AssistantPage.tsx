import { useCallback, useEffect, useState, type FormEvent } from "react";
import { ChatPanel } from "../components/ChatPanel";
import { Badge, Button, Card, CopyButton, ErrorBanner, Field, Spinner, formatDate, inputClass } from "../components/ui";
import { useToast } from "../hooks/useToast";
import { PageHeader } from "../layouts/DashboardLayout";
import { assistantApi, errorMessage } from "../services/api";
import type { AssistantInfo } from "../services/types";

function CodeBlock({ code }: { code: string }) {
  return (
    <div className="flex items-start gap-3">
      <pre className="min-w-0 flex-1 overflow-x-auto rounded-lg bg-slate-900 px-4 py-3 font-mono text-xs leading-relaxed text-slate-100">
        {code}
      </pre>
      <CopyButton text={code} />
    </div>
  );
}

export default function AssistantPage() {
  const toast = useToast();
  const [assistant, setAssistant] = useState<AssistantInfo | null>(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ name: "", welcome_message: "" });
  const [saving, setSaving] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  const [embedTab, setEmbedTab] = useState<"iframe" | "script">("iframe");

  const apply = (a: AssistantInfo) => {
    setAssistant(a);
    setForm({ name: a.name, welcome_message: a.welcome_message });
  };

  const load = useCallback(async () => {
    setError("");
    try {
      apply(await assistantApi.get());
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      apply(await assistantApi.update(form));
      toast("Assistant settings saved", "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const toggleActive = async () => {
    if (!assistant) return;
    try {
      apply(await assistantApi.update({ is_active: !assistant.is_active }));
      toast(assistant.is_active ? "Assistant disabled" : "Assistant enabled", "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  const regenerate = async () => {
    if (
      !window.confirm(
        "Generate a new assistant URL? The current URL and every page that embeds it will stop working immediately.",
      )
    )
      return;
    setRegenerating(true);
    try {
      apply(await assistantApi.regenerate());
      toast("New assistant URL generated. Update your embed code.", "success");
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setRegenerating(false);
    }
  };

  if (error) return <ErrorBanner message={error} onRetry={load} />;
  if (!assistant) return <div className="flex justify-center py-20 text-slate-400"><Spinner /></div>;

  return (
    <>
      <PageHeader
        title="Assistant"
        description="Share your assistant link or embed it on any website. Visitors don't need an account."
      />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
        <div className="min-w-0 space-y-6">
          <Card
            title="Assistant URL"
            action={<Badge tone={assistant.is_active ? "emerald" : "rose"}>{assistant.is_active ? "Active" : "Disabled"}</Badge>}
          >
            <div className="flex items-center gap-3">
              <input readOnly value={assistant.assistant_url} className={`${inputClass} font-mono text-xs`} aria-label="Assistant URL" />
              <CopyButton text={assistant.assistant_url} />
            </div>
            <p className="mt-2 text-xs text-slate-500">
              The link contains a random token that identifies only your assistant. It grants no access to your
              dashboard or files. Generated {formatDate(assistant.token_created_at)}.
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <a href={assistant.assistant_url} target="_blank" rel="noreferrer">
                <Button variant="secondary" type="button">Open in new tab ↗</Button>
              </a>
              <Button variant="secondary" loading={regenerating} onClick={regenerate}>
                Regenerate token
              </Button>
              <Button variant={assistant.is_active ? "danger" : "primary"} onClick={toggleActive}>
                {assistant.is_active ? "Disable assistant" : "Enable assistant"}
              </Button>
            </div>
          </Card>

          <Card title="Embed on your website">
            <div className="mb-3 flex gap-1 rounded-lg bg-slate-100 p-1 text-sm">
              {(["iframe", "script"] as const).map((tab) => (
                <button
                  key={tab}
                  onClick={() => setEmbedTab(tab)}
                  className={`flex-1 rounded-md px-3 py-1.5 font-medium ${embedTab === tab ? "bg-white text-slate-900 shadow-sm" : "text-slate-500"}`}
                >
                  {tab === "iframe" ? "Inline iframe" : "Floating chat button"}
                </button>
              ))}
            </div>
            <CodeBlock code={embedTab === "iframe" ? assistant.embed_code : assistant.script_embed_code} />
            <p className="mt-2 text-xs text-slate-500">
              {embedTab === "iframe"
                ? "Paste this where the chat window should appear on your page."
                : "Paste this before </body>. It adds a chat button in the bottom-right corner."}
            </p>
          </Card>

          <Card title="Settings">
            <form onSubmit={save} className="space-y-4">
              <Field label="Assistant name">
                <input className={inputClass} value={form.name} minLength={2} maxLength={200} required
                  onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} />
              </Field>
              <Field label="Welcome message">
                <textarea className={inputClass} rows={3} maxLength={1000} value={form.welcome_message}
                  onChange={(e) => setForm((f) => ({ ...f, welcome_message: e.target.value }))} />
              </Field>
              <Button type="submit" loading={saving}>Save settings</Button>
            </form>
          </Card>
        </div>

        <div>
          <p className="mb-2 text-sm font-medium text-slate-700">Live preview</p>
          <div className="h-[600px] overflow-hidden rounded-xl border border-slate-200 shadow-sm">
            <ChatPanel
              key={assistant.token}
              token={assistant.token}
              title={assistant.name}
              subtitle="Preview: questions here are logged like any visitor's"
              welcome={assistant.welcome_message}
            />
          </div>
        </div>
      </div>
    </>
  );
}
