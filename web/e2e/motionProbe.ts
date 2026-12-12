import { domAnimation, LazyMotion, m, motion } from "motion/react";
import { createElement } from "react";
import { createRoot } from "react-dom/client";
import { MotionProvider } from "../src/lib/MotionProvider";

const host = document.createElement("div");
document.body.append(host);
createRoot(host).render(
  createElement(
    MotionProvider,
    null,
    createElement(motion.div, {
      id: "full",
      initial: { opacity: 0, x: -40 },
      animate: { opacity: 1, x: 200 },
      transition: { opacity: { duration: 0.3 }, x: { duration: 30 } },
    }),
    createElement(
      LazyMotion,
      { features: domAnimation, strict: true },
      createElement(m.div, {
        id: "lazy",
        initial: { opacity: 0, y: 10 },
        animate: { opacity: 1, y: 0 },
        transition: { duration: 0.3 },
      }),
    ),
  ),
);
