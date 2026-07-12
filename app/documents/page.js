"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileSearch,
  FilterX,
  Loader2,
  Maximize2,
  Minimize2,
  Pencil,
  RotateCcw,
  Save,
  Search,
  Trash2,
  X,
} from "lucide-react";

const PAGE_SIZE = 25;

const initialFilters = {
  q: "",
  document_type: "",
  language: "",
  sender: "",
  recipient: "",
  tag: "",
  file_extension: "",
  needs_review: "",
  is_deleted: "false",
  date_from: "",
  date_to: "",
  sort: "updated_desc",
};

function formatDate(value) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("fr-FR");
}

export default function DocumentLibrary() {
  const [filters, setFilters] = useState(initialFilters);
  const [appliedFilters, setAppliedFilters] = useState(initialFilters);
  const [page, setPage] = useState(0);
  const [data, setData] = useState({
    documents: [],
    total: 0,
    document_types: [],
    languages: [],
    file_extensions: [],
    tags: [],
    senders: [],
    recipients: [],
  });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [previewDocument, setPreviewDocument] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [editDocument, setEditDocument] = useState(null);
  const [editForm, setEditForm] = useState({});
  const [saving, setSaving] = useState(false);
  const [deletingHash, setDeletingHash] = useState("");
  const [restoringHash, setRestoringHash] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const previewDialogRef = useRef(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      setAppliedFilters(filters);
      setPage(0);
    }, 400);
    return () => clearTimeout(timer);
  }, [filters]);

  const queryString = useMemo(() => {
    const params = new URLSearchParams({
      limit: String(PAGE_SIZE),
      offset: String(page * PAGE_SIZE),
    });
    Object.entries(appliedFilters).forEach(([key, value]) => {
      if (value !== "") params.set(key, value);
    });
    return params.toString();
  }, [appliedFilters, page]);

  useEffect(() => {
    const controller = new AbortController();
    const loadDocuments = async () => {
      setLoading(true);
      setError("");
      try {
        const response = await fetch(`/api/documents?${queryString}`, { signal: controller.signal });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || payload.error || "Impossible de charger les documents.");
        setData(payload);
      } catch (requestError) {
        if (requestError.name !== "AbortError") setError(requestError.message);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    };
    loadDocuments();

    return () => {
      controller.abort();
    };
  }, [queryString, refreshKey]);

  useEffect(() => {
    if (!previewDocument) return undefined;
    const closeOnEscape = (event) => {
      if (event.key === "Escape") setPreviewDocument(null);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [previewDocument]);

  useEffect(() => {
    const syncFullscreenState = () => {
      setIsFullscreen(document.fullscreenElement === previewDialogRef.current);
    };
    document.addEventListener("fullscreenchange", syncFullscreenState);
    return () => document.removeEventListener("fullscreenchange", syncFullscreenState);
  }, []);

  const updateFilter = (key, value) => setFilters((current) => ({ ...current, [key]: value }));
  const openPreview = (document) => {
    setPreviewLoading(true);
    setPreviewDocument(document);
  };
  const openEditor = (document) => {
    setEditDocument(document);
    setEditForm({
      summary: document.summary || "",
      document_type: document.document_type || "",
      language: document.language || "",
      main_document_date: document.main_document_date || "",
      tags: (document.tags || []).join(", "),
      sender_names: (document.sender_names || []).join(", "),
      receiver_names: (document.receiver_names || []).join(", "),
      needs_review: Boolean(document.needs_review),
    });
  };
  const updateEditField = (key, value) => {
    setEditForm((current) => ({ ...current, [key]: value }));
  };
  const commaSeparatedValues = (value) => (
    value.split(",").map((item) => item.trim()).filter(Boolean)
  );
  const saveDocument = async (event) => {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const response = await fetch(`/api/documents/${editDocument.file_hash}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          summary: editForm.summary,
          document_type: editForm.document_type,
          language: editForm.language,
          main_document_date: editForm.main_document_date,
          tags: commaSeparatedValues(editForm.tags),
          sender_names: commaSeparatedValues(editForm.sender_names),
          receiver_names: commaSeparatedValues(editForm.receiver_names),
          needs_review: editForm.needs_review,
        }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Impossible de modifier le document.");
      setEditDocument(null);
      setRefreshKey((current) => current + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setSaving(false);
    }
  };
  const deleteDocument = async (document) => {
    const confirmed = window.confirm(
      `Supprimer « ${document.file_name} » de la bibliothèque ? Le fichier original sera conservé.`,
    );
    if (!confirmed) return;

    setDeletingHash(document.file_hash);
    setError("");
    try {
      const response = await fetch(`/api/documents/${document.file_hash}`, { method: "DELETE" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Impossible de supprimer le document.");
      if (previewDocument?.file_hash === document.file_hash) setPreviewDocument(null);
      setRefreshKey((current) => current + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setDeletingHash("");
    }
  };
  const restoreDocument = async (document) => {
    setRestoringHash(document.file_hash);
    setError("");
    try {
      const response = await fetch(`/api/documents/${document.file_hash}`, { method: "POST" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Impossible de restaurer le document.");
      setRefreshKey((current) => current + 1);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setRestoringHash("");
    }
  };
  const toggleFullscreen = async () => {
    if (document.fullscreenElement) {
      await document.exitFullscreen();
    } else if (previewDialogRef.current?.requestFullscreen) {
      await previewDialogRef.current.requestFullscreen();
    }
  };
  const languageOptions = Array.from(new Set(["French", "English", ...data.languages]));
  const firstDocument = data.total ? page * PAGE_SIZE + 1 : 0;
  const lastDocument = Math.min((page + 1) * PAGE_SIZE, data.total);
  const hasPreviousPage = page > 0;
  const hasNextPage = lastDocument < data.total;

  return (
    <main className="shell libraryShell">
      <header className="topbar libraryHeader">
        <div>
          <p className="eyebrow">Reporting documentaire IA</p>
          <h1>Bibliothèque documentaire</h1>
        </div>
        <Link className="libraryLink" href="/">
          <ArrowLeft size={17} />
          Dépôt
        </Link>
      </header>

      <section className="librarySurface">
        <div className="libraryToolbar">
          <label className="searchBox librarySearch">
            <Search size={18} />
            <input
              value={filters.q}
              onChange={(event) => updateFilter("q", event.target.value)}
              placeholder="Nom, résumé, tag, expéditeur, destinataire..."
            />
          </label>

          <div className="filterGrid">
            <label>
              <span>Type</span>
              <select value={filters.document_type} onChange={(event) => updateFilter("document_type", event.target.value)}>
                <option value="">Tous</option>
                {data.document_types.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <label>
              <span>Langue</span>
              <select value={filters.language} onChange={(event) => updateFilter("language", event.target.value)}>
                <option value="">Toutes</option>
                {languageOptions.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <label>
              <span>Expéditeur</span>
              <input
                list="sender-options"
                value={filters.sender}
                onChange={(event) => updateFilter("sender", event.target.value)}
                placeholder="Nom"
              />
              <datalist id="sender-options">
                {data.senders.map((value) => <option key={value} value={value} />)}
              </datalist>
            </label>
            <label>
              <span>Destinataire</span>
              <input
                list="recipient-options"
                value={filters.recipient}
                onChange={(event) => updateFilter("recipient", event.target.value)}
                placeholder="Nom"
              />
              <datalist id="recipient-options">
                {data.recipients.map((value) => <option key={value} value={value} />)}
              </datalist>
            </label>
            <label>
              <span>Tag / sujet</span>
              <select value={filters.tag} onChange={(event) => updateFilter("tag", event.target.value)}>
                <option value="">Tous</option>
                {data.tags.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>
            <label>
              <span>Format</span>
              <select value={filters.file_extension} onChange={(event) => updateFilter("file_extension", event.target.value)}>
                <option value="">Tous</option>
                {data.file_extensions.map((value) => (
                  <option key={value} value={value}>{value.replace(".", "").toUpperCase()}</option>
                ))}
              </select>
            </label>
            <label>
              <span>Statut</span>
              <select value={filters.needs_review} onChange={(event) => updateFilter("needs_review", event.target.value)}>
                <option value="">Tous</option>
                <option value="false">Prêt</option>
                <option value="true">À vérifier</option>
              </select>
            </label>
            <label>
              <span>Suppression</span>
              <select value={filters.is_deleted} onChange={(event) => updateFilter("is_deleted", event.target.value)}>
                <option value="false">Actifs</option>
                <option value="true">Supprimés</option>
              </select>
            </label>
            <label>
              <span>Du</span>
              <input type="date" value={filters.date_from} onChange={(event) => updateFilter("date_from", event.target.value)} />
            </label>
            <label>
              <span>Au</span>
              <input type="date" value={filters.date_to} onChange={(event) => updateFilter("date_to", event.target.value)} />
            </label>
            <label>
              <span>Trier par</span>
              <select value={filters.sort} onChange={(event) => updateFilter("sort", event.target.value)}>
                <option value="updated_desc">Ajout récent</option>
                <option value="updated_asc">Ajout ancien</option>
                <option value="document_desc">Document récent</option>
                <option value="name_asc">Nom A-Z</option>
              </select>
            </label>
            <button className="clearFilters" type="button" onClick={() => setFilters(initialFilters)}>
              <FilterX size={18} />
              Réinitialiser
            </button>
          </div>
        </div>

        <div className="librarySummary">
          <span>
            {data.total} document{data.total > 1 ? "s" : ""}
            {data.total ? ` · ${firstDocument}-${lastDocument}` : ""}
          </span>
          <div className="librarySummaryActions">
            {loading ? <Loader2 size={18} className="spin" /> : null}
            <button
              type="button"
              className="pageButton"
              disabled={!hasPreviousPage || loading}
              onClick={() => setPage((current) => current - 1)}
              title="Page précédente"
            >
              <ChevronLeft size={18} />
            </button>
            <button
              type="button"
              className="pageButton"
              disabled={!hasNextPage || loading}
              onClick={() => setPage((current) => current + 1)}
              title="Page suivante"
            >
              <ChevronRight size={18} />
            </button>
          </div>
        </div>

        {error ? (
          <div className="errorBox libraryError">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        ) : null}

        <div className="libraryTableWrap">
          <table className="libraryTable">
            <thead>
              <tr>
                <th>Document</th>
                <th>Type</th>
                <th>Date</th>
                <th>Expéditeur</th>
                <th>Destinataire</th>
                <th>Tags</th>
                <th>Ajouté</th>
                <th>Supprimé</th>
                <th aria-label="Actions" />
              </tr>
            </thead>
            <tbody>
              {data.documents.map((document) => (
                <tr key={document.file_hash}>
                  <td className="documentIdentity">
                    <FileSearch size={19} />
                    <div>
                      <strong>{document.file_name}</strong>
                      <span>{document.summary || "Aucun résumé"}</span>
                    </div>
                  </td>
                  <td>
                    <span className="typeLabel">{document.document_type || "-"}</span>
                    <small>{document.language || "-"}</small>
                  </td>
                  <td>{document.main_document_date || "-"}</td>
                  <td>{document.sender_names?.join(", ") || "-"}</td>
                  <td>{document.receiver_names?.join(", ") || "-"}</td>
                  <td>
                    <div className="compactTags">
                      {(document.tags || []).slice(0, 4).map((tag) => <span key={tag}>{tag}</span>)}
                    </div>
                  </td>
                  <td>{formatDate(document.db_updated_at)}</td>
                  <td>
                    <span className={document.is_deleted ? "deletedBadge" : "activeBadge"}>
                      {document.is_deleted ? "Oui" : "Non"}
                    </span>
                  </td>
                  <td>
                    <div className="documentActions">
                      {document.is_deleted ? (
                        <button
                          className="documentAction restoreAction"
                          type="button"
                          title="Restaurer"
                          disabled={restoringHash === document.file_hash}
                          onClick={() => restoreDocument(document)}
                        >
                          {restoringHash === document.file_hash
                            ? <Loader2 size={17} className="spin" />
                            : <RotateCcw size={17} />}
                        </button>
                      ) : (
                        <>
                          <button
                            className="documentAction"
                            type="button"
                            title="Aperçu"
                            onClick={() => openPreview(document)}
                          >
                            <Eye size={18} />
                          </button>
                          <button
                            className="documentAction"
                            type="button"
                            title="Modifier les champs"
                            onClick={() => openEditor(document)}
                          >
                            <Pencil size={17} />
                          </button>
                          <a
                            className="documentAction"
                            href={`/api/documents/${document.file_hash}/download`}
                            title="Télécharger"
                          >
                            <Download size={18} />
                          </a>
                          <button
                            className="documentAction dangerAction"
                            type="button"
                            title="Supprimer"
                            disabled={deletingHash === document.file_hash}
                            onClick={() => deleteDocument(document)}
                          >
                            {deletingHash === document.file_hash
                              ? <Loader2 size={17} className="spin" />
                              : <Trash2 size={17} />}
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!loading && !data.documents.length ? <div className="emptyOutput">Aucun document ne correspond aux filtres.</div> : null}
        </div>
      </section>

      {previewDocument ? (
        <div className="previewBackdrop" role="presentation" onMouseDown={() => setPreviewDocument(null)}>
          <section
            className="previewDialog"
            ref={previewDialogRef}
            role="dialog"
            aria-modal="true"
            aria-label={`Aperçu de ${previewDocument.file_name}`}
            onMouseDown={(event) => event.stopPropagation()}
          >
            <header className="previewHeader">
              <div>
                <strong>{previewDocument.file_name}</strong>
                <span>{previewDocument.document_type || previewDocument.file_extension}</span>
              </div>
              <div className="previewCommands">
                <a
                  className="documentAction"
                  href={`/api/documents/${previewDocument.file_hash}/download`}
                  title="Télécharger"
                >
                  <Download size={18} />
                </a>
                <button
                  className="documentAction"
                  type="button"
                  title={isFullscreen ? "Quitter le plein écran" : "Plein écran"}
                  onClick={toggleFullscreen}
                >
                  {isFullscreen ? <Minimize2 size={18} /> : <Maximize2 size={18} />}
                </button>
                <button
                  className="documentAction"
                  type="button"
                  title="Fermer"
                  onClick={() => setPreviewDocument(null)}
                >
                  <X size={19} />
                </button>
              </div>
            </header>
            <div className="previewBody">
              {previewLoading ? (
                <div className="previewLoading" role="status">
                  <Loader2 size={30} className="spin" />
                  <strong>Chargement de l&apos;aperçu...</strong>
                  <span>La préparation du document peut prendre quelques secondes.</span>
                </div>
              ) : null}
              <iframe
                className={`previewFrame${previewLoading ? " loading" : ""}`}
                src={`/api/documents/${previewDocument.file_hash}/preview`}
                title={`Aperçu de ${previewDocument.file_name}`}
                onLoad={() => setPreviewLoading(false)}
              />
            </div>
          </section>
        </div>
      ) : null}

      {editDocument ? (
        <div className="previewBackdrop" role="presentation" onMouseDown={() => !saving && setEditDocument(null)}>
          <form
            className="editDialog"
            role="dialog"
            aria-modal="true"
            aria-label={`Modifier ${editDocument.file_name}`}
            onSubmit={saveDocument}
            onMouseDown={(event) => event.stopPropagation()}
          >
            <header className="previewHeader">
              <div>
                <strong>Modifier les champs</strong>
                <span>{editDocument.file_name}</span>
              </div>
              <button
                className="documentAction"
                type="button"
                title="Fermer"
                disabled={saving}
                onClick={() => setEditDocument(null)}
              >
                <X size={19} />
              </button>
            </header>

            <div className="editFields">
              <label className="wideField">
                <span>Résumé</span>
                <textarea
                  rows={5}
                  value={editForm.summary}
                  onChange={(event) => updateEditField("summary", event.target.value)}
                />
              </label>
              <label>
                <span>Type</span>
                <input value={editForm.document_type} onChange={(event) => updateEditField("document_type", event.target.value)} />
              </label>
              <label>
                <span>Langue</span>
                <input value={editForm.language} onChange={(event) => updateEditField("language", event.target.value)} />
              </label>
              <label>
                <span>Date du document</span>
                <input
                  value={editForm.main_document_date}
                  onChange={(event) => updateEditField("main_document_date", event.target.value)}
                  placeholder="2026-06-15"
                />
              </label>
              <label>
                <span>Tags, séparés par des virgules</span>
                <input value={editForm.tags} onChange={(event) => updateEditField("tags", event.target.value)} />
              </label>
              <label>
                <span>Expéditeurs, séparés par des virgules</span>
                <input value={editForm.sender_names} onChange={(event) => updateEditField("sender_names", event.target.value)} />
              </label>
              <label>
                <span>Destinataires, séparés par des virgules</span>
                <input value={editForm.receiver_names} onChange={(event) => updateEditField("receiver_names", event.target.value)} />
              </label>
              <label className="reviewToggle">
                <input
                  type="checkbox"
                  checked={editForm.needs_review}
                  onChange={(event) => updateEditField("needs_review", event.target.checked)}
                />
                <span>Marquer comme à vérifier</span>
              </label>
            </div>

            <footer className="editFooter">
              <button className="ghostButton" type="button" disabled={saving} onClick={() => setEditDocument(null)}>
                Annuler
              </button>
              <button className="primaryButton editSaveButton" type="submit" disabled={saving}>
                {saving ? <Loader2 size={18} className="spin" /> : <Save size={18} />}
                Enregistrer
              </button>
            </footer>
          </form>
        </div>
      ) : null}
    </main>
  );
}
