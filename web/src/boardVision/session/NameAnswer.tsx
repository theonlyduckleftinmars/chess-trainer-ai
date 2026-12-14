import { useEffect, useEffectEvent, useRef } from "react";
import { mono } from "@/components/Mono";
import { cn } from "@/lib/utils";

const FILE = /^[a-h]$/;
const RANK = /^[1-8]$/;
const KEY = /^[a-h1-8]$/i;

export function cleanName(raw: string) {
  const text = raw.toLowerCase();
  const file = FILE.test(text[0] ?? "") ? text[0]! : "";
  return file && RANK.test(text[1] ?? "") ? `${file}${text[1]}` : file;
}

export const NAME_LABEL = "The square's name: its letter, then its number";

const slot = cn(
  mono,
  "grid h-[4.5rem] w-[3.75rem] place-items-center rounded-sm border border-field bg-paper text-[2.5rem] leading-none font-medium tracking-[-0.04em]",
);

export function NameTyping({
  typed,
  missed,
  onType,
}: {
  typed: string;
  missed: boolean;
  onType: (raw: string) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const take = useEffectEvent((event: KeyboardEvent) => {
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    if (document.activeElement === input.current || !KEY.test(event.key)) {
      return;
    }
    event.preventDefault();
    input.current?.focus();
    onType(typed + event.key);
  });

  useEffect(() => {
    const listen = (event: KeyboardEvent) => take(event);
    document.addEventListener("keydown", listen);
    return () => document.removeEventListener("keydown", listen);
  }, []);

  return (
    <div className="relative mt-2.5 inline-flex gap-2 rounded-[10px] focus-within:outline-2 focus-within:outline-offset-4">
      <input
        ref={input}
        aria-label={NAME_LABEL}
        data-name-input=""
        value={typed}
        onChange={(event) => onType(event.target.value)}
        maxLength={2}
        autoComplete="off"
        autoCapitalize="off"
        spellCheck={false}
        className="absolute inset-0 size-full cursor-text border-0 p-0 opacity-0"
      />
      {[0, 1].map((at) => (
        <span
          key={at}
          aria-hidden="true"
          className={cn(
            slot,
            !missed &&
              at === typed.length &&
              "border-ink shadow-[inset_0_0_0_1px_var(--ink)]",
            missed &&
              "border-coral-text shadow-[inset_0_0_0_1px_var(--coral-text)]",
          )}
        >
          {typed[at]}
        </span>
      ))}
    </div>
  );
}

export function NameChoices({
  choices,
  answer,
  picked,
  onPick,
}: {
  choices: readonly string[];
  answer: string;
  picked: string | null;
  onPick: (square: string) => void;
}) {
  return (
    <div
      role="group"
      aria-label="Pick the square's name"
      className="mt-3 grid grid-cols-4 gap-2"
    >
      {choices.map((choice, at) => (
        <button
          key={at}
          type="button"
          data-choice={choice}
          onClick={() => onPick(choice)}
          className={cn(
            mono,
            "h-14 cursor-pointer rounded-sm border border-line-strong bg-paper text-[1.375rem] leading-none font-medium tracking-[-0.02em] transition-[border-color] duration-120 hover:border-ink/35 focus-visible:outline-2 focus-visible:outline-offset-2 motion-reduce:transition-none",
            picked !== null &&
              choice === answer &&
              "border-ink shadow-[inset_0_0_0_1px_var(--ink)]",
            picked !== null &&
              choice === picked &&
              choice !== answer &&
              "border-coral-text text-muted shadow-[inset_0_0_0_1px_var(--coral-text)]",
          )}
        >
          {choice}
        </button>
      ))}
    </div>
  );
}
