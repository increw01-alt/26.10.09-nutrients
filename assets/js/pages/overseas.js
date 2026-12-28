/* 해외 제품 라벨 조회(overseas.html, 영문 en/overseas.html) — 검색 버튼을 누를 때만 이용자의 브라우저가 미국 NIH DSLD 공개 API 를 직접 부른다(입력 중 자동 호출 없음).
 * 응답 정리는 assets/js/dsld.js(순수 함수). 라벨 내용은 저장하지 않고, 기능 문구는 보여 주지 않는다. 화면 문구는 <html lang> 에 따라 TEXT 표에서 고른다. */
(function () {
  "use strict";
  var D = window.Data, esc = D.esc, L = window.Dsld;
  var TEXT = {
    ko: {
      failed: "지금은 미국 NIH 서버에서 자료를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.",
      none: "찾은 라벨이 없습니다. 영문 제품명이나 브랜드명으로 다시 검색해 보세요.",
      found: function (n) { return "라벨 " + n + "건 (관련도 순). 제품을 누르면 라벨의 성분표를 보여 드립니다."; },
      entered: " · 라벨 등록 ", offBadge: "미국 판매 종료로 표시된 라벨",
      offNote: "이 라벨은 DSLD 에 미국 판매 종료로 표시돼 있습니다. 지금 파는 제품과 구성이 다를 수 있습니다.",
      serving: "1회 제공량", thName: "라벨 성분", thAmount: "1회 제공량당", thDv: "%DV(미국)", noAmount: "표시 없음", noRows: "이 라벨에는 성분표 자료가 없습니다.",
      other: "그 밖의 원료", note: "%DV 는 미국 기준이며 한국의 영양성분 기준치·섭취기준과 다릅니다. 성분 사전 링크는 이름으로 연결한 것이라 원료 형태·함량 기준이 다를 수 있습니다.",
      compat: "이 성분들 궁합 체크", source: "DSLD 에서 라벨 원문 보기", short: "두 글자 이상 입력해 주세요.", searching: "미국 NIH DSLD 에서 찾는 중…", loading: "라벨을 불러오는 중…",
      codeNone: "이 바코드 번호의 라벨을 찾지 못했습니다. DSLD 는 미국 라벨 자료라 국내 제품 바코드는 나오지 않습니다. 영문 제품명으로도 검색해 보세요.",
      codeFound: "바코드 번호가 같은 라벨을 찾았습니다.",
      blockedTitle: "반입차단 목록에 같은 이름이 있습니다",
      blockedNote: function (date) { return "식약처 목록(" + date + " 확인)과 이름만 맞춘 결과입니다. 부위·형태에 따라 해당하지 않을 수 있으니 사기 전에 공식 목록에서 확인하세요."; },
      blockedNone: function (date) { return "반입차단 목록(" + date + " 확인)에서 이 라벨과 같은 이름을 찾지 못했습니다. 표기가 다르면 놓칠 수 있어, 통관이 된다는 뜻은 아닙니다."; },
      blockedFail: "반입차단 목록을 불러오지 못해 대조하지 못했습니다. 공식 목록에서 직접 확인하세요.",
      blockedItem: function (b) { return b.ko + (b.en && b.en !== b.ko && b.en !== "-" ? " (" + b.en + ")" : "") + " · " + b.date + " 지정"; },
      official: "식약처 공식 목록",
      linkText: function (it) { return D.shortName(it); }
    },
    en: {
      failed: "Could not load data from the NIH server right now. Please try again in a moment.",
      none: "No labels found. Try a different product or brand name.",
      found: function (n) { return n + " label" + (n === 1 ? "" : "s") + " (by relevance). Select a product to see its label facts."; },
      entered: " · entered ", offBadge: "Marked off market in DSLD",
      offNote: "DSLD marks this label as off market in the US. The product sold today may differ.",
      serving: "Serving size", thName: "Label ingredient", thAmount: "Per serving", thDv: "%DV (US)", noAmount: "not stated", noRows: "This label has no ingredient table data.",
      other: "Other ingredients", note: "%DV follows US rules and differs from Korean reference values. Links to the Korean ingredient dictionary are matched by name only; the form and amount basis may differ.",
      compat: "Check these together (Korean)", source: "View the original label on DSLD", short: "Enter at least two characters.", searching: "Searching NIH DSLD…", loading: "Loading the label…",
      codeNone: "No label with this barcode number was found. DSLD covers US labels only. Try the product name as well.",
      codeFound: "Found the label with the same barcode number.",
      blockedTitle: "Same name found on Korea's import-blocked list",
      blockedNote: function (date) { return "Matched by name only against the MFDS list (checked " + date + "). It may not apply depending on the plant part or form. Check the official list before you order."; },
      blockedNone: function (date) { return "No ingredient on this label has the same name as an entry on Korea's import-blocked list (checked " + date + "). Different spellings can be missed, so this does not mean the product will clear customs."; },
      blockedFail: "The import-blocked list could not be loaded, so nothing was checked. Please use the official list.",
      blockedItem: function (b) { return (b.en && b.en !== "-" ? b.en : b.ko) + " · listed " + b.date; },
      official: "Official MFDS list (Korean)",
      linkText: function () { return "Korean page"; }
    }
  };
  document.addEventListener("DOMContentLoaded", function () {
    var form = document.getElementById("dsld-form"), input = document.getElementById("dsld-q");
    var list = document.getElementById("dsld-results"), detail = document.getElementById("dsld-detail"), status = document.getElementById("dsld-status");
    if (!form || !L) return;
    var lang = document.documentElement.lang === "en" ? "en" : "ko", T = TEXT[lang];
    var mapP = null, blockedP = null, byId = {}, busy = false, blocked = { items: [], date: "" };   // date 가 비면 목록을 못 받은 것
    function getBlocked() {
      if (!blockedP) blockedP = D.blocked().then(function (d) { blocked = { items: (d && d.items) || [], date: String((d && d._meta && d._meta.updatedAt) || "").slice(0, 10) }; }).catch(function () { blockedP = null; });
      return blockedP;
    }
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
    function failed() { say(T.failed, true); }

    function renderList(hits) {
      detail.innerHTML = "";
      if (!hits.length) { list.innerHTML = ""; say(T.none); return; }
      say(T.found(hits.length));
      list.innerHTML = hits.map(function (h) {
        return '<button type="button" data-dsld-id="' + esc(h.id) + '" class="w-full rounded-xl border border-ink-100 bg-white p-4 text-left hover:border-brand-300">' +
          '<span class="block font-bold text-ink-900">' + esc(h.name) + '</span>' +
          '<span class="mt-0.5 block text-xs text-ink-500">' + esc(h.brand) + (h.form ? " · " + esc(h.form) : "") + (h.date ? T.entered + esc(h.date) : "") + '</span>' +
          (h.offMarket ? '<span class="mt-2 inline-block rounded-full bg-amber-50 px-2 py-0.5 text-xs font-semibold text-amber-800">' + T.offBadge + '</span>' : "") + '</button>';
      }).join("");
    }
    function rowHtml(r, depth) {
      var it = r.id && byId[r.id];
      return '<tr class="border-t border-ink-100"><td class="py-2 pr-3 text-ink-900' + (depth ? " pl-4 text-ink-600" : " font-semibold") + '">' + esc(r.name) +
        (it ? ' <a class="ml-1 whitespace-nowrap text-xs font-bold text-brand-700 underline" href="' + D.ingredientUrl(it.id) + '"' + (lang === "en" ? ' hreflang="ko"' : "") + '>' + esc(T.linkText(it)) + '</a>' : "") +
        '</td><td class="whitespace-nowrap py-2 pr-3 text-right text-ink-800">' + (r.amount ? esc(r.amount) : '<span class="text-ink-400">' + T.noAmount + '</span>') + '</td><td class="whitespace-nowrap py-2 text-right text-ink-500">' + esc(r.dv) + '</td></tr>' +
        r.sub.map(function (s) { return rowHtml(s, depth + 1); }).join("");
    }
    function blockedHtml(hits) {
      var link = ' <a class="font-semibold underline" href="https://allbaro.mfds.go.kr/blocked-ingredients" target="_blank" rel="noopener">' + T.official + '</a>';
      if (!blocked.date) return '<p class="mt-4 text-xs leading-relaxed text-ink-500">' + T.blockedFail + link + '</p>';
      if (!hits.length) return '<p class="mt-4 text-xs leading-relaxed text-ink-500">' + T.blockedNone(blocked.date) + link + '</p>';
      return '<div class="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900" data-blocked-hits><p class="text-sm font-bold">' + T.blockedTitle + '</p><ul class="mt-2 space-y-1 text-sm">' +
        hits.map(function (h) { return '<li><strong>' + esc(h.label) + '</strong> → ' + esc(T.blockedItem(h.item)) + '</li>'; }).join("") +
        '</ul><p class="mt-2 text-xs leading-relaxed">' + T.blockedNote(blocked.date) + link + '</p></div>';
    }
    function renderLabel(lb) {
      var linked = lb.ids.filter(function (id) { return byId[id]; });
      detail.innerHTML = '<div class="rounded-2xl border border-ink-100 bg-white p-5">' +
        '<h2 class="text-lg font-extrabold text-ink-900">' + esc(lb.name) + '</h2>' +
        '<p class="mt-1 text-xs text-ink-500">' + esc(lb.brand) + (lb.form ? " · " + esc(lb.form) : "") + (lb.upc ? " · UPC " + esc(lb.upc) : "") + '</p>' +
        (lb.offMarket ? '<p class="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">' + T.offNote + '</p>' : "") +
        blockedHtml(lb.blocked) +
        (lb.serving ? '<p class="mt-3 text-sm text-ink-700"><strong>' + T.serving + '</strong> ' + esc(lb.serving) + '</p>' : "") +
        (lb.rows.length ? '<div class="mt-3 overflow-x-auto"><table class="w-full text-sm"><thead><tr class="text-left text-xs text-ink-500"><th class="py-2 pr-3 font-semibold">' + T.thName + '</th><th class="whitespace-nowrap py-2 pr-3 text-right font-semibold">' + T.thAmount + '</th><th class="whitespace-nowrap py-2 text-right font-semibold">' + T.thDv + '</th></tr></thead><tbody>' + lb.rows.map(function (r) { return rowHtml(r, 0); }).join("") + '</tbody></table></div>' : '<p class="mt-3 text-sm text-ink-500">' + T.noRows + '</p>') +
        (lb.other.length ? '<p class="mt-3 text-xs leading-relaxed text-ink-500"><strong class="text-ink-700">' + T.other + '</strong> ' + esc(lb.other.join(", ")) + '</p>' : "") +
        '<p class="mt-3 text-xs leading-relaxed text-ink-500">' + T.note + '</p>' +
        '<div class="mt-4 flex flex-wrap gap-2">' +
        (linked.length >= 2 ? '<a class="btn-primary" href="' + D.compatUrl(linked) + '"><i data-lucide="scale"></i>' + T.compat + '</a>' : "") +
        '<a class="btn-outline" href="' + esc(lb.url) + '" target="_blank" rel="noopener"><i data-lucide="external-link"></i>' + T.source + '</a></div></div>';
      D.icons(detail);
      detail.scrollIntoView({ block: "start", behavior: "smooth" });
    }
    /* 바코드 번호 검색: 검색 결과 앞의 몇 건만 라벨을 받아 라벨의 UPC 가 입력한 번호와 같은 것을 연다(번호가 다른 라벨을 같은 제품처럼 보여 주지 않는다) */
    function byBarcode(code) {
      return Promise.all([getJson(L.searchUrl(code, 3)), getMap(), getBlocked()]).then(function (r) {
        var hits = ((r[0] && r[0].hits) || []).map(function (h) { return L.parseHit(h, lang); }), map = r[1];
        function next(i) {
          if (i >= hits.length) { say(T.codeNone); return null; }
          return getJson(L.labelApiUrl(hits[i].id)).then(function (d) {
            var lb = L.parseLabel(d, map, lang, blocked.items);
            if (!L.sameBarcode(lb.upc, code)) return next(i + 1);
            say(T.codeFound); renderLabel(lb); return null;
          });
        }
        return next(0);
      });
    }

    /* 반입차단 목록에서 직접 찾기 (한국어 화면만) — 목록은 입력란을 처음 누를 때 받는다. 검색어는 기기 안에서만 쓴다 */
    var bq = document.getElementById("blocked-q"), bres = document.getElementById("blocked-results");
    if (bq && bres) {
      var showBlocked = function () {
        var q = bq.value.trim();
        if (q.length < 2) { bres.innerHTML = ""; return; }
        getBlocked().then(function () {
          if (bq.value.trim() !== q) return;
          if (!blocked.date) { bres.innerHTML = '<p>' + T.blockedFail + '</p>'; return; }
          var hits = L.searchBlocked(blocked.items, q);
          bres.innerHTML = hits.length
            ? '<ul class="help-list plain">' + hits.slice(0, 20).map(function (b) { return '<li><b>' + esc(b.ko) + '</b>' + (b.en && b.en !== b.ko && b.en !== "-" ? " " + esc(b.en) : "") + (b.etc ? '<br><span class="text-xs text-ink-500">다른 이름: ' + esc(b.etc) + '</span>' : "") + ' <span class="text-xs text-ink-500">' + esc(b.date) + ' 지정</span></li>'; }).join("") + '</ul>' + (hits.length > 20 ? '<p class="text-xs">' + hits.length + '건 가운데 20건만 보여 드립니다. 이름을 더 입력해 보세요.</p>' : "")
            : '<p>목록(' + esc(blocked.date) + ' 확인)에서 찾지 못했습니다. 다른 표기로도 찾아보세요. 목록에 없다고 통관이 되거나 안전하다는 뜻은 아닙니다.</p>';
        });
      };
      bq.addEventListener("focus", getBlocked);
      bq.addEventListener("input", showBlocked);
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var q = input.value.trim();
      if (busy) return;
      if (q.length < 2) { say(T.short); return; }
      busy = true; say(T.searching); list.innerHTML = ""; detail.innerHTML = "";
      var code = L.barcode(q);
      if (code) { byBarcode(code).catch(failed).then(function () { busy = false; }); return; }
      getJson(L.searchUrl(q, 20)).then(function (d) { renderList(((d && d.hits) || []).map(function (h) { return L.parseHit(h, lang); })); }).catch(failed).then(function () { busy = false; });
    });
    list.addEventListener("click", function (e) {
      var b = e.target.closest("[data-dsld-id]"); if (!b || busy) return;
      busy = true; detail.innerHTML = '<p class="text-sm text-ink-500">' + T.loading + '</p>';
      Promise.all([getJson(L.labelApiUrl(b.getAttribute("data-dsld-id"))), getMap(), getBlocked()]).then(function (r) { renderLabel(L.parseLabel(r[0], r[1], lang, blocked.items)); })
        .catch(function () { detail.innerHTML = ""; failed(); }).then(function () { busy = false; });
    });
  });
})();
