// 통계·자료 페이지 검색 (data.js refMatches + data/ref-pages.json)
import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL("../" + p, import.meta.url), "utf8");
const items = JSON.parse(read("data/ref-pages.json")).items;
const ingredients = JSON.parse(read("data/ingredients.json")).items;
const loc = new URL("https://example.test/search");
const window = { location: loc, addEventListener() {}, SITE: {} };
const document = { documentElement: { getAttribute: () => "./", dataset: {} }, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [], getElementById: () => null };
vm.runInNewContext(read("assets/js/data.js"), { window, document, location: loc, URL, URLSearchParams, console, fetch: () => Promise.reject(new Error("x")), setTimeout });
const D = window.Data;
const first = (q) => (D.refMatches(items, q)[0] || {}).path;

test("찾는 말로 자료 페이지가 나온다", () => {
  for (const [q, path] of [["영양제 부작용", "adverse-events.html"], ["회수", "recalls.html"], ["비타민C 많은 음식", "nutrient-foods.html"], ["상한 섭취량", "upper-limits.html"], ["한국인 부족 영양소", "nutrient-gaps.html"], ["직구", "overseas.html"]]) assert.equal(first(q), path, q);
});

test("성분 이름만 검색하면 자료 페이지가 끼어들지 않는다", () => {
  for (const it of ingredients) assert.deepEqual([...D.refMatches(items, it.name)].map((p) => p.path), [], it.name);
  assert.equal(D.refMatches(items, "비").length, 0);
});
