import { useEffect, useId, useRef, type ReactNode } from "react";
import { FormButton } from "@/components/FormButton";
import { sectionTitle } from "@/components/printStyles";

const onPaper = "focus-visible:ring-offset-paper";

export function ConfirmDialog({
  open,
  title,
  confirmLabel,
  pendingLabel,
  confirmDisabled = false,
  pending,
  onConfirm,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  confirmLabel: string;
  pendingLabel: string;
  confirmDisabled?: boolean;
  pending: boolean;
  onConfirm: () => void;
  onClose: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    if (pending) ref.current?.focus();
  }, [pending]);

  useEffect(() => {
    const dialog = ref.current;
    if (open && !dialog?.open) dialog?.showModal();
    if (!open && dialog?.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      tabIndex={-1}
      onCancel={(event) => pending && event.preventDefault()}
      onClose={() => {
        if (!open) return;
        if (pending) ref.current?.showModal();
        else onClose();
      }}
      className="m-auto w-full max-w-[min(28rem,calc(100%_-_3rem))] border border-t-3 border-input border-t-foreground bg-paper p-6 text-foreground outline-none backdrop:bg-scrim"
    >
      {open && (
        <div className="grid gap-4">
          <h2 id={titleId} className={sectionTitle}>
            {title}
          </h2>
          {children}
          <div className="flex flex-wrap justify-end gap-3">
            <FormButton
              variant="outline"
              disabled={pending}
              className={onPaper}
              onClick={onClose}
            >
              Cancel
            </FormButton>
            <FormButton
              variant="destructive"
              disabled={confirmDisabled}
              busy={pending}
              busyLabel={pendingLabel}
              className={onPaper}
              onClick={onConfirm}
            >
              {confirmLabel}
            </FormButton>
          </div>
        </div>
      )}
    </dialog>
  );
}
