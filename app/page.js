"use client";

import { useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  Database,
  Download,
  FileText,
  Loader2,
  Play,
  Search,
  UploadCloud,
  X,
} from "lucide-react";

const ACCEPTED_EXTENSIONS = [
  ".docx",
  ".xlsx",
  ".txt",
  ".csv",
  ".pdf",
  ".pptx",
  ".jpg",
  ".jpeg",
  ".png",
  ".webp",
  ".tif",
  ".tiff",
];

function formatBytes(value) {
  if (!value) return "0 Ko";
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} Ko`;
  return `${(value / (1024 * 1024)).toFixed(1)} Mo`;
}

function normalizeFileKey(file) {
  return `${file.name}:${file.size}:${file.lastModified}`;
}

function Field({ label, value }) {
  return (
    <div className="field">
      <span>{label}</span>
      <strong>{value || "-"}</strong>
    </div>
  );
}

export default function Home() {
  const inputRef = useRef(null);
  const cameraInputRef = useRef(null);
  const [files, setFiles] = useState([]);
  const [isDragging, setIsDragging] = useState(false);
  const [savePostgres, setSavePostgres] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  const report = result?.report || [];
  const filteredReport = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return report;

    return report.filter((item) =>
      [
        item.file_name,
        item.summary,
        item.document_type,
        item.language,
        ...(item.tags || []),
        ...(item.entities || []),
      ]
        .join(" ")
        .toLowerCase()
        .includes(needle),
    );
  }, [query, report]);

  function addFiles(fileList) {
    const incoming = Array.from(fileList || []);
    setFiles((current) => {
      const existing = new Set(current.map(normalizeFileKey));
      const next = [...current];

      for (const file of incoming) {
        const lower = file.name.toLowerCase();
        const supported = ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
        const key = normalizeFileKey(file);

        if (supported && !existing.has(key)) {
          next.push(file);
          existing.add(key);
        }
      }

      return next;
    });
  }

  function removeFile(target) {
    setFiles((current) => current.filter((file) => normalizeFileKey(file) !== normalizeFileKey(target)));
  }

  function handleFileInputChange(event) {
    addFiles(event.target.files);
    event.target.value = "";
  }

  async function processFiles() {
    if (!files.length || isProcessing) return;

    setIsProcessing(true);
    setError("");
    setResult(null);

    const body = new FormData();
    for (const file of files) {
      body.append("files", file);
    }
    body.append("savePostgres", savePostgres ? "true" : "false");

    try {
      const response = await fetch("/api/process", {
        method: "POST",
        body,
      });

      const payload = await response.json();
      if (!response.ok) {
        throw new Error(payload.error || "Le traitement a échoué.");
      }

      setResult(payload);
    } catch (err) {
      setError(err.message || "Le traitement a échoué.");
    } finally {
      setIsProcessing(false);
    }
  }

  function clearAll() {
    setFiles([]);
    setResult(null);
    setError("");
    setQuery("");
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div>
          <p className="eyebrow">Reporting documentaire IA</p>
          <h1>Dépôt de documents</h1>
        </div>
        <a className="libraryLink" href="/documents">
          <Search size={17} />
          Bibliothèque
        </a>
        <div className={`statusPill ${isProcessing ? "busy" : result ? "ready" : ""}`}>
          {isProcessing ? <Loader2 size={16} className="spin" /> : result ? <CheckCircle2 size={16} /> : <FileText size={16} />}
          <span>
            {isProcessing
              ? "Traitement"
              : result
                ? `${report.length} traité${report.length > 1 ? "s" : ""}`
                : `${files.length} en attente`}
          </span>
        </div>
      </header>

      <section className="workspace">
        <aside className="panel uploadPanel">
          <div
            className={`dropZone ${isDragging ? "dragging" : ""}`}
            onDragOver={(event) => {
              event.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setIsDragging(false);
              addFiles(event.dataTransfer.files);
            }}
          >
            <UploadCloud size={34} />
            <div>
              <h2>{files.length ? `${files.length} fichier${files.length > 1 ? "s" : ""}` : "Fichiers"}</h2>
              <p>{ACCEPTED_EXTENSIONS.join(" ")}</p>
            </div>
            <button className="primaryButton" type="button" onClick={() => inputRef.current?.click()}>
              <UploadCloud size={18} />
              Sélectionner
            </button>
            <button className="secondaryButton" type="button" onClick={() => cameraInputRef.current?.click()}>
              <Camera size={18} />
              Prendre une photo
            </button>
            <input
              ref={inputRef}
              type="file"
              multiple
              accept={ACCEPTED_EXTENSIONS.join(",")}
              onChange={handleFileInputChange}
            />
            <input
              ref={cameraInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              onChange={handleFileInputChange}
            />
          </div>

          <div className="queueHeader">
            <span>File d'attente</span>
            <button className="ghostButton" type="button" onClick={clearAll} disabled={!files.length && !result && !error}>
              <X size={16} />
              Effacer
            </button>
          </div>

          <div className="fileQueue">
            {files.length ? (
              files.map((file) => (
                <div className="fileRow" key={normalizeFileKey(file)}>
                  <FileText size={18} />
                  <div>
                    <strong>{file.name}</strong>
                    <span>{formatBytes(file.size)}</span>
                  </div>
                  <button className="iconButton" type="button" title="Retirer" onClick={() => removeFile(file)}>
                    <X size={16} />
                  </button>
                </div>
              ))
            ) : (
              <div className="emptyState">Aucun fichier en attente.</div>
            )}
          </div>

          <label className="toggleRow">
            <input type="checkbox" checked={savePostgres} onChange={(event) => setSavePostgres(event.target.checked)} />
            <Database size={18} />
            <span>Enregistrer dans PostgreSQL</span>
          </label>

          <button className="runButton" type="button" onClick={processFiles} disabled={!files.length || isProcessing}>
            {isProcessing ? <Loader2 size={18} className="spin" /> : <Play size={18} />}
            {isProcessing ? "Traitement" : "Traiter"}
          </button>

          {error ? (
            <div className="errorBox">
              <AlertCircle size={18} />
              <span>{error}</span>
            </div>
          ) : null}

          {result?.errors?.length ? (
            <div className="errorBox">
              <AlertCircle size={18} />
              <span>
                {result.errors.length} erreur{result.errors.length > 1 ? "s" : ""}:{" "}
                {result.errors.map((item) => `${item.file_name || item.scope}: ${item.error}`).join(" | ")}
              </span>
            </div>
          ) : null}
        </aside>

        <section className="panel resultPanel">
          <div className="resultToolbar summaryToolbar">
            <label className="searchBox">
              <Search size={17} />
              <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Rechercher dans les résumés" />
            </label>

            <div className="downloadGroup">
              <a className={!result?.downloads?.json ? "disabled" : ""} href={result?.downloads?.json || "#"}>
                <Download size={16} />
                JSON FR
              </a>
              <a className={!result?.downloads?.original ? "disabled" : ""} href={result?.downloads?.original || "#"}>
                <Download size={16} />
                Original
              </a>
              <a className={!result?.downloads?.csv ? "disabled" : ""} href={result?.downloads?.csv || "#"}>
                <Download size={16} />
                CSV
              </a>
            </div>
          </div>

          <div className="documentGrid">
            {filteredReport.length ? (
              filteredReport.map((item) => (
                <article className="documentCard" key={`${item.file_hash}-${item.file_name}`}>
                  <div className="cardTop">
                    <div>
                      <h3>{item.file_name}</h3>
                      <p>{item.summary}</p>
                    </div>
                    <span className={item.needs_review ? "reviewBadge" : "okBadge"}>
                      {item.needs_review ? "À vérifier" : "Prêt"}
                    </span>
                  </div>
                  <div className="fieldGrid">
                    <Field label="Type" value={item.document_type} />
                    <Field label="Langue" value={item.language} />
                    <Field label="Date" value={item.main_document_date} />
                    <Field label="Caractères" value={item.characters_extracted?.toLocaleString?.() || item.characters_extracted} />
                    {item.sender_names?.length ? <Field label="Expéditeur" value={item.sender_names.join(", ")} /> : null}
                    {item.receiver_names?.length ? <Field label="Destinataire" value={item.receiver_names.join(", ")} /> : null}
                  </div>
                  <div className="tagRow">
                    {(item.tags || []).slice(0, 8).map((tag) => (
                      <span key={tag}>{tag}</span>
                    ))}
                  </div>
                </article>
              ))
            ) : (
              <div className="emptyOutput">Aucun résumé disponible.</div>
            )}
          </div>
        </section>
      </section>
    </main>
  );
}
