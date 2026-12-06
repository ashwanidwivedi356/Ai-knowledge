import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ChatPanel } from "../components/ChatPanel";
import { Spinner } from "../components/ui";
import { errorMessage, publicAssistantApi } from "../services/api";
import type { PublicAssistant } from "../services/types";

/** Public visitor chat: /assistant/:token. No login. Works standalone and inside an iframe. */
export default function PublicAssistantPage() {
  const { token = "" } = useParams();
  const [info, setInfo] = useState<PublicAssistant | null>(null);
  const [error, setError] = useState("");
  const embedded = window.self !== window.top;

  useEffect(() => {
    publicAssistantApi
      .info(token)
      .then(setInfo)
      .catch((err) => setError(errorMessage(err, "This assistant is unavailable.")));
  }, [token]);

  if (error) {
    return (
      <div className="flex h-screen items-center justify-center bg-slate-50 p-6 text-center">
        <div className="max-w-sm">
          <p className="font-semibold text-slate-800">Assistant unavailable</p>
          <p className="mt-2 text-sm text-slate-500">{error}</p>
        </div>
      </div>
    );
  }
  if (!info) {
    return (
      <div className="flex h-screen items-center justify-center text-slate-400">
        <Spinner />
      </div>
    );
  }

  const chat = (
    <ChatPanel token={token} title={info.name} subtitle={`Answers from ${info.organization_name}'s documents`} welcome={info.welcome_message} />
  );

  if (embedded) return <div className="h-screen">{chat}</div>;
  return (
    <div className="flex h-screen items-center justify-center bg-slate-100 sm:p-6">
      <div className="h-full w-full max-w-2xl overflow-hidden bg-white sm:rounded-2xl sm:border sm:border-slate-200 sm:shadow-lg">{chat}</div>
    </div>
  );
}
