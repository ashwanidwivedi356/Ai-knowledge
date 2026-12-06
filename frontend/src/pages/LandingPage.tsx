import { Link } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { Logo } from "../layouts/DashboardLayout";

const steps = [
  { title: "Upload your PDFs", text: "Policies, handbooks and rules become a private, searchable knowledge base (up to 10 PDFs)." },
  { title: "Share your assistant", text: "Get a unique assistant link and an embed code for any web page. Visitors don't need an account." },
  { title: "Grounded decisions", text: "An LLM understands questions, decision models check each rule, and every answer cites its page." },
];

const flow: [string, string, string][] = [
  ["LLM", "Understands & decomposes the question", "bg-indigo-100 text-indigo-700"],
  ["Retrieval", "Finds passages in your documents only", "bg-sky-100 text-sky-700"],
  ["System 1", "Checks each rule in parallel: Boolean · Choice · Score", "bg-emerald-100 text-emerald-700"],
  ["App logic", "Combines the results into a verdict", "bg-slate-200 text-slate-700"],
  ["LLM", "Writes the answer with sources", "bg-indigo-100 text-indigo-700"],
];

export default function LandingPage() {
  const { user } = useAuth();
  return (
    <div className="min-h-screen bg-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-5">
        <Logo />
        <nav className="flex items-center gap-3 text-sm">
          {user ? (
            <Link to="/dashboard" className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-700">
              Open dashboard
            </Link>
          ) : (
            <>
              <Link to="/login" className="px-3 py-2 font-medium text-slate-600 hover:text-slate-900">
                Log in
              </Link>
              <Link to="/register" className="rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-700">
                Get started
              </Link>
            </>
          )}
        </nav>
      </header>

      <section className="mx-auto max-w-6xl px-6 pt-12 pb-16 lg:grid lg:grid-cols-2 lg:items-center lg:gap-12">
        <div>
          <p className="text-sm font-semibold text-indigo-600">AI Knowledge & Decision Assistant</p>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">
            Answers and decisions, grounded in your own documents.
          </h1>
          <p className="mt-5 text-lg text-slate-600">
            Turn internal PDFs into an assistant that answers questions with page-level citations, and checks
            eligibility rules with transparent, deterministic decision models instead of guesswork.
          </p>
          <div className="mt-8 flex gap-3">
            <Link to="/register" className="rounded-lg bg-indigo-600 px-5 py-3 font-medium text-white hover:bg-indigo-700">
              Create your assistant
            </Link>
            <Link to="/login" className="rounded-lg border border-slate-300 px-5 py-3 font-medium text-slate-700 hover:bg-slate-50">
              Log in
            </Link>
          </div>
        </div>
        <div className="mt-12 rounded-2xl border border-slate-200 bg-slate-50 p-6 lg:mt-0">
          <p className="mb-4 text-sm font-semibold text-slate-700">How a question is processed</p>
          <ol className="space-y-3">
            {flow.map(([who, what, style], i) => (
              <li key={i} className="flex items-center gap-3">
                <span className={`w-24 shrink-0 rounded-md px-2 py-1 text-center text-xs font-semibold ${style}`}>{who}</span>
                <span className="text-sm text-slate-700">{what}</span>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="border-t border-slate-100 bg-slate-50">
        <div className="mx-auto grid max-w-6xl gap-6 px-6 py-14 md:grid-cols-3">
          {steps.map((s, i) => (
            <div key={s.title} className="rounded-xl border border-slate-200 bg-white p-6">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-50 text-sm font-semibold text-indigo-600">
                {i + 1}
              </span>
              <h3 className="mt-4 font-semibold text-slate-900">{s.title}</h3>
              <p className="mt-2 text-sm text-slate-600">{s.text}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
