"use client";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";

type ConfirmOptions = {
  title: string;
  body: string;
  confirmLabel: string;
  cancelLabel: string;
};
type Ask = (options: ConfirmOptions) => Promise<boolean>;

const Context = createContext<Ask | null>(null);

/**
 * One accessible confirmation dialog for the app (native <dialog>, so focus is
 * trapped and Escape cancels). The safe choice is focused first.
 */
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const resolver = useRef<((value: boolean) => void) | null>(null);
  const [options, setOptions] = useState<ConfirmOptions | null>(null);

  const finish = useCallback((value: boolean) => {
    resolver.current?.(value);
    resolver.current = null;
    if (dialog.current?.open) dialog.current.close();
  }, []);

  const ask = useCallback<Ask>((next) => {
    resolver.current?.(false);
    setOptions(next);
    return new Promise<boolean>((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  useEffect(() => {
    if (options && dialog.current && !dialog.current.open)
      dialog.current.showModal();
  }, [options]);

  return (
    <Context.Provider value={ask}>
      {children}
      <dialog
        ref={dialog}
        className="confirm-dialog"
        aria-labelledby="confirm-title"
        aria-describedby="confirm-body"
        onClose={() => finish(false)}
      >
        {options && (
          <>
            <h2 id="confirm-title">{options.title}</h2>
            <p id="confirm-body">{options.body}</p>
            <div className="confirm-actions">
              {/* The safe choice comes first and receives focus. */}
              <button
                type="button"
                className="button button-primary"
                autoFocus
                onClick={() => finish(false)}
              >
                {options.cancelLabel}
              </button>
              <button
                type="button"
                className="button button-danger"
                onClick={() => finish(true)}
              >
                {options.confirmLabel}
              </button>
            </div>
          </>
        )}
      </dialog>
    </Context.Provider>
  );
}

export function useConfirm() {
  const ask = useContext(Context);
  if (!ask) throw new Error("ConfirmProvider is required");
  return ask;
}
