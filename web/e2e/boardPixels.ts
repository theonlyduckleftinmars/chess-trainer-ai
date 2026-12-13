import type { Locator } from "@playwright/test";

export type Shade = "light" | "dark";
export type ArrowKind = "better" | "goal";

export type ArrowReading = {
  kind: ArrowKind;
  endSquare: string;
  endPiece: string | null;
  head: number[];
  tail: number[];
  ownColour: number;
};

export type BoardReading = {
  arrows: ArrowReading[];
  shaft: { kind: ArrowKind; square: string; shade: Shade; ratio: number }[];
  tint: { square: string; shade: Shade; pixel: number[]; expected: number[] }[];
  bare: Record<Shade, number[]>;
};

export async function readBoard(plate: Locator): Promise<BoardReading> {
  const png = (await plate.screenshot({ animations: "disabled" })).toString(
    "base64",
  );
  return plate.evaluate(async (frame, encoded) => {
    type Point = [number, number];
    type Rgb = [number, number, number];

    const bytes = Uint8Array.from(atob(encoded), (c) => c.charCodeAt(0));
    const bitmap = await createImageBitmap(
      new Blob([bytes], { type: "image/png" }),
    );
    const canvas = document.createElement("canvas");
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    if (!context) throw new Error("no canvas to read the screenshot with");
    context.drawImage(bitmap, 0, 0);
    const pixels = context.getImageData(0, 0, canvas.width, canvas.height);

    const at = ([x, y]: Point): Rgb => {
      const i = (Math.floor(y) * pixels.width + Math.floor(x)) * 4;
      return [pixels.data[i], pixels.data[i + 1], pixels.data[i + 2]];
    };
    const luminance = ([r, g, b]: Rgb) => {
      const [lr, lg, lb] = [r, g, b].map((channel) => {
        const value = channel / 255;
        return value <= 0.04045
          ? value / 12.92
          : ((value + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
    };
    const ratio = (a: Rgb, b: Rgb) => {
      const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
      return (high + 0.05) / (low + 0.05);
    };
    const mix = (...points: Point[]): Point => [
      points.reduce((sum, p) => sum + p[0], 0) / points.length,
      points.reduce((sum, p) => sum + p[1], 0) / points.length,
    ];
    const step = (from: Point, along: Point, by: number): Point => [
      from[0] + along[0] * by,
      from[1] + along[1] * by,
    ];
    const edgeBand = (fill: Rgb, from: Point, outward: Point) =>
      Math.max(
        ...[0, 0.5, 1, 1.5, 2, 2.5, 3].map((reach) =>
          ratio(fill, at(step(from, outward, reach))),
        ),
      );

    const token = (kind: ArrowKind): Rgb => {
      const swatch = frame.parentElement?.parentElement?.querySelector(
        `.fill-arrow-${kind} polygon`,
      );
      if (!swatch) throw new Error("the key shows no " + kind + " arrow");
      context.clearRect(0, 0, 1, 1);
      context.fillStyle = getComputedStyle(swatch).fill;
      context.fillRect(0, 0, 1, 1);
      const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
      return [r, g, b];
    };

    const origin = frame.getBoundingClientRect();
    const grid = frame.querySelector<HTMLElement>('[id$="-board"]');
    const svg = grid?.querySelector(":scope > svg");
    if (!grid || !svg) throw new Error("the board is not drawn");
    const svgBox = svg.getBoundingClientRect();
    const scale = svgBox.width / 2048;
    const toFrame = ([x, y]: Point): Point => [
      svgBox.left - origin.left + x * scale,
      svgBox.top - origin.top + y * scale,
    ];
    const squares = [
      ...grid.querySelectorAll<HTMLElement>("[data-square]"),
    ].map((element) => {
      const box = element.getBoundingClientRect();
      return {
        name: element.dataset.square ?? "",
        left: box.left - origin.left,
        top: box.top - origin.top,
        size: box.width,
        piece:
          element.querySelector<HTMLElement>("[data-piece]")?.dataset.piece ??
          null,
        marked: element.querySelector("[style*=last-move]") !== null,
      };
    });
    const shadeOf = (name: string): Shade =>
      (name.charCodeAt(0) - 97 + Number(name[1])) % 2 === 1 ? "dark" : "light";
    const unit = ([x, y]: Point): Point => {
      const length = Math.hypot(x, y);
      return [x / length, y / length];
    };
    const distanceToSegment = (p: Point, a: Point, b: Point) => {
      const ab: Point = [b[0] - a[0], b[1] - a[1]];
      const t = Math.max(
        0,
        Math.min(
          1,
          ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) /
            (ab[0] ** 2 + ab[1] ** 2),
        ),
      );
      return Math.hypot(p[0] - (a[0] + t * ab[0]), p[1] - (a[1] + t * ab[1]));
    };

    const arrows: ArrowReading[] = [];
    const shaft: BoardReading["shaft"] = [];
    for (const path of svg.querySelectorAll("path")) {
      const kind = path.getAttribute("stroke")?.includes("arrow-goal")
        ? "goal"
        : "better";
      const numbers = (path.getAttribute("d") ?? "").match(/-?[\d.]+/g) ?? [];
      const route: Point[] = [];
      for (let i = 0; i + 1 < numbers.length; i += 2) {
        route.push(toFrame([Number(numbers[i]), Number(numbers[i + 1])]));
      }
      const width = Number(path.getAttribute("stroke-width")) * scale;
      const end = route[route.length - 1];
      const heading = unit([
        end[0] - route[route.length - 2][0],
        end[1] - route[route.length - 2][1],
      ]);
      const side: Point = [-heading[1], heading[0]];
      const tip = step(end, heading, 0.75 * width);
      const base = step(end, heading, -0.95 * width);
      const corners = [
        step(base, side, 1.25 * width),
        step(base, side, -1.25 * width),
      ];
      const centroid = mix(tip, ...corners);
      const headFill = at(centroid);
      const head = corners.map((corner) => {
        const middle = mix(tip, corner);
        const edge = unit([tip[0] - corner[0], tip[1] - corner[1]]);
        const normal: Point = [-edge[1], edge[0]];
        const outward =
          (middle[0] - centroid[0]) * normal[0] +
            (middle[1] - centroid[1]) * normal[1] <
          0
            ? ([-normal[0], -normal[1]] as Point)
            : normal;
        return edgeBand(headFill, middle, outward);
      });

      const startHeading = unit([
        route[1][0] - route[0][0],
        route[1][1] - route[0][1],
      ]);
      const startSide: Point = [-startHeading[1], startHeading[0]];
      const inside = step(route[0], startHeading, 0.25 * (svgBox.width / 8));
      const tailFill = at(inside);
      const tail = [1, -1].map((direction) =>
        edgeBand(tailFill, step(inside, startSide, (direction * width) / 2), [
          startSide[0] * direction,
          startSide[1] * direction,
        ]),
      );

      const target = squares.find(
        (s) =>
          end[0] >= s.left &&
          end[0] < s.left + s.size &&
          end[1] >= s.top &&
          end[1] < s.top + s.size,
      );
      arrows.push({
        kind,
        endSquare: target?.name ?? "",
        endPiece: target?.piece ?? null,
        head,
        tail,
        ownColour: Math.max(
          ...headFill.map((channel, i) => Math.abs(channel - token(kind)[i])),
        ),
      });

      for (const square of squares) {
        const centre: Point = [
          square.left + square.size / 2,
          square.top + square.size / 2,
        ];
        const onShaft = route
          .slice(1)
          .some((to, i) => distanceToSegment(centre, route[i], to) < 1.5);
        const isStart = distanceToSegment(centre, route[0], route[0]) < 1;
        if (
          !onShaft ||
          isStart ||
          square.name === target?.name ||
          square.piece
        ) {
          continue;
        }
        const bare: Point = [square.left + square.size - 7, square.top + 7];
        shaft.push({
          kind,
          square: square.name,
          shade: shadeOf(square.name),
          ratio: ratio(at(centre), at(bare)),
        });
      }
    }

    const probe = (square: {
      left: number;
      top: number;
      size: number;
    }): Point => [
      square.left + square.size * 0.3,
      square.top + square.size * 0.12,
    ];
    const paint = (colour: string, underneath?: Rgb): Rgb => {
      context.clearRect(0, 0, 1, 1);
      if (underneath) {
        context.fillStyle = `rgb(${underneath.join(",")})`;
        context.fillRect(0, 0, 1, 1);
      }
      context.fillStyle = colour;
      context.fillRect(0, 0, 1, 1);
      const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
      return [r, g, b];
    };
    const resolved = (name: string) => {
      const span = document.createElement("span");
      span.style.backgroundColor = `var(${name})`;
      document.body.append(span);
      const css = getComputedStyle(span).backgroundColor;
      span.remove();
      return css;
    };
    const woodOf = (shade: Shade) =>
      paint(resolved(shade === "light" ? "--sq-light" : "--sq-dark"));
    const bare = {
      light: [
        ...at(
          probe(
            squares.find(
              (s) => !s.marked && !s.piece && shadeOf(s.name) === "light",
            ) ?? squares[0],
          ),
        ),
      ],
      dark: [
        ...at(
          probe(
            squares.find(
              (s) => !s.marked && !s.piece && shadeOf(s.name) === "dark",
            ) ?? squares[0],
          ),
        ),
      ],
    };

    const tint = squares
      .filter((square) => square.marked)
      .map((square) => {
        const shade = shadeOf(square.name);
        return {
          square: square.name,
          shade,
          pixel: [...at(probe(square))],
          expected: [...paint(resolved("--last-move"), woodOf(shade))],
        };
      });

    return { arrows, shaft, tint, bare };
  }, png);
}
