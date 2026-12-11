import { PageHeading } from "@/components/PageHeading";
import { AccessibilitySection } from "./AccessibilitySection";
import { ChessAccountsSection } from "./ChessAccountsSection";
import { DataSection } from "./DataSection";
import { GoalsSection } from "./GoalsSection";
import { PasswordSection } from "./PasswordSection";

export function SettingsPage() {
  return (
    <div className="max-w-xl">
      <PageHeading>Settings</PageHeading>
      <div className="grid gap-10">
        <ChessAccountsSection />
        <GoalsSection />
        <PasswordSection />
        <AccessibilitySection />
        <DataSection />
      </div>
    </div>
  );
}
