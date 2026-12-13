import { Closing } from "./Closing";
import { Faq } from "./Faq";
import { Hero } from "./Hero";
import { PuzzleSection } from "./PuzzleSection";
import { Statement } from "./Statement";
import { WeakSpotsSection } from "./WeakSpotsSection";

export function LandingPage() {
  return (
    <div className="bg-paper">
      <Hero />
      <PuzzleSection />
      <WeakSpotsSection />
      <Statement />
      <Faq />
      <Closing />
    </div>
  );
}
