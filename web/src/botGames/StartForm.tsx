import { useState } from "react";
import { Card } from "@/components/Card";
import { FailureNotice } from "@/components/FailureNotice";
import { FormButton } from "@/components/FormButton";
import { notice, sectionTitle } from "@/components/printStyles";
import { SelectField } from "@/components/SelectField";
import { apiMessage } from "@/lib/apiMessages";
import { startBotGameSchema } from "@/lib/botGames";
import type { Goal } from "@/lib/endpoints";
import { useDayLimit } from "@/lib/useDayLimit";
import { colorNames, colors, siteNames, timeClassLabel } from "@/lib/vocab";
import { BOT_GAME_LIMIT_REACHED, useStartBotGame } from "./useStartBotGame";

const BOT_GAME_RUNNING = "bot_game_running";

const alreadyShown = (code: string, playing: boolean) =>
  code === BOT_GAME_LIMIT_REACHED || (code === BOT_GAME_RUNNING && playing);

const goalKey = (goal: Goal) => `${goal.site}/${goal.time_class}`;
const colorOptions = colors.map((value) => ({
  value,
  label: colorNames[value],
}));

function goalOption(goal: Goal) {
  return {
    value: goalKey(goal),
    label: `${siteNames[goal.site]} ${timeClassLabel(goal.site, goal.time_class)}: ${goal.current_rating} to ${goal.goal_rating}`,
  };
}

export function StartForm({
  goals,
  playing,
}: {
  goals: readonly Goal[];
  playing: boolean;
}) {
  const limit = useDayLimit(["bot-game-limit"]);
  const start = useStartBotGame(limit.reach);
  const [chosenGoal, setChosenGoal] = useState("");
  const [yourColor, setYourColor] = useState<string>(colors[0]);
  const selected =
    goals.find((goal) => goalKey(goal) === chosenGoal) ?? goals[0];
  const hold = limit.reached
    ? apiMessage(BOT_GAME_LIMIT_REACHED)
    : playing
      ? apiMessage(BOT_GAME_RUNNING)
      : "";

  function submit(event: { preventDefault: () => void }) {
    event.preventDefault();
    if (limit.reached || playing) return;
    const body = startBotGameSchema.safeParse({
      site: selected.site,
      time_class: selected.time_class,
      your_color: yourColor,
    });
    if (body.success) start.mutate(body.data);
  }

  return (
    <Card as="section" aria-labelledby="start-heading">
      <h2 id="start-heading" className={`${sectionTitle} mb-4`}>
        Start a game
      </h2>
      <form onSubmit={submit} noValidate className="grid gap-4">
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField
            label="Goal"
            options={goals.map(goalOption)}
            value={goalKey(selected)}
            onChange={(event) => setChosenGoal(event.target.value)}
          />
          <SelectField
            label="Your bot plays"
            options={colorOptions}
            value={yourColor}
            onChange={(event) => setYourColor(event.target.value)}
          />
        </div>
        <p role="status" className={hold ? notice : "sr-only"}>
          {hold}
        </p>
        {start.error && !alreadyShown(start.error.code, playing) && (
          <FailureNotice error={start.error} />
        )}
        <FormButton
          type="submit"
          busy={start.isPending}
          busyLabel="Starting..."
          disabled={limit.reached || playing}
          className="justify-self-start"
        >
          Start a bot game
        </FormButton>
      </form>
    </Card>
  );
}
