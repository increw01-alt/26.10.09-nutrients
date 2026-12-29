// 앱 안내 배너 종류와 메인의 스토어 링크. 실행: node --test tests/appbanner.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const read = (p) => readFileSync(new URL("../" + p, import.meta.url), "utf8");
const src = read("assets/js/layout.js");
const pick = (name) => {
  const m = src.match(new RegExp("  function " + name + "\\([\\s\\S]*?\\r?\\n  }\\r?\\n"));
  assert.ok(m, name);
  return m[0];
};
const mode = vm.runInNewContext("(function(){" + pick("isIosSafari") + pick("appBannerMode") + "return appBannerMode;})()");
const win = {};
vm.runInNewContext(read("assets/js/config.js"), { window: win });
const apps = win.SITE.apps;

const ANDROID = "Mozilla/5.0 (Linux; Android 14; SM-S921N) AppleWebKit/537.36 Chrome/130.0 Mobile Safari/537.36";
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1";
const IPHONE_CHROME = IPHONE.replace("Version/18.0", "CriOS/130.0");
const DESKTOP = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0 Safari/537.36";
const soon = { android: "https://play", ios: "" }, both = { android: "https://play", ios: "https://apple" };

test("안드로이드는 구글플레이로", () => {
  assert.equal(mode(ANDROID, "Linux armv8l", 5, soon), "play");
  assert.equal(mode(ANDROID + " KAKAOTALK", "Linux armv8l", 5, soon), "play");
});
test("아이폰은 심사 중이면 Safari 에서만 안내, 주소가 생기면 모든 브라우저에서 App Store 로", () => {
  assert.equal(mode(IPHONE, "iPhone", 5, soon), "ios");
  assert.equal(mode(IPHONE_CHROME, "iPhone", 5, soon), "");
  assert.equal(mode(IPHONE, "iPhone", 5, both), "appstore");
  assert.equal(mode(IPHONE_CHROME, "iPhone", 5, both), "appstore");
});
test("데스크톱은 스토어 배너를 띄우지 않는다", () => {
  assert.equal(mode(DESKTOP, "Win32", 0, both), "");
  assert.equal(mode(DESKTOP, "Win32", 0, undefined), "");
});
test("구글플레이 주소가 앱 ID·메인 링크와 같다", () => {
  assert.ok(apps.android.endsWith("id=" + JSON.parse(read("app/capacitor.config.json")).appId));
  assert.ok(read("index.html").includes('href="' + apps.android + '"'));
});
test("App Store 주소가 없는 동안은 심사 중 표시가 링크가 아니다", () => {
  assert.match(read("index.html"), /<div class="store-link is-soon" data-store-soon="appstore">/);
  assert.ok(apps.ios === "" || apps.ios.startsWith("https://apps.apple.com/"));
});
