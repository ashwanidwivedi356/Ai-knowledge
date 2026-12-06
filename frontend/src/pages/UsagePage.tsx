import { useCallback, useEffect, useState } from "react";
import { Badge, Card, EmptyState, ErrorBanner, Spinner, StatCard, formatDate, statusLabel, statusTone } from "../components/ui";
import { PageHeader } from "../layouts/DashboardLayout";
import { analyticsApi, errorMessage } from "../services/api";
import type { AnalyticsOverview } from "../services/types";

export default function UsagePage() {
  const [stats, setStats] = useState<AnalyticsOverview | null>(null);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      setStats(await analyticsApi.overview());
    } catch (err) {
      setError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (error) return <ErrorBanner message={error} onRetry={load} />;
  if (!stats) return <div className="flex justify-center py-20 text-slate-400"><Spinner /></div>;

  const rate = stats.total_questions ? Math.round((stats.answered / stats.total_questions) * 100) : 0;
  const types = Object.entries(stats.by_question_type).sort((a, b) => b[1] - a[1]);
  const maxType = Math.max(1, ...types.map(([, n]) => n));

  return (
    <>
      <PageHeader title="Usage" description="How visitors use your assistant." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard label="Total questions" value={stats.total_questions} tone="indigo" />
        <StatCard label="Answered" value={stats.answered} tone="emerald" hint={`${rate}% of all questions`} />
        <StatCard label="Needs human review" value={stats.needs_review} tone="amber" hint="Missing info for a decision" />
        <StatCard label="Not in knowledge base" value={stats.no_answer} hint="Candidates for new documents" />
        <StatCard label="Decisions executed" value={stats.decisions_executed} hint="System 1 decision runs" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Question types">
          {types.length === 0 ? (
            <p className="text-sm text-slate-500">No questions yet.</p>
          ) : (
            <ul className="space-y-3">
              {types.map(([type, n]) => (
                <li key={type}>
                  <div className="flex justify-between text-sm">
                    <span className="text-slate-700">{type.replaceAll("_", " ")}</span>
                    <span className="tabular-nums text-slate-500">{n}</span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-slate-100">
                    <div className="h-full rounded-full bg-indigo-500" style={{ width: `${(n / maxType) * 100}%` }} />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Recent questions" className="lg:col-span-2">
          {stats.recent_questions.length === 0 ? (
            <EmptyState title="No questions yet" description="Questions asked through your assistant URL or embed appear here." />
          ) : (
            <ul className="-my-2 divide-y divide-slate-100">
              {stats.recent_questions.map((q) => (
                <li key={q.id} className="py-3">
                  <p className="text-sm text-slate-800">{q.question}</p>
                  <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                    <Badge tone={statusTone(q.status)}>{statusLabel(q.status)}</Badge>
                    {q.question_type && <Badge>{q.question_type.replaceAll("_", " ")}</Badge>}
                    {q.verdict && <Badge tone="indigo">{q.verdict.replaceAll("_", " ").toLowerCase()}</Badge>}
                    <span>{formatDate(q.created_at)}</span>
                    <span>· {q.latency_ms} ms</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}
