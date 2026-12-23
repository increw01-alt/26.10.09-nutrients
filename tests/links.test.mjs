// data.js 의 내부 링크 주소 — 확장자 없는 정식 주소와 해시 필터, 옛 쿼리 주소 읽기
import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../assets/js/data.js", import.meta.url), "utf8");
function load(href, root = "../") {
  const listeners = {}, location = new URL(href);
  let reloads = 0;
  const loc = { get href() { return location.href; }, get search() { return location.search; }, get hash() { return location.hash; }, reload() { reloads++; } };
  const window = { addEventListener: (k, f) => { listeners[k] = f; } };
  const document = { documentElement: { getAttribute: () => root }, addEventListener() {}, querySelector: () => null, querySelectorAll: () => [] };
  vm.runInNewContext(src, { window, document, location: loc, URL, URLSearchParams, console, setTimeout, clearTimeout });
  return { D: window.YJ || window.D || window.Data || Object.values(window).find((v) => v && v.compatUrl), listeners, reloads: () => reloads };
}

test("내부 링크에 .html 이 없고 필터는 해시에 담긴다", () => {
  const { D } = load("https://example.test/i/zinc");
  assert.equal(D.url("index.html"), "../");
  assert.equal(D.url("function/bone.html"), "../function/bone");
  assert.equal(D.url("assets/js/config.js"), "../assets/js/config.js");
  assert.equal(D.ingredientUrl("zinc"), "../i/zinc");
  assert.equal(D.productsUrl("zinc"), "../products#ingredient=zinc");
  assert.equal(D.productsUrl(), "../products");
  assert.equal(D.compatUrl(["zinc", "copper"]), "../compatibility#items=zinc,copper");
});

test("qs 는 새 해시 필터와 옛 쿼리 주소를 모두 읽고, 다른 해시는 필터로 보지 않는다", () => {
  assert.equal(load("https://example.test/compatibility#items=zinc,copper").D.qs("items"), "zinc,copper");
  assert.equal(load("https://example.test/compatibility?items=zinc").D.qs("items"), "zinc");
  assert.equal(load("https://example.test/products?ingredient=zinc#ingredient=lutein").D.qs("ingredient"), "lutein");
  assert.equal(load("https://example.test/ingredients#tag=%EB%88%88").D.qs("tag"), "눈");
  assert.equal(load("https://example.test/my#import=YJ1-x").D.qs("import"), null);
  assert.equal(load("https://example.test/products#ingredient=gla").D.pageUrl().href, "https://example.test/products");
  assert.equal(load("https://example.test/drug?id=1#sec-pairing").D.pageUrl().hash, "#sec-pairing");
});

test("열린 페이지에서 필터 해시가 바뀌면 다시 읽고, 다른 해시에는 반응하지 않는다", () => {
  const a = load("https://example.test/products#ingredient=gla"); a.listeners.hashchange(); assert.equal(a.reloads(), 1);
  const b = load("https://example.test/products#main"); b.listeners.hashchange(); assert.equal(b.reloads(), 0);
});
