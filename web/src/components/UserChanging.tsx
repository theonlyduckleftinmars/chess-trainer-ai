import { FormButton } from "@/components/FormButton";

export function UserChanging() {
  return (
    <>
      <p role="status">Loading...</p>
      <FormButton
        variant="outline"
        className="mt-4"
        onClick={() => window.location.reload()}
      >
        Reload the page
      </FormButton>
    </>
  );
}
