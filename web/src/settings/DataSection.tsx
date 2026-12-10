import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { signOutHere } from "@/auth/session";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { FailureNotice } from "@/components/FailureNotice";
import { TextField } from "@/auth/TextField";
import { FormButton } from "@/components/FormButton";
import { sectionHead, sectionTitle } from "@/components/printStyles";
import { assertShown } from "@/lib/api";
import { deleteAccount, exportData } from "@/lib/endpoints";
import { useUserMutation } from "@/lib/userMutation";
import { cn } from "@/lib/utils";
import { exportFileName, saveJson } from "./download";

const CONFIRMATION = "DELETE";

function DeleteDialogBody({
  typed,
  onType,
}: {
  typed: string;
  onType: (value: string) => void;
}) {
  return (
    <>
      <p>
        This permanently deletes your account, your linked accounts, your goals,
        your imported games and their reviews. It can&apos;t be undone. Download
        your data first if you want a copy.
      </p>
      <TextField
        label={`Type ${CONFIRMATION} to confirm`}
        autoComplete="off"
        value={typed}
        onChange={(event) => onType(event.target.value)}
      />
    </>
  );
}

export function DataSection() {
  const navigate = useNavigate();
  const [deleting, setDeleting] = useState(false);
  const [typed, setTyped] = useState("");

  const download = useUserMutation({
    mutationFn: async (_: void, owner) => {
      const name = exportFileName();
      const data = await exportData(owner);
      assertShown(owner);
      saveJson(data, name);
      return name;
    },
  });
  const remove = useUserMutation({
    mutationFn: async (_: void, owner) => {
      await deleteAccount(owner);
      assertShown(owner);
      await signOutHere();
      await navigate({ to: "/", state: { accountDeleted: true } });
    },
    onSettled: () => setDeleting(false),
  });

  return (
    <section
      aria-labelledby="data-heading"
      className={cn(sectionHead, "grid gap-4")}
    >
      <h2 id="data-heading" className={sectionTitle}>
        Your data
      </h2>
      <p className="text-sm">
        The download is a file with your chess accounts, goals, games, reviews
        and syncs. It does not include your sign-in email.
      </p>
      <FormButton
        variant="outline"
        busy={download.isPending}
        busyLabel="Preparing..."
        className="justify-self-start"
        onClick={() => download.mutate()}
      >
        Download my data
      </FormButton>
      {download.error && <FailureNotice error={download.error} />}
      <p role="status" className="text-sm">
        {download.isSuccess ? `Download started: ${download.data}.` : ""}
      </p>
      <FormButton
        variant="destructive"
        className="justify-self-start"
        onClick={() => {
          remove.reset();
          setTyped("");
          setDeleting(true);
        }}
      >
        Delete my account
      </FormButton>
      {remove.error && <FailureNotice error={remove.error} />}
      <ConfirmDialog
        open={deleting}
        title="Delete your account?"
        confirmLabel="Delete my account"
        pendingLabel="Deleting..."
        confirmDisabled={typed !== CONFIRMATION}
        pending={remove.isPending}
        onConfirm={() => remove.mutate()}
        onClose={() => setDeleting(false)}
      >
        <DeleteDialogBody typed={typed} onType={setTyped} />
      </ConfirmDialog>
    </section>
  );
}
