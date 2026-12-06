import { useEffect, useRef, useState, type FormEvent } from "react";
import { errorMessage, publicAssistantApi } from "../services/api";
import type { AskResponse, DecisionResult, PipelineStep } from "../services/types";
import { Badge, Spinner, statusLabel, statusTone } from "./ui";

interface Message {
  id: string;
  role: "user" | "assistant" | "error";
  text: string;
  response?: AskResponse;
}

const componentStyle: Record<PipelineStep["component"], { label: string; tone: "indigo" | "emerald" | "sky" | "slate" }> = {
  llm: { label: "LLM", tone: "indigo" },
  system1: { label: "System 1", tone: "emerald" },
  retrieval: { label: "Retrieval", tone: "sky" },
  application: { label: "App logic", tone: "slate" },
};

const outcomeStyle: Record<string, { label: string; tone: "emerald" | "rose" | "amber" | "slate" }> = {
  TRUE: { label: "Met", tone: "emerald" },
  FALSE: { label: "Not met", tone: "rose" },
  UNKNOWN: { label: "Unknown", tone: "amber" },
  ERROR: { label: "Error", tone: "slate" },
};

const verdictStyle: Record<string, { label: string; tone: "emerald" | "rose" | "amber" | "slate" }> = {
  ELIGIBLE: { label: "Eligible", tone: "emerald" },
  NOT_ELIGIBLE: { label: "Not eligible", tone: "rose" },
  INSUFFICIENT_INFORMATION: { label: "More information needed", tone: "amber" },
  NO_APPLICABLE_POLICY: { label: "No applicable policy", tone: "slate" },
};

function AnswerText({ text }: { text: string }) {
  return (
    <div className="space-y-1 text-sm leading-relaxed whitespace-pre-wrap text-slate-800">
      {text.split("\n").map((line, i) =>
        line.trim().startsWith("- ") ? (
          <div key={i} className="flex gap-2 pl-1">
            <span className="text-slate-400">•</span>
            <span>{line.trim().slice(2)}</span>
          </div>
        ) : (
          <p key={i}>{line || " "}</p>
        ),
      )}
    </div>
  );
}

function DecisionTable({ decision }: { decision: DecisionResult }) {
  const verdict = verdictStyle[decision.verdict] ?? { label: decision.verdict, tone: "slate" as const };
  const target = decision.target_category;
  const conditions = decision.conditions.filter(
    (c) => !target || !c.category || c.category.toLowerCase() === target.toLowerCase(),
  );
  return (
    <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
        <span className="font-semibold text-slate-700">Decision{target ? `: ${target}` : ""}</span>
        <Badge tone={verdict.tone}>{verdict.label}</Badge>
        <span className="text-slate-500">{decision.parallel_tasks} decisions evaluated in parallel</span>
      </div>
      <ul className="space-y-1.5">
        {conditions.map((c) => {
          const o = outcomeStyle[c.outcome] ?? outcomeStyle.ERROR;
          return (
            <li key={c.id} className="flex items-start gap-2 text-xs">
              <Badge tone={o.tone}>{o.label}</Badge>
              <span className="text-slate-700">
                {c.requirement.replaceAll("_", " ")}
                {c.user_value !== null && <span className="text-slate-500"> — you: {String(c.user_value)}</span>}
                {c.source && <span className="block text-[11px] text-slate-400">{c.source}</span>}
              </span>
            </li>
          );
        })}
      </ul>
      {decision.scores.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-2 border-t border-slate-200 pt-2 text-[11px] text-slate-500">
          {decision.scores.map((s) => (
            <span key={s.category}>
              {s.category}: support {Math.round(s.support_score * 100)}% · confidence {Math.round(s.confidence * 100)}%
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

function PipelineTrace({ steps }: { steps: PipelineStep[] }) {
  return (
    <details className="mt-2 text-xs">
      <summary className="cursor-pointer text-slate-500 select-none hover:text-slate-700">How this answer was produced</summary>
      <ol className="mt-2 space-y-1.5 border-l-2 border-slate-200 pl-3">
        {steps.map((s, i) => {
          const c = componentStyle[s.component];
          return (
            <li key={i}>
              <div className="flex items-center gap-2">
                <Badge tone={c.tone}>{c.label}</Badge>
                <span className="font-medium text-slate-700">{s.step}</span>
                {s.duration_ms > 0 && <span className="text-slate-400 tabular-nums">{Math.round(s.duration_ms)} ms</span>}
              </div>
              {s.detail && <p className="mt-0.5 text-slate-500">{s.detail}</p>}
            </li>
          );
        })}
      </ol>
    </details>
  );
}

function AssistantMessage({ message }: { message: Message }) {
  const r = message.response;
  if (!r) return <AnswerText text={message.text} />;
  return (
    <div>
      <div className="mb-1.5 flex flex-wrap items-center gap-1.5">
        <Badge tone={statusTone(r.status)}>{statusLabel(r.status)}</Badge>
        {r.question_type && <Badge>{r.question_type.replaceAll("_", " ")}</Badge>}
        {r.degraded && <Badge tone="amber">simplified mode</Badge>}
      </div>
      <AnswerText text={r.answer} />
      {r.decision && <DecisionTable decision={r.decision} />}
      {r.references.length > 0 && (
        <div className="mt-3">
          <p className="mb-1 text-xs font-semibold text-slate-600">Sources</p>
          <ul className="space-y-1">
            {r.references.map((ref) => (
              <li key={ref.citation} title={ref.snippet} className="flex items-center gap-1.5 text-xs text-indigo-700">
                <svg className="h-3.5 w-3.5 shrink-0" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
                  <path d="M4 2h8l4 4v12H4V2zm8 1.5V7h3.5L12 3.5z" />
                </svg>
                {ref.citation}
              </li>
            ))}
          </ul>
        </div>
      )}
      <PipelineTrace steps={r.pipeline} />
    </div>
  );
}

export function ChatPanel({ token, title, subtitle, welcome, suggestions = [] }: {
  token: string;
  title: string;
  subtitle?: string;
  welcome: string;
  suggestions?: string[];
}) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const send = async (question: string) => {
    const q = question.trim();
    if (!q || busy) return;
    setInput("");
    setMessages((m) => [...m, { id: crypto.randomUUID(), role: "user", text: q }]);
    setBusy(true);
    try {
      const response = await publicAssistantApi.ask(token, q);
      setMessages((m) => [...m, { id: response.question_id, role: "assistant", text: response.answer, response }]);
    } catch (err) {
      setMessages((m) => [...m, { id: crypto.randomUUID(), role: "error", text: errorMessage(err) }]);
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void send(input);
  };

  return (
    <div className="flex h-full min-h-0 flex-col bg-white">
      <header className="flex items-center gap-3 border-b border-slate-200 bg-indigo-600 px-4 py-3 text-white">
        <div className="flex h-9 w-9 items-center justify-center rounded-full bg-white/20 font-semibold">
          {title.charAt(0).toUpperCase()}
        </div>
        <div className="min-w-0">
          <p className="truncate font-semibold">{title}</p>
          {subtitle && <p className="truncate text-xs text-indigo-100">{subtitle}</p>}
        </div>
      </header>

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4">
        <div className="max-w-[90%] rounded-2xl rounded-tl-sm bg-slate-100 px-4 py-3 text-sm text-slate-800">{welcome}</div>
        {messages.length === 0 && suggestions.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <button
                key={s}
                onClick={() => void send(s)}
                className="rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-left text-xs text-indigo-700 hover:bg-indigo-100"
              >
                {s}
              </button>
            ))}
          </div>
        )}
        {messages.map((m) =>
          m.role === "user" ? (
            <div key={m.id} className="flex justify-end">
              <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-indigo-600 px-4 py-2.5 text-sm text-white">{m.text}</div>
            </div>
          ) : m.role === "error" ? (
            <div key={m.id} role="alert" className="max-w-[90%] rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {m.text}
            </div>
          ) : (
            <div key={m.id} className="max-w-[95%] rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-4 py-3 shadow-sm">
              <AssistantMessage message={m} />
            </div>
          ),
        )}
        {busy && (
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <Spinner className="h-4 w-4" /> Searching the knowledge base…
          </div>
        )}
        <div ref={bottom} />
      </div>

      <form onSubmit={onSubmit} className="flex gap-2 border-t border-slate-200 p-3">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          maxLength={1000}
          placeholder="Ask a question…"
          aria-label="Your question"
          className="min-w-0 flex-1 rounded-full border border-slate-300 px-4 py-2 text-sm focus:border-indigo-500 focus:ring-2 focus:ring-indigo-200 focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="rounded-full bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:bg-indigo-300"
        >
          Send
        </button>
      </form>
    </div>
  );
}
