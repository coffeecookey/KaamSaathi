// Upload screen (UC-13): pick a company slug, optional model numbers and
// manual name, choose a PDF and send it to /ingest; shows the indexed
// result or an error. No login; anyone can upload a manual here.
"use client";

import { useState } from "react";
import { IngestError, postIngest } from "@/lib/api";
import { COMPANY_SLUG_PATTERN, MANUAL_NAME_MAX_CHARS, PDF_MAX_BYTES } from "@/lib/config";
import { t } from "@/lib/i18n";
import type { IngestResponse } from "@/lib/types";

type Status = "idle" | "uploading" | "done" | "error";

export default function UploadPage() {
  const [company, setCompany] = useState("demo");
  const [models, setModels] = useState("");
  const [manualName, setManualName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [status, setStatus] = useState<Status>("idle");
  const [result, setResult] = useState<IngestResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState("");

  const valid = Boolean(file && file.name.endsWith(".pdf") && file.size <= PDF_MAX_BYTES && COMPANY_SLUG_PATTERN.test(company));

  async function handleSubmit() {
    if (!valid || !file) return;
    setStatus("uploading");
    const form = new FormData();
    form.set("file", file);
    form.set("company", company);
    if (models.trim()) form.set("models", models.trim());
    if (manualName.trim()) form.set("manual_name", manualName.trim().slice(0, MANUAL_NAME_MAX_CHARS));
    try {
      setResult(await postIngest(form));
      setStatus("done");
    } catch (error) {
      setErrorMessage(error instanceof IngestError ? error.message : t("chat.network.lost"));
      setStatus("error");
    }
  }

  return (
    <main className="upload-page">
      <h1>{t("upload.heading")}</h1>
      <UploadForm
        company={company} setCompany={setCompany} models={models} setModels={setModels}
        manualName={manualName} setManualName={setManualName} file={file} setFile={setFile}
      />
      <button type="button" className="upload-form__submit" disabled={!valid || status === "uploading"} onClick={handleSubmit}>
        {status === "uploading" ? t("upload.progress") : t("upload.submit")}
      </button>
      {status === "done" && result && <UploadResultPanel result={result} />}
      {status === "error" && <div className="upload-result upload-result--error">{errorMessage}</div>}
    </main>
  );
}

type FormProps = {
  company: string; setCompany: (v: string) => void;
  models: string; setModels: (v: string) => void;
  manualName: string; setManualName: (v: string) => void;
  file: File | null; setFile: (f: File | null) => void;
};

/** The upload form's fields: company slug, optional models/name, PDF picker. */
function UploadForm({ company, setCompany, models, setModels, manualName, setManualName, file, setFile }: FormProps) {
  return (
    <div className="upload-form">
      <label className="upload-form__field">
        {t("upload.company.label")}
        <input value={company} onChange={(e) => setCompany(e.target.value.toLowerCase().replace(/\s+/g, "_"))} />
      </label>
      <label className="upload-form__field">
        {t("upload.models.label")}
        <input value={models} onChange={(e) => setModels(e.target.value)} placeholder="AR18TY3, AR24TY3" />
      </label>
      <label className="upload-form__field">
        {t("upload.manualName.label")}
        <input value={manualName} onChange={(e) => setManualName(e.target.value)} />
      </label>
      <label className="upload-form__field">
        {t("upload.file.label")}
        <input type="file" accept="application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
      </label>
    </div>
  );
}

/** The green result panel after a successful (or duplicate) index (UC-13). */
function UploadResultPanel({ result }: { result: IngestResponse }) {
  return (
    <div className="upload-result upload-result--success">
      <p>{result.status === "duplicate" ? t("upload.result.duplicate") : t("upload.result.indexed")}</p>
      <p>{t("upload.result.manual", { name: result.manual_name })}</p>
      <p>{t("upload.result.company", { company: result.company })}</p>
      <p>{t("upload.result.pages", { pages: result.pages })}</p>
      <p>{t("upload.result.chunks", { chunks: result.chunks })}</p>
      <p>{t("upload.result.models", { models: result.models.join(", ") || t("upload.result.noneFound") })}</p>
      <p>{t("upload.result.errorCodes", { codes: result.error_codes_found.slice(0, 20).join(", ") || t("upload.result.noneFound") })}</p>
      {result.warnings.map((warning) => (
        <p key={warning} className="upload-result__warning">{warning}</p>
      ))}
      <a className="upload-result__link" href={`/?company=${result.company}`}>{t("upload.result.askLink")}</a>
    </div>
  );
}
