"use client";
/* eslint-disable @next/next/no-img-element */
import { useEffect, useRef, useState } from "react";
import { ZoomIn, ZoomOut, RotateCcw, ChevronDown } from "lucide-react";
import type { Box, Result } from "../../lib/api";

const date = (value: string) => {
  if (!value) return "Issue date not provided";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
};

export default function DocumentViewer({
  doc,
  box,
  visible = true,
}: {
  doc: Result["documents"][number];
  box?: Box | null;
  visible?: boolean;
}) {
  const [zoom, setZoom] = useState(1);
  const highlight = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (visible && box)
      highlight.current?.scrollIntoView({
        block: "center",
        behavior: "smooth",
      });
  }, [box, visible]);
  return (
    <section className="viewer" aria-label={`Original document: ${doc.title}`}>
      <header className="viewer-heading">
        <div>
          <span className="eyebrow">ORIGINAL DOCUMENT</span>
          <h2>{doc.title}</h2>
          <p>{date(doc.doc_date)}</p>
        </div>
      </header>
      <div className="viewer-toolbar">
        <span>Image document</span>
        <div>
          <button
            onClick={() => setZoom((value) => Math.max(0.7, value - 0.2))}
            disabled={zoom <= 0.7}
          >
            <ZoomOut size={18} /> Make smaller
          </button>
          <span aria-live="polite">{Math.round(zoom * 100)}%</span>
          <button
            onClick={() => setZoom((value) => Math.min(2.8, value + 0.2))}
            disabled={zoom >= 2.8}
          >
            <ZoomIn size={18} /> Make larger
          </button>
          <button onClick={() => setZoom(1)}>
            <RotateCcw size={17} /> Fit document
          </button>
        </div>
      </div>
      <div className="scan-scroll">
        <div className="scan" style={{ width: `${zoom * 100}%` }}>
          <img
            src={doc.url}
            alt={`Original scan of ${doc.title}`}
            onLoad={() => {
              if (visible && box)
                highlight.current?.scrollIntoView({
                  block: "center",
                  behavior: "smooth",
                });
            }}
          />
          {box ? (
            <div
              ref={highlight}
              className="highlight"
              style={{
                left: `${box.x * 100}%`,
                top: `${box.y * 100}%`,
                width: `${box.w * 100}%`,
                height: `${box.h * 100}%`,
              }}
              aria-label="Selected source passage highlighted"
            />
          ) : null}
        </div>
      </div>
      {!box && (
        <p className="box-fallback">
          We could not highlight the exact location. Please check this document.
        </p>
      )}
      <details className="extracted">
        <summary>
          Read extracted text <ChevronDown size={17} />
        </summary>
        <p className="extracted-label">
          Text read from the document. Some words may need checking.
        </p>
        {doc.ocr_blocks.length ? (
          doc.ocr_blocks.map((block) => (
            <p
              key={block.block_id}
              lang={/[가-힣]/.test(block.text) ? "ko" : "en"}
            >
              {block.text}
            </p>
          ))
        ) : (
          <p>No text was returned for this document.</p>
        )}
      </details>
    </section>
  );
}
