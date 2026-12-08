/* 해외 제품 라벨 조회(overseas.html) — 검색 버튼을 누를 때만 이용자의 브라우저가 미국 NIH DSLD 공개 API 를 직접 부른다(입력 중 자동 호출 없음).
 * 응답 정리는 assets/js/dsld.js(순수 함수). 라벨 내용은 저장하지 않고, 기능 문구는 보여 주지 않는다. */
(function () {
  "use strict";
  var D = window.Data, esc = D.esc, L = window.Dsld;
  document.addEventListener("DOMContentLoaded", function () {
    var form = document.getElementById("dsld-form"), input = document.getElementById("dsld-q");
    var list = document.getElementById("dsld-results"), detail = document.getElementById("dsld-detail"), status = document.getElementById("dsld-status");
    if (!form || !L) return;
    var mapP = null, byId = {}, busy = false;
    function getMap() {
      if (!mapP) mapP = Promise.all([D.ingredients(), D.dsldMap().catch(function () { return {}; })]).then(function (r) {
        var items = (r[0] && r[0].items) || [];
        items.forEach(function (it) { byId[it.id] = it; });
        return L.buildMap(items, r[1]);
      });
      return mapP;
    }
    function say(msg, bad) { status.textContent = msg || ""; status.className = "mt-3 text-sm " + (bad ? "font-semibold text-rose-700" : "text-ink-500"); }
    function getJson(url) { return fetch(url, { headers: { Accept: "application/json" } }).then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }); }
    function failed() { say("지금은 미국 NIH 서버에서 자료를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.", true); }

    function renderList(hits) {
      detail.innerHTML = "";
      if (!hits.length) { list.innerHTML = ""; say("찾은 라벨이 없습니다. 영문 제품명이나 브랜드명으로 다시 검색해 보세요."); return; }
      say("라벨 " + hits.length + "건 (관련도 순). 제품을 누르면 라벨의 성분표를 보여 드립니다.");
      list.innerHTML = hits.map(function (h) {
        return '<button type="button" data-dsld-id="' + esc(h.id) + '" class="w-full rounded-xl border border-ink-100 bg-white p-4 text-left hover:border-brand-300">' +
          '<span class="block font-bold text-ink-900">' + esc(h.name) + '</span>' +
          '<span class="mt-0.5 block text-xs text-ink-500">' + esc(h.brand) + (h.form ? " · " + esc(h.form) : "") + (h.date ? " · 라벨 등록 " + esc(h.date) : "") + '</span>' +
          (h.offMarket ? '<span class="mt-2 inline-block rounded-full bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800">미국 판매 종료로 표시된 라벨</span>' : "") + '</button>';
      }).join("");
    }
    function rowHtml(r, depth) {
      var it = r.id && byId[r.id];
      return '<tr class="border-t border-ink-100"><td class="py-2 pr-3 text-ink-900' + (depth ? " pl-4 text-ink-600" : " font-semibold") + '">' + esc(r.name) +
        (it ? ' <a class="ml-1 whitespace-nowrap text-xs font-bold text-brand-700 underline" href="' + D.ingredientUrl(it.id) + '">' + esc(D.shortName(it)) + '</a>' : "") +
        '</td><td class="whitespace-nowrap py-2 pr-3 text-right text-ink-800">' + (r.amount ? esc(r.amount) : '<span class="text-ink-400">표시 없음</span>') + '</td><td class="whitespace-nowrap py-2 text-right text-ink-500">' + esc(r.dv) + '</td></tr>' +
        r.sub.map(function (s) { return rowHtml(s, depth + 1); }).join("");
    }
    function renderLabel(lb) {
      var linked = lb.ids.filter(function (id) { return byId[id]; });
      detail.innerHTML = '<div class="rounded-2xl border border-ink-100 bg-white p-5">' +
        '<h2 class="text-lg font-extrabold text-ink-900">' + esc(lb.name) + '</h2>' +
        '<p class="mt-1 text-xs text-ink-500">' + esc(lb.brand) + (lb.form ? " · " + esc(lb.form) : "") + (lb.upc ? " · UPC " + esc(lb.upc) : "") + '</p>' +
        (lb.offMarket ? '<p class="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">이 라벨은 DSLD 에 미국 판매 종료로 표시돼 있습니다. 지금 파는 제품과 구성이 다를 수 있습니다.</p>' : "") +
        (lb.serving ? '<p class="mt-3 text-sm text-ink-700"><strong>1회 제공량</strong> ' + esc(lb.serving) + '</p>' : "") +
        (lb.rows.length ? '<div class="mt-3 overflow-x-auto"><table class="w-full text-sm"><thead><tr class="text-left text-xs text-ink-500"><th class="py-2 pr-3 font-semibold">라벨 성분</th><th class="whitespace-nowrap py-2 pr-3 text-right font-semibold">1회 제공량당</th><th class="whitespace-nowrap py-2 text-right font-semibold">%DV(미국)</th></tr></thead><tbody>' + lb.rows.map(function (r) { return rowHtml(r, 0); }).join("") + '</tbody></table></div>' : '<p class="mt-3 text-sm text-ink-500">이 라벨에는 성분표 자료가 없습니다.</p>') +
        (lb.other.length ? '<p class="mt-3 text-xs leading-relaxed text-ink-500"><strong class="text-ink-700">그 밖의 원료</strong> ' + esc(lb.other.join(", ")) + '</p>' : "") +
        '<p class="mt-3 text-xs leading-relaxed text-ink-500">%DV 는 미국 기준이며 한국의 영양성분 기준치·섭취기준과 다릅니다. 성분 사전 링크는 이름으로 연결한 것이라 원료 형태·함량 기준이 다를 수 있습니다.</p>' +
        '<div class="mt-4 flex flex-wrap gap-2">' +
        (linked.length >= 2 ? '<a class="btn-primary" href="' + D.compatUrl(linked) + '"><i data-lucide="scale"></i>이 성분들 궁합 체크</a>' : "") +
        '<a class="btn-outline" href="' + esc(lb.url) + '" target="_blank" rel="noopener"><i data-lucide="external-link"></i>DSLD 에서 라벨 원문 보기</a></div></div>';
      D.icons(detail);
      detail.scrollIntoView({ block: "start", behavior: "smooth" });
    }

    /* 바코드 번호 검색: 검색 결과 앞의 몇 건만 라벨을 받아 라벨의 UPC 가 입력한 번호와 같은 것을 연다(번호가 다른 라벨을 같은 제품처럼 보여 주지 않는다) */
    function byBarcode(code) {
      return Promise.all([getJson(L.searchUrl(code, 3)), getMap()]).then(function (r) {
        var hits = ((r[0] && r[0].hits) || []).map(L.parseHit), map = r[1];
        function next(i) {
          if (i >= hits.length) { say("이 바코드 번호의 라벨을 찾지 못했습니다. DSLD 는 미국 라벨 자료라 국내 제품 바코드는 나오지 않습니다. 영문 제품명으로도 검색해 보세요."); return null; }
          return getJson(L.labelApiUrl(hits[i].id)).then(function (d) {
            var lb = L.parseLabel(d, map);
            if (!L.sameBarcode(lb.upc, code)) return next(i + 1);
            say("바코드 번호가 같은 라벨을 찾았습니다."); renderLabel(lb); return null;
          });
        }
        return next(0);
      });
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var q = input.value.trim();
      if (busy) return;
      if (q.length < 2) { say("두 글자 이상 입력해 주세요."); return; }
      busy = true; say("미국 NIH DSLD 에서 찾는 중…"); list.innerHTML = ""; detail.innerHTML = "";
      var code = L.barcode(q);
      if (code) { byBarcode(code).catch(failed).then(function () { busy = false; }); return; }
      getJson(L.searchUrl(q, 20)).then(function (d) { renderList(((d && d.hits) || []).map(L.parseHit)); }).catch(failed).then(function () { busy = false; });
    });
    list.addEventListener("click", function (e) {
      var b = e.target.closest("[data-dsld-id]"); if (!b || busy) return;
      busy = true; detail.innerHTML = '<p class="text-sm text-ink-500">라벨을 불러오는 중…</p>';
      Promise.all([getJson(L.labelApiUrl(b.getAttribute("data-dsld-id"))), getMap()]).then(function (r) { renderLabel(L.parseLabel(r[0], r[1])); })
        .catch(function () { detail.innerHTML = ""; failed(); }).then(function () { busy = false; });
    });
  });
})();
