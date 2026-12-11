import { Bot, LayoutList, Puzzle, Target, type LucideIcon } from "lucide-react";

type Destination = {
  to:
    | "/games"
    | "/puzzles"
    | "/weaknesses"
    | "/bot-games"
    | "/repertoire"
    | "/settings";
  label: string;
};

export const tabs: readonly (Destination & { icon: LucideIcon })[] = [
  { to: "/games", label: "Games", icon: LayoutList },
  { to: "/puzzles", label: "Puzzles", icon: Puzzle },
  { to: "/weaknesses", label: "Weak spots", icon: Target },
  { to: "/bot-games", label: "Bots", icon: Bot },
];

export const more: readonly Destination[] = [
  { to: "/repertoire", label: "Repertoire" },
  { to: "/settings", label: "Settings" },
];

export const destinations: readonly Destination[] = [...tabs, ...more];
