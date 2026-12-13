"use client";
import {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
  type Dispatch,
  type SetStateAction,
  type ReactNode,
  type MutableRefObject,
} from "react";
import type { Upload, Result } from "../../lib/api";
type Session = {
  uploads: Upload[];
  setUploads: Dispatch<SetStateAction<Upload[]>>;
  result: Result | null;
  setResult: Dispatch<SetStateAction<Result | null>>;
  urls: MutableRefObject<Set<string>>;
};
const Context = createContext<Session | null>(null);
export function SessionProvider({ children }: { children: ReactNode }) {
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [result, setResult] = useState<Result | null>(null);
  const urls = useRef(new Set<string>());
  useEffect(() => {
    const owned = urls.current;
    return () => owned.forEach((u) => URL.revokeObjectURL(u));
  }, []);
  return (
    <Context.Provider value={{ uploads, setUploads, result, setResult, urls }}>
      {children}
    </Context.Provider>
  );
}
export function useSession() {
  const session = useContext(Context);
  if (!session) throw Error("SessionProvider is required");
  return session;
}
