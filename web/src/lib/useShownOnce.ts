import { useLocation } from "@tanstack/react-router";
import { useEffect, useState } from "react";

export function useShownOnce(key: "passwordChanged" | "accountDeleted") {
  const arrivedWith = useLocation({ select: (l) => l.state[key] });
  const [shown] = useState(arrivedWith);

  useEffect(() => {
    if (shown) {
      window.history.replaceState(
        { ...window.history.state, [key]: false },
        "",
      );
    }
  }, [shown, key]);

  return shown;
}
