"use client";
import { useRouter } from "next/navigation";
import { offlineExampleService } from "../../lib/data/source";
import { t } from "../../lib/i18n";
import { useConfirm } from "./ConfirmProvider";
import { useSession } from "./SessionProvider";

/**
 * Opens the built-in made-up example (it needs no comparison service) and
 * goes to the review. Asks first if it would replace documents or a review.
 */
export default function TryExampleButton({ className }: { className: string }) {
  const router = useRouter();
  const confirm = useConfirm();
  const session = useSession();

  async function open() {
    const hasWork = session.uploads.length > 0 || session.work.any;
    if (
      hasWork &&
      !(await confirm({
        title: t.confirm.replaceTitle,
        body: t.confirm.replaceBody,
        confirmLabel: t.confirm.replaceConfirm,
        cancelLabel: t.confirm.replaceKeep,
      }))
    )
      return;
    session.clearAll();
    session.openReview(offlineExampleService.get());
    router.push("/analysis");
  }

  return (
    <button type="button" className={className} onClick={() => void open()}>
      {t.landing.tryExample}
    </button>
  );
}
