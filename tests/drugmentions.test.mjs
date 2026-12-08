// 의약품 상호작용 문장 속 영양 성분 언급(assets/js/drugmentions.js) 테스트. 실행: node --test tests/drugmentions.test.mjs
// 문장은 식약처 e약은요 상호작용 본문(data/drugs/detail)의 실제 표현을 줄인 것.
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const M = createRequire(import.meta.url)("../assets/js/drugmentions.js");

test("이름이 적힌 문장을 원문 그대로 돌려준다", () => {
  const t = "테트라사이클린계 항생물질을 함께 복용하지 마십시오.다량의 우유, 칼슘제제와 함께 복용 시 우유 알칼리 증후군이 나타날 수 있습니다.\n철분 제제, 아연 제제와 함께 복용 시 의사 또는 약사와 상의하십시오.";
  const r = M.find(t);
  assert.deepEqual(r.map((x) => x.id), ["calcium", "iron", "zinc"]);
  assert.equal(r[0].sentences[0], "다량의 우유, 칼슘제제와 함께 복용 시 우유 알칼리 증후군이 나타날 수 있습니다.");
  assert.equal(r[1].sentences[0], r[2].sentences[0]);
});

test("약 분류 이름은 영양 성분 언급으로 보지 않는다", () => {
  assert.deepEqual(M.find("칼슘채널차단제, 칼륨보존성 이뇨제와 함께 복용하지 마십시오."), []);
  assert.deepEqual(M.find("철저히 지키십시오. 비타민 B12 는 해당 없음."), []);
  assert.deepEqual(M.find(""), []); assert.deepEqual(M.find(null), []);
});

test("비타민 글자·아스코르빈산 표기, 성분 사전에 없는 id 제외, 문장 수 상한", () => {
  const t = "200 mg 이상의 아스코르빈산(비타민 C)과 함께 복용 시 상의하십시오. 비타민 D와 그 유도체를 복용하지 마십시오. 비타민D 제제 주의하십시오. 다른 비타민 D 제제와 함께 복용하지 마십시오.";
  const r = M.find(t, (id) => id !== "vitamin-c");
  assert.deepEqual(r.map((x) => x.id), ["vitamin-d"]);
  assert.equal(r[0].sentences.length, 2);
});
