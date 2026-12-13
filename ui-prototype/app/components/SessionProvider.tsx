"use client";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import type { Review, Upload } from "../../lib/data/contract";
import type { ReviewStatus } from "../../lib/findings";

/**
 * In-memory session shared by every page. Nothing is written to storage or
 * URLs; a reload discards everything (the browser warns first when there is
 * work to lose).
 */
type Session = {
  uploads: Upload[];
  setUploads: (update: (current: Upload[]) => Upload[]) => void;
  review: Review | null;
  /** Starts a new review and resets marks, notes and selection. */
  openReview: (review: Review) => void;
  statuses: Record<string, ReviewStatus>;
  setStatus: (findingId: string, status: ReviewStatus) => void;
  notes: Record<string, string>;
  setNote: (findingId: string, note: string) => void;
  selectedId: string | null;
  setSelectedId: (findingId: string | null) => void;
  /** Number of marks and non-empty notes the user would lose. */
  work: { marks: number; notes: number; any: boolean };
  /** Drops the review (and its marks/notes) but keeps the documents. */
  closeReview: () => void;
  /** Clears everything and revokes local previews. */
  clearAll: () => void;
  /** Registers an object URL so it is revoked when the session is cleared. */
  trackUrl: (url: string) => void;
  releaseUrl: (url: string) => void;
};

const Context = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [uploads, setUploadState] = useState<Upload[]>([]);
  const [review, setReview] = useState<Review | null>(null);
  const [statuses, setStatuses] = useState<Record<string, ReviewStatus>>({});
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const urls = useRef(new Set<string>());

  useEffect(() => {
    const owned = urls.current;
    return () => owned.forEach((url) => URL.revokeObjectURL(url));
  }, []);

  const work = useMemo(() => {
    const marks = Object.values(statuses).filter((s) => s !== "open").length;
    const written = Object.values(notes).filter((n) => n.trim()).length;
    return { marks, notes: written, any: marks + written > 0 };
  }, [statuses, notes]);

  const hasUploads = uploads.some((upload) => upload.file);
  useEffect(() => {
    if (!work.any && !hasUploads) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [work.any, hasUploads]);

  const resetReviewState = useCallback(() => {
    setStatuses({});
    setNotes({});
    setSelectedId(null);
  }, []);

  const value = useMemo<Session>(
    () => ({
      uploads,
      setUploads: (update) => setUploadState(update),
      review,
      openReview: (next) => {
        resetReviewState();
        setReview(next);
        setSelectedId(next.findings[0]?.id ?? null);
      },
      statuses,
      setStatus: (id, status) =>
        setStatuses((current) => ({ ...current, [id]: status })),
      notes,
      setNote: (id, note) => setNotes((current) => ({ ...current, [id]: note })),
      selectedId,
      setSelectedId,
      work,
      closeReview: () => {
        resetReviewState();
        setReview(null);
      },
      clearAll: () => {
        urls.current.forEach((url) => URL.revokeObjectURL(url));
        urls.current.clear();
        resetReviewState();
        setReview(null);
        setUploadState([]);
      },
      trackUrl: (url) => urls.current.add(url),
      releaseUrl: (url) => {
        URL.revokeObjectURL(url);
        urls.current.delete(url);
      },
    }),
    [uploads, review, statuses, notes, selectedId, work, resetReviewState],
  );

  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useSession() {
  const session = useContext(Context);
  if (!session) throw new Error("SessionProvider is required");
  return session;
}
