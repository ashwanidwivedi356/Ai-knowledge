import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { Badge, Button, Card, EmptyState, ErrorBanner, Spinner, formatBytes, formatDate } from "../components/ui";
import { useToast } from "../hooks/useToast";
import { PageHeader } from "../layouts/DashboardLayout";
import { documentsApi, errorMessage } from "../services/api";
import type { DocumentItem, DocumentList } from "../services/types";

interface UploadState {
  name: string;
  progress: number;
  phase: "uploading" | "processing";
}

export default function KnowledgeBasePage() {
  const toast = useToast();
  const [data, setData] = useState<DocumentList | null>(null);
  const [loadError, setLoadError] = useState("");
  const [upload, setUpload] = useState<UploadState | null>(null);
  const [uploadErrors, setUploadErrors] = useState<string[]>([]);
  const [dragging, setDragging] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [reindexing, setReindexing] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const replaceInput = useRef<HTMLInputElement>(null);
  const replaceTarget = useRef<DocumentItem | null>(null);

  const load = useCallback(async () => {
    setLoadError("");
    try {
      setData(await documentsApi.list());
    } catch (err) {
      setLoadError(errorMessage(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const preCheck = (file: File): string | null => {
    if (!data) return null;
    if (!file.name.toLowerCase().endsWith(".pdf")) return `'${file.name}' is not a PDF file.`;
    if (file.size > data.limits.max_pdf_size_mb * 1024 * 1024)
      return `'${file.name}' is ${formatBytes(file.size)}. The maximum is ${data.limits.max_pdf_size_mb} MB.`;
    return null;
  };

  const uploadFiles = async (files: File[], replace?: DocumentItem) => {
    setUploadErrors([]);
    const errors: string[] = [];
    for (const file of files) {
      const problem = preCheck(file); // instant feedback; the server re-validates everything
      if (problem) {
        errors.push(problem);
        continue;
      }
      setUpload({ name: file.name, progress: 0, phase: "uploading" });
      try {
        await documentsApi.upload(
          file,
          (pct) => setUpload({ name: file.name, progress: pct, phase: pct >= 100 ? "processing" : "uploading" }),
          replace?.id,
        );
        toast(replace ? `Replaced ${replace.filename} with ${file.name}` : `${file.name} added to the knowledge base`, "success");
      } catch (err) {
        errors.push(errorMessage(err, `'${file.name}' could not be uploaded.`));
      }
    }
    setUpload(null);
    setUploadErrors(errors);
    await load();
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragging(false);
    void uploadFiles(Array.from(e.dataTransfer.files));
  };

  const remove = async (doc: DocumentItem) => {
    if (!window.confirm(`Delete '${doc.filename}'? Its content will no longer be used to answer questions.`)) return;
    setDeleting(doc.id);
    try {
      await documentsApi.remove(doc.id);
      toast(`${doc.filename} deleted`, "success");
      await load();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setDeleting(null);
    }
  };

  const reindex = async () => {
    setReindexing(true);
    try {
      const r = await documentsApi.reindex();
      toast(`Re-indexed ${r.reindexed_documents} document(s)`, "success");
      await load();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setReindexing(false);
    }
  };

  if (loadError) return <ErrorBanner message={loadError} onRetry={load} />;
  if (!data) return <div className="flex justify-center py-20 text-slate-400"><Spinner /></div>;

  const full = data.remaining_slots === 0;

  return (
    <>
      <PageHeader
        title="Knowledge Base"
        description="PDFs uploaded here are private to your organization. Your assistant answers only from them."
      />

      <div className="mb-4 flex flex-wrap gap-2 text-xs text-slate-600">
        <Badge tone={full ? "amber" : "indigo"}>
          {data.document_count} of {data.limits.max_documents} documents
        </Badge>
        <Badge>Max {data.limits.max_pages_per_pdf} pages per PDF</Badge>
        <Badge>Max {data.limits.max_pdf_size_mb} MB per PDF</Badge>
      </div>

      {data.stale_documents > 0 && (
        <div className="mb-4 flex items-center justify-between gap-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          <span>
            {data.stale_documents} document(s) were indexed with a different embedding model and are not searchable.
          </span>
          <Button variant="secondary" loading={reindexing} onClick={reindex}>
            Re-index now
          </Button>
        </div>
      )}

      <div
        onDragOver={(e) => {
          e.preventDefault();
          if (!full) setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={full ? (e) => e.preventDefault() : onDrop}
        className={`rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors ${dragging ? "border-indigo-400 bg-indigo-50" : "border-slate-300 bg-white"}`}
      >
        {upload ? (
          <div className="mx-auto max-w-sm">
            <p className="text-sm font-medium text-slate-800">{upload.name}</p>
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-100">
              <div className="h-full bg-indigo-600 transition-all" style={{ width: `${upload.progress}%` }} />
            </div>
            <p className="mt-2 flex items-center justify-center gap-2 text-xs text-slate-500">
              {upload.phase === "processing" ? (
                <>
                  <Spinner className="h-3 w-3" /> Extracting text, chunking and indexing…
                </>
              ) : (
                `Uploading… ${upload.progress}%`
              )}
            </p>
          </div>
        ) : full ? (
          <p className="text-sm text-slate-600">
            Your knowledge base is full. Delete or replace a document to add another.
          </p>
        ) : (
          <>
            <p className="font-medium text-slate-800">Drag PDFs here</p>
            <p className="mt-1 text-sm text-slate-500">or</p>
            <Button className="mt-3" onClick={() => fileInput.current?.click()}>
              Choose PDF files
            </Button>
          </>
        )}
        <input
          ref={fileInput}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          hidden
          onChange={(e) => {
            const files = Array.from(e.target.files ?? []);
            e.target.value = "";
            void uploadFiles(files);
          }}
        />
        <input
          ref={replaceInput}
          type="file"
          accept="application/pdf,.pdf"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file && replaceTarget.current) void uploadFiles([file], replaceTarget.current);
          }}
        />
      </div>

      {uploadErrors.length > 0 && (
        <div className="mt-4 space-y-2">
          {uploadErrors.map((e, i) => (
            <ErrorBanner key={i} message={e} />
          ))}
        </div>
      )}

      <Card title="Documents" className="mt-6">
        {data.documents.length === 0 ? (
          <EmptyState
            title="No documents yet"
            description="Upload policies, handbooks or rules. Each PDF is split into page-referenced passages your assistant can cite."
          />
        ) : (
          <div className="-mx-5 -my-5 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-100 text-xs text-slate-500 uppercase">
                <tr>
                  <th className="px-5 py-3 font-medium">File</th>
                  <th className="px-3 py-3 font-medium">Pages</th>
                  <th className="px-3 py-3 font-medium">Size</th>
                  <th className="px-3 py-3 font-medium">Passages</th>
                  <th className="px-3 py-3 font-medium">Uploaded</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.documents.map((doc) => (
                  <tr key={doc.id}>
                    <td className="px-5 py-3">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-slate-800">{doc.filename}</span>
                        <Badge tone={doc.status === "ready" ? "emerald" : "rose"}>{doc.status}</Badge>
                      </div>
                    </td>
                    <td className="px-3 py-3 tabular-nums text-slate-600">{doc.page_count}</td>
                    <td className="px-3 py-3 tabular-nums text-slate-600">{formatBytes(doc.size_bytes)}</td>
                    <td className="px-3 py-3 tabular-nums text-slate-600">{doc.chunk_count}</td>
                    <td className="px-3 py-3 text-slate-600">{formatDate(doc.updated_at)}</td>
                    <td className="px-5 py-3">
                      <div className="flex justify-end gap-2">
                        <Button
                          variant="secondary"
                          disabled={!!upload}
                          onClick={() => {
                            replaceTarget.current = doc;
                            replaceInput.current?.click();
                          }}
                        >
                          Replace
                        </Button>
                        <Button variant="danger" loading={deleting === doc.id} onClick={() => remove(doc)}>
                          Delete
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
