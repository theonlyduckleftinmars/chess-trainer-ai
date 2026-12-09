import { ConfirmDialog } from "@/components/ConfirmDialog";
import type { Account } from "@/lib/endpoints";
import { siteNames } from "@/lib/vocab";

export function UnlinkDialog({
  account,
  pending,
  onConfirm,
  onClose,
}: {
  account: Account | null;
  pending: boolean;
  onConfirm: (account: Account) => void;
  onClose: () => void;
}) {
  const site = account ? siteNames[account.site] : "";
  return (
    <ConfirmDialog
      open={account !== null}
      title={`Unlink ${site}?`}
      confirmLabel="Unlink"
      pendingLabel="Unlinking..."
      pending={pending}
      onConfirm={() => account && onConfirm(account)}
      onClose={onClose}
    >
      <p>
        This deletes the games imported from {account?.username} on {site}, and
        their reviews. Your goals stay. You can link the account again and
        import again.
      </p>
    </ConfirmDialog>
  );
}
