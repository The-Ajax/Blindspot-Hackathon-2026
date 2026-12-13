"use client";
import { useState } from "react";
import { Check, Clock, Copy, Crosshair, Eye, NotebookPen } from "lucide-react";
import type { Finding, ReviewDocument, Source } from "../../lib/data/contract";
import {
  describe,
  shortTitle,
  urgency,
  type ReviewStatus,
} from "../../lib/findings";
import { formatDate, t } from "../../lib/i18n";

export function UrgencyBadge({ severity }: { severity: string }) {
  const info = urgency(severity);
  return (
    <span className={`urgency urgency-${info.tone}`}>
      <span className="dot" aria-hidden="true" />
      {info.label}
    </span>
  );
}

export function StatusChip({ status }: { status: ReviewStatus }) {
  if (status === "open") return null;
  return (
    <span className={`status-chip status-${status}`}>
      {status === "done" ? (
        <Check size={16} aria-hidden="true" />
      ) : (
        <Clock size={16} aria-hidden="true" />
      )}
      {t.review.status[status]}
    </span>
  );
}

type Props = {
  finding: Finding;
  number: number;
  total: number;
  expanded: boolean;
  status: ReviewStatus;
  note: string;
  documents: ReviewDocument[];
  shownDocId: string | null;
  isLast: boolean;
  /** Registers the heading button so the workspace can move focus to it. */
  registerHeader?: (element: HTMLButtonElement | null) => void;
  onSelect: () => void;
  onShowSource: (source: Source) => void;
  onStatus: (status: ReviewStatus) => void;
  onNote: (note: string) => void;
  onDoneAndNext: () => void;
};

/**
 * One difference, presented like a comment in the margin of a document:
 * a short title, one plain sentence, the two conflicting values, and
 * everything else one step away.
 */
export default function FindingCard({
  finding,
  number,
  total,
  expanded,
  status,
  note,
  documents,
  shownDocId,
  isLast,
  registerHeader,
  onSelect,
  onShowSource,
  onStatus,
  onNote,
  onDoneAndNext,
}: Props) {
  const bodyId = `finding-body-${finding.id}`;
  return (
    <li
      className={`finding${expanded ? " is-selected" : ""}${status === "done" ? " is-done" : ""}`}
    >
      <h3 className="finding-heading">
        <button
          type="button"
          ref={registerHeader}
          className="finding-toggle"
          aria-expanded={expanded}
          aria-controls={bodyId}
          onClick={onSelect}
        >
          <span className="finding-number" aria-hidden="true">
            {number}
          </span>
          <span className="finding-head-text">
            <span className="visually-hidden">
              {t.review.differenceOf(number, total)}:{" "}
            </span>
            <span className="finding-title">{shortTitle(finding)}</span>
            <span className="finding-summary">{describe(finding)}</span>
            <span className="finding-meta">
              <UrgencyBadge severity={finding.severity} />
              <StatusChip status={status} />
            </span>
          </span>
        </button>
      </h3>
      {expanded && (
        <FindingBody
          finding={finding}
          status={status}
          note={note}
          documents={documents}
          shownDocId={shownDocId}
          isLast={isLast}
          bodyId={bodyId}
          onShowSource={onShowSource}
          onStatus={onStatus}
          onNote={onNote}
          onDoneAndNext={onDoneAndNext}
        />
      )}
    </li>
  );
}

function FindingBody({
  finding,
  status,
  note,
  documents,
  shownDocId,
  isLast,
  bodyId,
  onShowSource,
  onStatus,
  onNote,
  onDoneAndNext,
}: Pick<
  Props,
  | "finding"
  | "status"
  | "note"
  | "documents"
  | "shownDocId"
  | "isLast"
  | "onShowSource"
  | "onStatus"
  | "onNote"
  | "onDoneAndNext"
> & { bodyId: string }) {
  const [copied, setCopied] = useState(false);
  const [noteOpen, setNoteOpen] = useState(() => note.trim().length > 0);
  const info = urgency(finding.severity);
  const sources: [string, Source][] = [
    ["A", finding.a],
    ["B", finding.b],
  ];

  async function copyQuestion() {
    try {
      await navigator.clipboard.writeText(finding.followUpQuestion);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="finding-body" id={bodyId}>
      <ol className="sources">
        {sources.map(([letter, source]) => {
          const doc = documents.find((item) => item.id === source.docId);
          const date = formatDate(doc?.docDate) ?? t.review.undated;
          const shown = shownDocId === source.docId;
          const empty = !source.value.trim();
          return (
            <li
              key={letter}
              className={`source-row${shown ? " is-shown" : ""}`}
            >
              <button
                type="button"
                className="source-button"
                aria-pressed={shown}
                onClick={() => onShowSource(source)}
              >
                <span className="source-marker" aria-hidden="true">
                  {letter}
                </span>
                <span className="source-text">
                  <span className="source-doc">
                    <span className="visually-hidden">
                      {source.box ? t.review.showOnPageHint : t.review.openPage}
                      :{" "}
                    </span>
                    {source.docTitle}
                    <span className="source-date">{date}</span>
                  </span>
                  <span
                    className={`source-value${empty ? " is-empty" : ""}`}
                    lang={/[가-힣]/.test(source.value) ? "ko" : undefined}
                  >
                    {empty ? t.review.noValue : source.value}
                  </span>
                  {!source.box && (
                    <span className="no-location">
                      {t.review.noLocationShort}
                    </span>
                  )}
                </span>
                <span
                  className="source-locate"
                  title={shown ? t.review.onPage : t.review.showOnPageHint}
                >
                  {shown ? (
                    <Eye size={18} aria-hidden="true" />
                  ) : (
                    <Crosshair size={18} aria-hidden="true" />
                  )}
                  {shown && (
                    <span className="visually-hidden">({t.review.onPage})</span>
                  )}
                </span>
              </button>
            </li>
          );
        })}
      </ol>

      <details className="disclosure more">
        <summary>{t.review.moreAbout}</summary>
        <div className="more-body">
          <section>
            <h4>{t.review.explanationHeading}</h4>
            <p>{finding.explanation}</p>
          </section>
          {finding.recommendedAction.trim() && (
            <section>
              <h4>{t.review.nextStepHeading}</h4>
              <p>{finding.recommendedAction}</p>
            </section>
          )}
          {finding.followUpQuestion.trim() && (
            <section>
              <h4>{t.review.questionHeading}</h4>
              <p>{finding.followUpQuestion}</p>
              <button
                type="button"
                className="button button-quiet button-small"
                onClick={() => void copyQuestion()}
              >
                {copied ? (
                  <Check size={18} aria-hidden="true" />
                ) : (
                  <Copy size={18} aria-hidden="true" />
                )}
                {copied ? t.review.copied : t.review.copyQuestion}
              </button>
              <span className="visually-hidden" aria-live="polite">
                {copied ? t.review.copied : ""}
              </span>
            </section>
          )}
          <section>
            <h4>{t.review.priorityHeading}</h4>
            <p>{t.review.priorityFromService(info.label, info.raw)}</p>
            <p>{t.review.confidence(Math.round(finding.confidence * 100))}</p>
          </section>
        </div>
      </details>

      {noteOpen ? (
        <div className="note">
          <label className="note-label" htmlFor={`note-${finding.id}`}>
            {t.review.noteLabel}
          </label>
          <textarea
            id={`note-${finding.id}`}
            name={`note-${finding.id}`}
            autoComplete="off"
            rows={3}
            value={note}
            placeholder={t.review.notePlaceholder}
            onChange={(event) => onNote(event.target.value)}
          />
        </div>
      ) : null}

      <div className="finding-actions">
        {status === "done" ? (
          <button
            type="button"
            className="button button-secondary is-reviewed"
            aria-pressed="true"
            title={t.review.reviewedUndoHint}
            onClick={() => onStatus("open")}
          >
            <Check size={18} aria-hidden="true" /> {t.review.reviewedUndo}
          </button>
        ) : (
          <button
            type="button"
            className="button button-primary"
            onClick={onDoneAndNext}
          >
            <Check size={18} aria-hidden="true" />
            {isLast ? t.review.markDone : t.review.markAndNext}
          </button>
        )}
        <button
          type="button"
          className="button button-quiet"
          aria-pressed={status === "later"}
          onClick={() => onStatus(status === "later" ? "open" : "later")}
        >
          <Clock size={18} aria-hidden="true" /> {t.review.later}
        </button>
        {!noteOpen && (
          <button
            type="button"
            className="button button-quiet"
            onClick={() => {
              setNoteOpen(true);
              requestAnimationFrame(() =>
                document.getElementById(`note-${finding.id}`)?.focus(),
              );
            }}
          >
            <NotebookPen size={18} aria-hidden="true" /> {t.review.addNote}
          </button>
        )}
      </div>
    </div>
  );
}
