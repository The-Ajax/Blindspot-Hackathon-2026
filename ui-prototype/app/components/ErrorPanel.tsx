"use client";
import type { Ref } from "react";
import { CircleAlert } from "lucide-react";
import type { ComparisonError } from "../../lib/data/contract";
import { t } from "../../lib/i18n";

/**
 * Explains a failed comparison in plain words, says the documents are safe,
 * and offers clear next actions. Technical detail stays in a disclosure.
 */
export default function ErrorPanel({
  error,
  onRetry,
  onBack,
  onExample,
  ref,
}: {
  error: ComparisonError;
  onRetry?: () => void;
  onBack?: () => void;
  onExample?: () => void;
  ref?: Ref<HTMLDivElement>;
}) {
  const offerExample =
    error.kind === "not-configured" ||
    error.kind === "unreachable" ||
    error.kind === "ocr-unavailable";
  return (
    <div className="error-panel" role="alert" tabIndex={-1} ref={ref}>
      <h3>
        <CircleAlert size={24} aria-hidden="true" /> {t.errors.title}
      </h3>
      <p>{t.errors.kinds[error.kind] ?? t.errors.kinds.server}</p>
      {error.fileName && <p>{t.errors.fileNamed(error.fileName)}</p>}
      <p>{t.errors.keepSafe}</p>
      <div className="button-row">
        {onRetry && (
          <button type="button" className="button button-primary" onClick={onRetry}>
            {t.errors.tryAgain}
          </button>
        )}
        {onBack && (
          <button type="button" className="button button-secondary" onClick={onBack}>
            {t.errors.backToDocuments}
          </button>
        )}
        {offerExample && onExample && (
          <button type="button" className="button button-secondary" onClick={onExample}>
            {t.errors.openExample}
          </button>
        )}
      </div>
      {error.detail && error.detail !== error.kind && (
        <details className="disclosure helper-details">
          <summary>{t.errors.helperDetails}</summary>
          <p translate="no">
            {error.status ? `HTTP ${error.status}: ` : ""}
            {error.detail}
          </p>
        </details>
      )}
    </div>
  );
}
