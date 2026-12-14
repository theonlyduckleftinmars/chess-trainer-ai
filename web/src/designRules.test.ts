import { readFile } from "node:fs/promises";
import { expect, test } from "vitest";

const indexCss = await readFile("src/index.css", "utf8");

const NAMED_COLOURS = [
  "aliceblue antiquewhite aqua aquamarine azure beige bisque black",
  "blanchedalmond blue blueviolet brown burlywood cadetblue chartreuse",
  "chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan",
  "darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta",
  "darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen",
  "darkslateblue darkslategray darkslategrey darkturquoise darkviolet",
  "deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite",
  "forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green",
  "greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender",
  "lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan",
  "lightgoldenrodyellow lightgray lightgreen lightgrey lightpink",
  "lightsalmon lightseagreen lightskyblue lightslategray lightslategrey",
  "lightsteelblue lightyellow lime limegreen linen magenta maroon",
  "mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen",
  "mediumslateblue mediumspringgreen mediumturquoise mediumvioletred",
  "midnightblue mintcream mistyrose moccasin navajowhite navy oldlace",
  "olive olivedrab orange orangered orchid palegoldenrod palegreen",
  "paleturquoise palevioletred papayawhip peachpuff peru pink plum",
  "powderblue purple rebeccapurple red rosybrown royalblue saddlebrown",
  "salmon sandybrown seagreen seashell sienna silver skyblue slateblue",
  "slategray slategrey snow springgreen steelblue tan teal thistle tomato",
  "turquoise violet wheat white whitesmoke yellow yellowgreen",
]
  .join(" ")
  .replaceAll(" ", "|");
const PALETTES =
  "slate|gray|zinc|neutral|stone|mauve|olive|mist|taupe|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";
const UTILITIES =
  "bg|text|border(?:-[xytrblse])?|ring(?:-offset)?|inset-ring|outline|fill|stroke|from|via|to|divide|decoration|shadow|inset-shadow|drop-shadow|text-shadow|accent|caret|placeholder|stop";
const COLOUR_ATTRIBUTES =
  "color|fill|stroke|stopColor|stop-color|floodColor|flood-color|lightingColor|lighting-color";
const COLOUR_STYLES = `background|backgroundColor|background-color|borderColor|border-color|outlineColor|outline-color|caretColor|caret-color|accentColor|accent-color|textDecorationColor|text-decoration-color|${COLOUR_ATTRIBUTES}`;
const COLOUR_LITERAL = new RegExp(
  [
    "#[0-9a-f]{3,8}\\b",
    "\\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\\(",
    `\\b(?:${UTILITIES})-(?:white|black|(?:${PALETTES})-\\d{2,3})\\b`,
    `\\b(?:${UTILITIES})-\\[(?:[a-z]+:)?(?:${NAMED_COLOURS})\\]`,
    `\\b(?:${COLOUR_ATTRIBUTES})\\s*=\\s*\\{?\\s*["'\`](?:${NAMED_COLOURS})["'\`]`,
    `\\b(?:${COLOUR_STYLES})\\s*:\\s*["'\`](?:${NAMED_COLOURS})["'\`](?!\\s*\\|)`,
  ].join("|"),
  "i",
);
const DARK_UTILITY = /(?:^|[\s"'`:])dark:/;
const VIOLET_WORD =
  /\b(?:violet|lavender|lilac|purple|indigo|periwinkle|orchid|mauve)\b/i;
const HEX = /#[0-9a-f]{6}\b/gi;

const sources: [string, string][] = [
  ...Object.entries(
    import.meta.glob<string>("./**/*.{ts,tsx}", {
      query: "?raw",
      import: "default",
      eager: true,
    }),
  ).filter(([path]) => !/\.test\.tsx?$|^\.\/test\//.test(path)),
  ["./index.css", indexCss],
];

function offenders(files: typeof sources, pattern: RegExp) {
  return files.filter(([, text]) => pattern.test(text)).map(([path]) => path);
}

function isVioletOrLavender(hex: string) {
  const [r, g, b] = [1, 3, 5].map(
    (at) => parseInt(hex.slice(at, at + 2), 16) / 255,
  );
  const high = Math.max(r, g, b);
  const low = Math.min(r, g, b);
  const lightness = (high + low) / 2;
  const chroma = high - low;
  if (chroma === 0) return false;
  const saturation = chroma / (1 - Math.abs(2 * lightness - 1));
  const sector =
    high === r
      ? ((g - b) / chroma + 6) % 6
      : high === g
        ? (b - r) / chroma + 2
        : (r - g) / chroma + 4;
  const hue = sector * 60;
  const violet = hue >= 245 && hue <= 335 && saturation >= 0.12;
  const paleLavender = hue >= 235 && lightness >= 0.85 && saturation >= 0.3;
  return violet || paleLavender;
}

test("the themes come from the tokens alone, so no file uses a dark: utility", () => {
  expect(sources.length).toBeGreaterThan(50);
  expect(offenders(sources, DARK_UTILITY)).toEqual([]);
});

test("a colour is written only in index.css", () => {
  expect(
    offenders(
      sources.filter(([path]) => path !== "./index.css"),
      COLOUR_LITERAL,
    ),
  ).toEqual([]);
});

test("no file names violet, lavender or a purple palette", () => {
  expect(offenders(sources, VIOLET_WORD)).toEqual([]);
});

test("every colour in index.css is a hex value or a mix of tokens, and none is violet or lavender", () => {
  expect(indexCss).not.toMatch(/\b(?:oklch|oklab|lch|lab|hsla?|hwb|rgba?)\(/i);
  const hexes = indexCss.match(HEX) ?? [];

  expect(hexes.length).toBeGreaterThan(30);
  expect(hexes.filter(isVioletOrLavender)).toEqual([]);
});

test.each(["#7c3aed", "#9333ea", "#8b5cf6", "#6a5acd", "#e6e6fa", "#c9b8f0"])(
  "the violet check catches %s",
  (hex) => {
    expect(isVioletOrLavender(hex)).toBe(true);
  },
);

test.each([
  "#2b45d9",
  "#6e9cff",
  "#1a2a9e",
  "#141414",
  "#f4f4f4",
  "#e5484d",
  "#e35d0b",
  "#ffc93c",
  "#b58863",
  "#d9ccb7",
])("the violet check lets %s through", (hex) => {
  expect(isVioletOrLavender(hex)).toBe(false);
});

test.each([
  '<path stroke="white" />',
  '<path fill={"red"} />',
  "<path stroke={'white'} />",
  "<path stop-color='gold' />",
  '<Check color="red" />',
  "<Check color='rebeccapurple' />",
  '<Check color={"white"} />',
  '<RepertoireTable color="white" />',
  'style={{ backgroundColor: "white" }}',
  '{ color: "rebeccapurple" }',
  "bg-[red]",
  "text-[color:red]",
  "border-[white]",
  "fill-[rebeccapurple]",
  "ring-offset-red-500",
  "ring-offset-white",
  "placeholder-blue-400",
  "placeholder:text-gray-500",
  "hover:bg-red-500/50",
  "text-mauve-500",
  "bg-olive-100",
  "border-mist-200",
  "ring-taupe-300",
  "border-t-slate-200",
  "inset-ring-black",
  "bg-orange-500",
  "text-violet-600",
])("the guard catches %s", (probe) => {
  expect(COLOUR_LITERAL.test(probe)).toBe(true);
});

test.each([
  "bg-ground",
  "bg-paper",
  "text-ink",
  "text-muted",
  "text-cobalt",
  "text-on-cobalt",
  "border-line",
  "border-line-strong",
  "border-card-border",
  "text-error-ink",
  "text-coral-text",
  "bg-coral",
  "fill-orange",
  "stroke-sun-ring",
  "bg-square-light",
  'stroke="currentColor"',
  'fill="var(--coral)"',
  "ring-offset-paper",
  "placeholder:text-muted",
  "bg-transparent",
  "border-input",
  'user_color: "white" | "black"',
  'color: "white" | "black"',
  '<RepertoireTable side="white" />',
  '<Check color="currentColor" />',
  '<Check color="var(--cobalt)" />',
  "bg-[var(--scrim)]",
  "bg-[color-mix(in_oklab,var(--ink)_8%,transparent)]",
])("the guard lets %s through", (probe) => {
  expect(COLOUR_LITERAL.test(probe)).toBe(false);
});
