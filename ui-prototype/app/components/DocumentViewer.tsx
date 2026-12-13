"use client";
/* eslint-disable @next/next/no-img-element -- local object URLs / static example pages */
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from "react";
import { Info, Minus, Plus } from "lucide-react";
import type { Box, ReviewDocument } from "../../lib/data/contract";
import { t } from "../../lib/i18n";

/** The selected difference as it relates to this document. */
export type Highlight = {
  findingId: string;
  box: Box | null;
  blockId: string | null;
  value: string;
};

/** A passage on this page that belongs to a difference (selected or not). */
export type PageMark = {
  findingId: string;
  number: number;
  title: string;
  value: string;
  box: Box;
  selected: boolean;
};

const ZOOM_MIN = 0.6;
const ZOOM_MAX = 2.6;
const ZOOM_STEP = 0.2;

function boxStyle(box: Box): CSSProperties {
  return {
    left: `${box.x * 100}%`,
    top: `${box.y * 100}%`,
    width: `${box.w * 100}%`,
    height: `${box.h * 100}%`,
  };
}

/**
 * A highlighter stroke slightly overshoots the words, like a real pen.
 * Percent and page-width (cqw) units keep it aligned at every zoom level
 * and window size.
 */
function strokeStyle(box: Box): CSSProperties {
  return {
    left: `calc(${box.x * 100}% - 0.4cqw)`,
    top: `calc(${box.y * 100}% - 0.15cqw)`,
    width: `calc(${box.w * 100}% + 0.8cqw)`,
    height: `calc(${box.h * 100}% + 0.3cqw)`,
  };
}

/**
 * Centers an element inside the page viewer only, so headings and tabs stay
 * put. When the viewer does not scroll itself (small screens), scroll the page.
 */
function centerInViewer(element: HTMLElement | null, behavior: ScrollBehavior) {
  if (!element) return;
  const viewer = element.closest<HTMLElement>(".page-scroll");
  const scrolls =
    viewer &&
    (viewer.scrollHeight > viewer.clientHeight + 1 ||
      viewer.scrollWidth > viewer.clientWidth + 1);
  if (!viewer || !scrolls) {
    element.scrollIntoView({ block: "center", behavior });
    return;
  }
  const box = element.getBoundingClientRect();
  const frame = viewer.getBoundingClientRect();
  viewer.scrollTo({
    top:
      viewer.scrollTop + box.top - frame.top - (frame.height - box.height) / 2,
    left:
      viewer.scrollLeft + box.left - frame.left - (frame.width - box.width) / 2,
    behavior,
  });
}

/**
 * One document page: the picture (or a text layout when no picture is
 * available) with highlighter marks for the differences found on it.
 */
export default function DocumentViewer({
  doc,
  tabs,
  highlight,
  marks,
  visible,
  onSelectMark,
}: {
  doc: ReviewDocument;
  /** Document switcher, shown at the start of the viewer's tool bar. */
  tabs: ReactNode;
  highlight: Highlight | null;
  marks: PageMark[];
  visible: boolean;
  onSelectMark: (findingId: string) => void;
}) {
  const [zoom, setZoom] = useState(1);
  const [imageFailed, setImageFailed] = useState(false);
  const [showRedactions, setShowRedactions] = useState(true);
  const [textOpen, setTextOpen] = useState(false);
  /** Finding for which the user closed the auto-opened page text. */
  const [closedFor, setClosedFor] = useState<string | null>(null);
  const selectedRef = useRef<HTMLButtonElement>(null);
  const blockRef = useRef<HTMLLIElement>(null);

  const usePicture = Boolean(doc.image) && !imageFailed;
  const box = highlight?.box ?? null;
  const linkedBlock = highlight && !box ? highlight.blockId : null;
  const highlightKey = highlight ? `${highlight.findingId}:${doc.id}` : null;
  // Without coordinates the page text opens so the linked passage is visible.
  const autoOpen = Boolean(linkedBlock) && closedFor !== highlightKey;
  const pageTextOpen = textOpen || autoOpen;

  useEffect(() => {
    if (!visible || !highlightKey) return;
    const reduce = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const behavior: ScrollBehavior = reduce ? "auto" : "smooth";
    if (box) {
      centerInViewer(selectedRef.current, behavior);
    } else if (linkedBlock) {
      requestAnimationFrame(() =>
        blockRef.current?.scrollIntoView({ block: "center", behavior }),
      );
    }
  }, [highlightKey, visible, box, linkedBlock]);

  const pageNote = !doc.image
    ? doc.blocks.length
      ? t.viewer.textLayoutNote
      : null
    : imageFailed
      ? doc.image.origin === "example"
        ? t.examples.missingPictures
        : doc.image.mimeType === "image/tiff"
          ? t.viewer.tiffNote
          : t.viewer.textLayoutNote
      : null;
  const lowConfidence = doc.blocks.some(
    (block) =>
      !block.isRedaction &&
      block.confidence !== undefined &&
      block.confidence < 0.6,
  );
  const percent = Math.round(zoom * 100);

  return (
    <section className="viewer" aria-label={t.viewer.regionLabel(doc.title)}>
      <div className="viewer-bar">
        {tabs}
        <div className="viewer-tools">
          <div
            className="zoom"
            role="group"
            aria-label={t.viewer.zoom(percent)}
          >
            <button
              type="button"
              className="icon-button"
              onClick={() =>
                setZoom((value) =>
                  Math.max(ZOOM_MIN, +(value - ZOOM_STEP).toFixed(1)),
                )
              }
              disabled={zoom <= ZOOM_MIN}
              aria-label={t.viewer.smaller}
              title={t.viewer.smaller}
            >
              <Minus size={18} aria-hidden="true" />
            </button>
            <button
              type="button"
              className="zoom-value"
              onClick={() => setZoom(1)}
              title={t.viewer.fit}
              aria-label={`${t.viewer.fit} (${percent}%)`}
            >
              {percent}%
            </button>
            <button
              type="button"
              className="icon-button"
              onClick={() =>
                setZoom((value) =>
                  Math.min(ZOOM_MAX, +(value + ZOOM_STEP).toFixed(1)),
                )
              }
              disabled={zoom >= ZOOM_MAX}
              aria-label={t.viewer.larger}
              title={t.viewer.larger}
            >
              <Plus size={18} aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>

      {highlight && !box && (
        <p className="viewer-notice" role="status">
          <Info size={18} aria-hidden="true" /> {t.review.noLocationExplain}
        </p>
      )}

      <div className="page-scroll">
        {(pageNote || doc.redactions.length > 0) && (
          <div className="page-caption">
            {pageNote && (
              <p className="viewer-hint">
                <Info size={16} aria-hidden="true" /> {pageNote}
              </p>
            )}
            {doc.redactions.length > 0 && (
              <label className="toggle">
                <input
                  type="checkbox"
                  checked={showRedactions}
                  onChange={(event) => setShowRedactions(event.target.checked)}
                />
                {t.viewer.showRedactions}
              </label>
            )}
          </div>
        )}
        <div
          className="page"
          style={{
            width: `${zoom * 100}%`,
            aspectRatio: usePicture
              ? undefined
              : `${doc.pageWidth} / ${doc.pageHeight}`,
          }}
        >
          {usePicture && doc.image ? (
            <img
              src={doc.image.url}
              alt={t.viewer.pictureAlt(doc.title)}
              width={doc.pageWidth}
              height={doc.pageHeight}
              onError={() => setImageFailed(true)}
              onLoad={() => {
                if (visible && box) centerInViewer(selectedRef.current, "auto");
              }}
            />
          ) : (
            <svg
              className="text-layout"
              aria-hidden="true"
              viewBox={`0 0 ${doc.pageWidth} ${doc.pageHeight}`}
              preserveAspectRatio="none"
            >
              {doc.blocks
                .filter(
                  (block) =>
                    block.box && !block.isRedaction && block.text.trim(),
                )
                .map((block) => {
                  const b = block.box!;
                  const height = b.h * doc.pageHeight;
                  // Each line is fitted to its recorded box, so highlights
                  // land on the same words at every size.
                  return (
                    <text
                      key={block.id}
                      x={b.x * doc.pageWidth}
                      y={b.y * doc.pageHeight + height * 0.78}
                      fontSize={height * 0.8}
                      textLength={b.w * doc.pageWidth}
                      lengthAdjust="spacing"
                      lang={/[가-힣]/.test(block.text) ? "ko" : undefined}
                    >
                      {block.text}
                    </text>
                  );
                })}
            </svg>
          )}
          {showRedactions &&
            doc.redactions.map((redaction, index) => (
              <div
                key={index}
                className="redaction"
                style={boxStyle(redaction)}
                title={t.viewer.redactionLabel}
              >
                <span className="visually-hidden">
                  {t.viewer.redactionLabel}
                </span>
              </div>
            ))}
          {marks.map((mark, index) => (
            <button
              key={`${mark.findingId}-${index}`}
              type="button"
              ref={mark.selected ? selectedRef : undefined}
              className={`hl${mark.selected ? " is-selected" : ""}`}
              style={strokeStyle(mark.box)}
              aria-pressed={mark.selected}
              aria-label={t.viewer.markLabel(
                mark.number,
                mark.title,
                mark.value,
              )}
              title={t.viewer.markTitle(mark.number, mark.title)}
              onClick={() => onSelectMark(mark.findingId)}
            />
          ))}
          {/* The selected passage gets a change bar and its annotation number
              in the page margin, like tracked changes in a manuscript. */}
          {marks
            .filter((mark) => mark.selected)
            .map((mark, index) => (
              <span
                key={`anchor-${index}`}
                className="hl-anchor"
                aria-hidden="true"
                style={{
                  top: `${mark.box.y * 100}%`,
                  height: `${mark.box.h * 100}%`,
                }}
              >
                <span className="hl-anchor-tag">{mark.number}</span>
              </span>
            ))}
        </div>
      </div>

      <details
        className="disclosure page-text"
        open={pageTextOpen}
        onToggle={(event) => {
          const open = event.currentTarget.open;
          if (open === pageTextOpen) return;
          setTextOpen(open);
          if (!open) setClosedFor(highlightKey);
        }}
      >
        <summary>{t.viewer.pageText}</summary>
        <p className="muted">{t.viewer.pageTextHelp}</p>
        {lowConfidence && <p className="muted">{t.viewer.lowConfidence}</p>}
        {doc.blocks.length ? (
          <ol className="block-list">
            {doc.blocks.map((block) => {
              const linked = block.id === linkedBlock;
              return (
                <li
                  key={block.id}
                  ref={linked ? blockRef : undefined}
                  className={linked ? "is-linked" : undefined}
                  lang={/[가-힣]/.test(block.text) ? "ko" : undefined}
                >
                  {linked && (
                    <span className="visually-hidden">
                      {t.viewer.passageMarker}:{" "}
                    </span>
                  )}
                  {block.isRedaction ? t.viewer.redactionLabel : block.text}
                </li>
              );
            })}
          </ol>
        ) : (
          <p>{t.viewer.noText}</p>
        )}
      </details>
    </section>
  );
}
