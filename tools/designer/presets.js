// Ready-made sprites for the painter: palms and cars (left halves; the
// right half is the mirror). '#' = black, 'o' = the car's light colour.
// Generic shapes drawn for Chronium: no real make is copied.
(function (root) {
  "use strict";
  // a row of `w` cells from spans [from, to, char] (to inclusive)
  const row = (w, ...spans) => { const a = new Array(w).fill("."); for (const [f, t, ch = "#"] of spans) for (let i = f; i <= t; i++) a[i] = ch; return a.join(""); };
  const W = 22;
  const wedge = [
    row(W, [10, 21]),
    row(W, [9, 21]),
    row(W, [8, 9]),
    row(W, [7, 8]),
    row(W, [6, 7]),
    row(W, [5, 21]),
    row(W, [0, 21]),
    row(W, [0, 21]),
    row(W, [3, 4], [6, 21]),
    row(W, [2, 21]),
    row(W, [2, 3], [4, 21, "o"]),
    row(W, [2, 3], [4, 21, "o"]),
    row(W, [2, 21]),
    row(W, [2, 17]),
    row(W, [2, 17]),
    row(W, [1, 21]),
    row(W, [2, 7], [14, 15]),
    row(W, [2, 7]),
    row(W, [2, 7]),
  ];
  const coupe = [
    row(W, [12, 21]),
    row(W, [10, 21]),
    row(W, [9, 10], [12, 21, "."]),
    row(W, [8, 9]),
    row(W, [7, 8]),
    row(W, [6, 7]),
    row(W, [3, 21]),
    row(W, [2, 21]),
    row(W, [1, 21]),
    row(W, [1, 2], [3, 8, "o"], [9, 21]),
    row(W, [1, 2], [3, 8, "o"], [9, 16], [17, 21, "o"]),
    row(W, [1, 21]),
    row(W, [1, 16]),
    row(W, [1, 16]),
    row(W, [1, 21]),
    row(W, [0, 21]),
    row(W, [1, 6], [12, 13]),
    row(W, [1, 6]),
    row(W, [1, 6]),
  ];
  const louvre = [
    row(W, [9, 21]),
    row(W, [8, 21]),
    row(W, [7, 8], [9, 21]),
    row(W, [6, 7]),
    row(W, [6, 21]),
    row(W, [5, 6]),
    row(W, [5, 21]),
    row(W, [4, 5]),
    row(W, [1, 21]),
    row(W, [1, 21]),
    row(W, [1, 21, "o"]),
    row(W, [1, 21]),
    row(W, [1, 15], [20, 21]),
    row(W, [1, 15], [20, 21]),
    row(W, [1, 21]),
    row(W, [0, 21]),
    row(W, [1, 7], [15, 16]),
    row(W, [1, 7]),
  ];
  const P = 16;
  // 16 x 32: crown of drooping fronds, trunk leaning toward the road (right)
  const palm = [
    row(P, [9, 10]),
    row(P, [4, 7], [9, 10], [12, 14]),
    row(P, [2, 4], [7, 12], [14, 15]),
    row(P, [1, 2], [5, 13], [15, 15]),
    row(P, [0, 1], [4, 6], [8, 9], [11, 13]),
    row(P, [0, 0], [3, 4], [8, 9], [12, 14]),
    row(P, [2, 3], [8, 9], [13, 14]),
    row(P, [1, 2], [8, 9], [14, 15]),
    row(P, [1, 1], [8, 9], [15, 15]),
    row(P, [0, 0], [8, 9]),
    row(P, [8, 9]),
    row(P, [8, 9]),
    row(P, [7, 8]),
    row(P, [7, 8]),
    row(P, [7, 8]),
    row(P, [7, 8]),
    row(P, [6, 8]),
    row(P, [6, 7]),
    row(P, [6, 7]),
    row(P, [6, 7]),
    row(P, [6, 7]),
    row(P, [5, 7]),
    row(P, [5, 7]),
    row(P, [5, 6]),
    row(P, [5, 6]),
    row(P, [5, 6]),
    row(P, [5, 7]),
    row(P, [5, 7]),
    row(P, [5, 7]),
    row(P, [4, 7]),
    row(P, [4, 7]),
    row(P, [4, 8]),
  ];
  // 16 x 32: a straighter, taller palm with a smaller crown
  const palmTall = [
    row(P, [7, 8]),
    row(P, [3, 6], [9, 12]),
    row(P, [1, 3], [5, 10], [12, 14]),
    row(P, [0, 1], [4, 11], [14, 15]),
    row(P, [3, 4], [7, 8], [11, 12]),
    row(P, [2, 3], [7, 8], [12, 13]),
    row(P, [1, 2], [7, 8], [13, 14]),
    row(P, [7, 8]), row(P, [7, 8]), row(P, [7, 8]), row(P, [7, 8]), row(P, [7, 8]),
    row(P, [7, 8]), row(P, [7, 8]), row(P, [6, 8]), row(P, [6, 8]), row(P, [6, 7]),
    row(P, [6, 7]), row(P, [6, 7]), row(P, [6, 7]), row(P, [6, 7]), row(P, [6, 7]),
    row(P, [6, 8]), row(P, [6, 8]), row(P, [6, 8]), row(P, [6, 8]), row(P, [6, 8]),
    row(P, [5, 8]), row(P, [5, 8]), row(P, [5, 8]), row(P, [5, 9]), row(P, [5, 9]),
  ];
  // 12 x 32: a slim palm (narrow crown) so three sizes fit side by side under engine 2's 16-pixel rule
  const S12 = 12;
  const palmSlim = [
    row(S12, [5, 6]),
    row(S12, [2, 4], [7, 9]),
    row(S12, [1, 2], [4, 7], [9, 10]),
    row(S12, [0, 1], [3, 8], [10, 11]),
    row(S12, [2, 3], [5, 6], [8, 9]),
    row(S12, [1, 2], [5, 6], [9, 10]),
    row(S12, [0, 1], [5, 6], [10, 11]),
    row(S12, [0, 0], [5, 6], [11, 11]),
    row(S12, [5, 6]), row(S12, [5, 6]), row(S12, [5, 6]), row(S12, [5, 6]),
    row(S12, [4, 5]), row(S12, [4, 5]), row(S12, [4, 5]), row(S12, [4, 5]), row(S12, [4, 5]),
    row(S12, [4, 6]), row(S12, [4, 6]), row(S12, [4, 5]), row(S12, [4, 5]), row(S12, [4, 5]),
    row(S12, [4, 5]), row(S12, [4, 6]), row(S12, [4, 6]), row(S12, [4, 6]), row(S12, [4, 6]),
    row(S12, [3, 6]), row(S12, [3, 6]), row(S12, [3, 6]), row(S12, [3, 7]), row(S12, [3, 7]),
  ];
  const api = {
    cars: { "Louvred fastback": louvre, "Wedge GT": wedge, "Coupe": coupe },
    palms: { "Slim palm": palmSlim, "Palm": palm, "Tall palm": palmTall },
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PRESETS = api;
})(typeof window !== "undefined" ? window : globalThis);
