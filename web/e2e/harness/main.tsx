import { StrictMode, useState } from "react";
import { createRoot } from "react-dom/client";
import { cn, frame } from "@/lib/utils";
import { MoveEntry } from "@/puzzles/MoveEntry";
import "../../src/index.css";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
const query = new URLSearchParams(location.search);
const fen = query.get("fen") ?? START;
const orientation = query.get("orientation") === "black" ? "black" : "white";
const hint = query.get("hint");

function Harness() {
  const [moves, setMoves] = useState<string[]>([]);

  return (
    <main className={cn("pt-6 pb-16", frame(false))}>
      <h1 className="mb-6 text-[1.75rem] font-bold">Move entry harness</h1>
      <MoveEntry
        fen={fen}
        orientation={orientation}
        hint={hint}
        label="Chess board. A test position."
        caption="A test position."
        onMove={(uci) => setMoves((played) => [...played, uci])}
      />
      <p role="status" className="mt-4">
        {moves.length === 0 ? "No move yet." : `Moves: ${moves.join(" ")}`}
      </p>
    </main>
  );
}

const root = document.getElementById("root");
if (!root) throw new Error("Missing #root element in index.html");
createRoot(root).render(
  <StrictMode>
    <Harness />
  </StrictMode>,
);
