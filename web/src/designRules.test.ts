import { expect, test } from "vitest";

const BOARD_FILES = ["./review/Board.tsx"];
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

const sources = Object.entries(
  import.meta.glob<string>("./**/*.{ts,tsx,css}", {
    query: "?raw",
    import: "default",
    eager: true,
  }),
).filter(([path]) => !/\.test\.tsx?$|^\.\/test\//.test(path));

const without = (...paths: string[]) =>
  sources.filter(([path]) => !paths.includes(path));

function offenders(files: typeof sources, pattern: RegExp) {
  return files.filter(([, text]) => pattern.test(text)).map(([path]) => path);
}

test("the themes come from the tokens alone, so no file uses a dark: utility", () => {
  expect(sources.length).toBeGreaterThan(50);
  expect(offenders(sources, DARK_UTILITY)).toEqual([]);
});

test("a colour is written only in index.css and the board's constants", () => {
  expect(
    offenders(without("./index.css", ...BOARD_FILES), COLOUR_LITERAL),
  ).toEqual([]);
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
])("the guard catches %s", (probe) => {
  expect(COLOUR_LITERAL.test(probe)).toBe(true);
});

test.each([
  "bg-background",
  "text-spot",
  'stroke="currentColor"',
  'fill="var(--destructive)"',
  "ring-offset-background",
  "placeholder:text-muted-foreground",
  "bg-transparent",
  "border-input",
  'user_color: "white" | "black"',
  'color: "white" | "black"',
  '<RepertoireTable side="white" />',
  '<Check color="currentColor" />',
  '<Check color="var(--spot)" />',
  "bg-[var(--scrim)]",
])("the guard lets %s through", (probe) => {
  expect(COLOUR_LITERAL.test(probe)).toBe(false);
});
