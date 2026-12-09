import { Button } from "@/components/ui/button";

export function UserChanging() {
  return (
    <>
      <p role="status">Loading...</p>
      <Button
        variant="outline"
        size="sm"
        className="mt-4"
        onClick={() => window.location.reload()}
      >
        Reload the page
      </Button>
    </>
  );
}
