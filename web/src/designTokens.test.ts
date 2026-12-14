import { readFile } from "node:fs/promises";
import { expect, test } from "vitest";

const indexCss = await readFile("src/index.css", "utf8");

const LIGHT = {
  paper: "#ffffff",
  ground: "#f4f4f4",
  ink: "#141414",
  muted: "#6b6b6b",
  cobalt: "#2b45d9",
  "on-cobalt": "#ffffff",
  "inverse-ground": "#141414",
  "inverse-surface": "#212121",
  "inverse-muted": "#9c9c9c",
  coral: "#e5484d",
  "coral-text": "#c62c33",
  orange: "#e35d0b",
  "orange-text": "#b04400",
  sun: "#ffc93c",
  "sun-ring": "#b08400",
  "sun-text": "#876200",
  "sun-ink": "#1d1600",
  "error-ink": "#b42318",
  "square-light": "#f0d9b5",
  "square-dark": "#b58863",
  "coord-on-light": "#6f4e33",
  "coord-on-dark": "#2e1d0e",
  sand: "#d9ccb7",
  "sand-light": "#e9e0d2",
  "sand-deep": "#a8794a",
} as const;

const MIXED = {
  line: "color-mix(in oklab, var(--ink) 11%, transparent)",
  "line-strong": "color-mix(in oklab, var(--ink) 20%, transparent)",
  "card-border": "color-mix(in oklab, var(--ink) 8%, transparent)",
  "cobalt-hover": "color-mix(in oklab, var(--cobalt) 84%, var(--ground))",
  "last-move": "color-mix(in oklab, var(--sun) 58%, transparent)",
} as const;

const DARK = {
  paper: "#1c1c1c",
  ground: "#121212",
  ink: "#f2f2f2",
  muted: "#adadad",
  cobalt: "#6e9cff",
  "on-cobalt": "#121212",
  coral: "#ff6b70",
  "coral-text": "#ff6b70",
  orange: "#ff8a3d",
  "orange-text": "#ff8a3d",
  "sun-ring": "#ffc93c",
  "sun-text": "#ffc93c",
  "error-ink": "#ff9b8f",
} as const;

const RADII = {
  board: "4px",
  tile: "6px",
  sm: "8px",
  btn: "8px",
  md: "12px",
  lg: "20px",
} as const;

const TYPE_STEPS = [
  "display",
  "headline",
  "title",
  "card-title",
  "body",
  "small",
  "label",
  "statement",
];

const BOARD_INK = "#141414";
const BOARD_COBALT = "#1a2a9e";
const NORMAL_TEXT = 4.5;
const GRAPHIC = 3;

function declarations(block: string) {
  return Object.fromEntries(
    [...block.matchAll(/--([a-z0-9-]+):\s*([^;]+);/g)].map(
      ([, name, value]) => [name, value.replace(/\s+/g, " ").trim()],
    ),
  );
}

const light = declarations(indexCss.match(/^:root \{([^}]*)\}/m)?.[1] ?? "");
const dark = declarations(
  indexCss.match(
    /@media \(prefers-color-scheme: dark\) \{\s*:root \{([^}]*)\}/,
  )?.[1] ?? "",
);
const themeInline = declarations(
  indexCss.match(/@theme inline \{([^}]*)\}/)?.[1] ?? "",
);
const theme = declarations(indexCss.match(/^@theme \{([^}]*)\}/m)?.[1] ?? "");

function channel(hex: string, at: number) {
  const value = parseInt(hex.slice(at, at + 2), 16) / 255;
  return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
}

function luminance(hex: string) {
  return (
    0.2126 * channel(hex, 1) +
    0.7152 * channel(hex, 3) +
    0.0722 * channel(hex, 5)
  );
}

function contrast(a: string, b: string) {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

const colourIn = (scheme: "light" | "dark", name: keyof typeof LIGHT) =>
  scheme === "dark" && name in DARK
    ? DARK[name as keyof typeof DARK]
    : LIGHT[name];

test("the light palette is the DESIGN.md palette", () => {
  const expected = { ...LIGHT, ...MIXED };

  for (const [name, value] of Object.entries(expected)) {
    expect({ name, value: light[name] }).toEqual({ name, value });
  }
});

test("the dark scheme swaps exactly the tokens DESIGN.md gives a dark value, and the scrim", () => {
  expect(Object.keys(dark).toSorted()).toEqual(
    [...Object.keys(DARK), "scrim"].toSorted(),
  );
  for (const [name, value] of Object.entries(DARK)) {
    expect({ name, value: dark[name] }).toEqual({ name, value });
  }
});

test("every palette token is a Tailwind colour, so utilities and components take it", () => {
  for (const name of [...Object.keys(LIGHT), ...Object.keys(MIXED)]) {
    expect(themeInline[`color-${name}`]).toBe(`var(--${name})`);
  }
});

test("the two shadcn names still in use resolve, each to a token of the palette, and no other shadcn name is left", () => {
  for (const name of ["border", "accent"]) {
    expect(light[name]).toBeTruthy();
    expect(themeInline[`color-${name}`]).toBe(`var(--${name})`);
  }
  for (const name of [
    "background",
    "foreground",
    "primary",
    "primary-foreground",
    "primary-hover",
    "secondary",
    "secondary-foreground",
    "muted-foreground",
    "accent-foreground",
    "destructive",
    "destructive-foreground",
    "input",
    "ring",
    "spot",
    "on-spot-2",
  ]) {
    expect({ name, light: light[name] }).toEqual({ name, light: undefined });
    expect(themeInline[`color-${name}`]).toBeUndefined();
  }
});

test("every var() in index.css points at a token that is declared there", () => {
  const declared = new Set([
    ...Object.keys(light),
    ...Object.keys(dark),
    ...Object.keys(theme),
  ]);
  const used = [...indexCss.matchAll(/var\(--([a-z0-9-]+)/g)].map(
    ([, name]) => name,
  );

  expect(used.filter((name) => !declared.has(name))).toEqual([]);
});

test("the board keeps its wood, ink and cobalt in both schemes", () => {
  expect(dark["square-light"]).toBeUndefined();
  expect(dark["square-dark"]).toBeUndefined();
  expect(light["board-ink"]).toBe(BOARD_INK);
  expect(light["board-cobalt"]).toBe(BOARD_COBALT);
  for (const squares of [LIGHT["square-light"], LIGHT["square-dark"]]) {
    expect(contrast(BOARD_INK, squares)).toBeGreaterThanOrEqual(GRAPHIC);
    expect(contrast(BOARD_COBALT, squares)).toBeGreaterThanOrEqual(GRAPHIC);
  }
});

test("each board coordinate reads at 4.5:1 on the square it is drawn on, in both schemes", () => {
  expect(dark["coord-on-light"]).toBeUndefined();
  expect(dark["coord-on-dark"]).toBeUndefined();
  expect(light["sq-coord-on-light"]).toBe("var(--coord-on-light)");
  expect(light["sq-coord-on-dark"]).toBe("var(--coord-on-dark)");
  expect(
    contrast(LIGHT["coord-on-light"], LIGHT["square-light"]),
  ).toBeGreaterThanOrEqual(NORMAL_TEXT);
  expect(
    contrast(LIGHT["coord-on-dark"], LIGHT["square-dark"]),
  ).toBeGreaterThanOrEqual(NORMAL_TEXT);
});

test("the better-move arrow is the board cobalt and the goal arrow the board ink", () => {
  expect(light["arrow-better"]).toBe("var(--board-cobalt)");
  expect(light["arrow-goal"]).toBe("var(--board-ink)");
  expect(dark["arrow-better"]).toBeUndefined();
  expect(dark["arrow-goal"]).toBeUndefined();
});

test.each([
  ["stamp-blunder", "stamp-ink", "#e5484d", "#ffffff"],
  ["stamp-mistake", "stamp-ink", "#e35d0b", "#ffffff"],
  ["stamp-inaccuracy", "stamp-inaccuracy-ink", "#ffc93c", "#1d1600"],
])(
  "the %s disc and its mark keep their light colours in both schemes and reach 3:1",
  (disc, ink, discHex, inkHex) => {
    expect(light[disc]).toBe(discHex);
    expect(light[ink]).toBe(inkHex);
    expect(dark[disc]).toBeUndefined();
    expect(dark[ink]).toBeUndefined();
    expect(contrast(discHex, inkHex)).toBeGreaterThanOrEqual(GRAPHIC);
  },
);

test.each(["light", "dark"] as const)(
  "the %s scheme keeps AA contrast on its text pairs and the sun ring as a graphic",
  (scheme) => {
    const pick = (name: keyof typeof LIGHT) => colourIn(scheme, name);
    const text: [keyof typeof LIGHT, keyof typeof LIGHT][] = [
      ["ink", "paper"],
      ["ink", "ground"],
      ["muted", "paper"],
      ["muted", "ground"],
      ["cobalt", "paper"],
      ["cobalt", "ground"],
      ["on-cobalt", "cobalt"],
      ["coral-text", "paper"],
      ["orange-text", "paper"],
      ["sun-text", "paper"],
      ["error-ink", "paper"],
      ["error-ink", "ground"],
    ];

    for (const [foreground, background] of text) {
      expect({
        pair: `${foreground} on ${background}`,
        ratio: contrast(pick(foreground), pick(background)) >= NORMAL_TEXT,
      }).toEqual({ pair: `${foreground} on ${background}`, ratio: true });
    }
    for (const ground of ["paper", "ground"] as const) {
      expect(contrast(pick("sun-ring"), pick(ground))).toBeGreaterThanOrEqual(
        GRAPHIC,
      );
    }
  },
);

function inkOver(ink: string, share: number, base: string) {
  const mixed = [1, 3, 5].map((at) =>
    Math.round(
      parseInt(ink.slice(at, at + 2), 16) * share +
        parseInt(base.slice(at, at + 2), 16) * (1 - share),
    )
      .toString(16)
      .padStart(2, "0"),
  );
  return `#${mixed.join("")}`;
}

test.each(["light", "dark"] as const)(
  "the %s scheme draws a field's border at 3:1 against the paper and the ground",
  (scheme) => {
    const pick = (name: keyof typeof LIGHT) => colourIn(scheme, name);
    const share = Number(/ink\) (\d+)%/.exec(light.field)?.[1]) / 100;

    expect(light.field).toMatch(
      /^color-mix\(in oklab, var\(--ink\) \d+%, transparent\)$/,
    );
    for (const ground of ["paper", "ground"] as const) {
      const border = inkOver(pick("ink"), share, pick(ground));
      expect(contrast(border, pick(ground))).toBeGreaterThanOrEqual(GRAPHIC);
    }
  },
);

test("the sun stamp text is readable on the sun fill", () => {
  expect(contrast(LIGHT["sun-ink"], LIGHT.sun)).toBeGreaterThanOrEqual(
    NORMAL_TEXT,
  );
});

test("the type is Onest for words and JetBrains Mono for counted things, each with a size-matched fallback", () => {
  expect(theme["font-sans"]).toMatch(/^"Onest", "Onest Fallback", /);
  expect(theme["font-mono"]).toMatch(
    /^"JetBrains Mono", "JetBrains Mono Fallback", /,
  );
  for (const family of ["Onest", "JetBrains Mono"]) {
    expect(indexCss).toContain(`font-family: "${family}";`);
    expect(indexCss).toContain(`font-family: "${family} Fallback";`);
  }
  const fallbacks =
    indexCss.match(/font-family: "[^"]+ Fallback";[^}]*}/g) ?? [];
  expect(fallbacks.length).toBeGreaterThanOrEqual(4);
  for (const face of fallbacks) {
    expect(face).toMatch(/size-adjust: [\d.]+%/);
    expect(face).toMatch(/ascent-override: [\d.]+%/);
    expect(face).toMatch(/descent-override: [\d.]+%/);
  }
});

test("the fonts are the app's own woff2 files, and Archivo is gone", () => {
  const urls = [...indexCss.matchAll(/url\("([^"]+)"\)/g)].map(
    ([, url]) => url,
  );

  expect(urls.toSorted()).toEqual([
    "./fonts/jetbrains-mono/jetbrains-mono-latin-var.woff2",
    "./fonts/onest/onest-latin-var.woff2",
  ]);
  expect(indexCss).not.toMatch(/archivo/i);
  expect(indexCss).toMatch(/font-display: swap/);
});

test("each font family ships its SIL Open Font Licence 1.1 beside the files", () => {
  const licences = import.meta.glob<string>("./fonts/*/OFL.txt", {
    query: "?raw",
    import: "default",
    eager: true,
  });

  expect(Object.keys(licences).toSorted()).toEqual([
    "./fonts/jetbrains-mono/OFL.txt",
    "./fonts/onest/OFL.txt",
  ]);
  for (const text of Object.values(licences)) {
    expect(text).toMatch(/SIL OPEN FONT LICENSE Version 1\.1/);
  }
});

test("the radii and the type scale are theme tokens", () => {
  for (const [name, value] of Object.entries(RADII)) {
    expect(theme[`radius-${name}`]).toBe(value);
  }
  for (const step of TYPE_STEPS) {
    expect(theme[`text-${step}`]).toBeTruthy();
    expect(theme[`text-${step}--line-height`]).toBeTruthy();
  }
});
