import { MasteredCard } from "./MasteredCard";
import { currentStep, stepOf, STEP_IDS, type Progress } from "./mastery";
import { PathCard } from "./PathCard";
import { StepCard } from "./StepCard";

export function BoardVisionHub({
  progress,
  today,
}: {
  progress: Progress;
  today: number;
}) {
  const current = currentStep(progress);
  if (current === null) {
    return <MasteredCard daysToCheck={progress.checkAt - today} />;
  }
  return (
    <div className="grid items-start gap-6 max-sm:gap-3 lg:grid-cols-12">
      <StepCard
        progress={progress}
        step={stepOf(current)}
        number={STEP_IDS.indexOf(current) + 1}
        today={today}
      />
      <PathCard progress={progress} />
    </div>
  );
}
