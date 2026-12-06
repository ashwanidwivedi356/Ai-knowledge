import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Badge, Card, ErrorBanner, Spinner, StatCard } from "../components/ui";
import { useAuth } from "../hooks/useAuth";
import { PageHeader } from "../layouts/DashboardLayout";
import { analyticsApi, assistantApi, documentsApi, errorMessage } from "../services/api";
import type { AnalyticsOverview, AssistantInfo, DocumentList } from "../services/types";

export default function OverviewPage() {
  const { organization } = useAuth();
  const [data, setData] = useState<{ stats: AnalyticsOverview; docs: DocumentList; assistant: AssistantInfo } | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const [stats, docs, assistant] = await Promise.all([analyticsApi.overview(), documentsApi.list(), assistantApi.get()]);
      setData({ stats, docs, assistant });
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) return <ErrorBanner message={error} onRetry={load} />;
  if (!data) return <div className="flex justify-center py-20 text-slate-400"><Spinner /></div>;

  const { stats, docs, assistant } = data;
  const checklist = [
    { done: docs.document_count > 0, label: "Upload at least one PDF", to: "/dashboard/knowledge-base" },
    { done: true, label: "Your assistant URL is ready", to: "/dashboard/assistant" },
    { done: stats.total_questions > 0, label: "Ask your assistant a first question", to: "/dashboard/assistant" },
  ];

  return (
    <>
      <PageHeader title={`Welcome, ${organization?.name ?? ""}`} description="Your knowledge base, assistant and usage at a glance." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Documents" value={`${docs.document_count} / ${docs.limits.max_documents}`} hint={`${docs.remaining_slots} slots left`} />
        <StatCard label="Questions asked" value={stats.total_questions} tone="indigo" />
        <StatCard label="Answered" value={stats.answered} tone="emerald" hint={`${stats.needs_review} need review`} />
        <StatCard label="Not in knowledge base" value={stats.no_answer} tone="amber" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title="Assistant status">
          <div className="flex items-center gap-2">
            <Badge tone={assistant.is_active ? "emerald" : "rose"}>{assistant.is_active ? "Active" : "Disabled"}</Badge>
            <span className="font-medium text-slate-800">{assistant.name}</span>
          </div>
          <p className="mt-3 truncate rounded-lg bg-slate-50 px-3 py-2 font-mono text-xs text-slate-600">{assistant.assistant_url}</p>
          <div className="mt-4 flex gap-4 text-sm">
            <a href={assistant.assistant_url} target="_blank" rel="noreferrer" className="font-medium text-indigo-600 hover:underline">
              Open assistant ↗
            </a>
            <Link to="/dashboard/assistant" className="font-medium text-slate-600 hover:underline">
              Embed code & settings
            </Link>
          </div>
        </Card>
        <Card title="Getting started">
          <ul className="space-y-3">
            {checklist.map((c) => (
              <li key={c.label} className="flex items-center gap-3 text-sm">
                <span className={`flex h-5 w-5 items-center justify-center rounded-full text-xs ${c.done ? "bg-emerald-500 text-white" : "border border-slate-300"}`}>
                  {c.done ? "✓" : ""}
                </span>
                <Link to={c.to} className={c.done ? "text-slate-500" : "font-medium text-slate-800 hover:underline"}>
                  {c.label}
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
