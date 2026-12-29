/* 쇼핑 페이지(shop.html) — 항목별 많이 찾는 상품의 쇼핑몰 선택 버튼. 제휴 링크는 data-link-* 에 든 링크프라이스 변환 주소만 쓴다 */
(function () {
  "use strict";
  var MALLS = ["coupang", "11st", "gmarket"];
  function noPhoto(img) { img.parentNode.classList.add("is-empty"); img.parentNode.textContent = "사진 없음"; }
  document.addEventListener("DOMContentLoaded", function () {
    var A = window.Affiliate, esc = window.Data && window.Data.esc;
    document.querySelectorAll(".shop-shot img").forEach(function (img) {
      if (img.complete && img.currentSrc && !img.naturalWidth) noPhoto(img);
      else img.addEventListener("error", function () { noPhoto(img); });
    });
    if (!A || !esc || (window.AppBridge && window.AppBridge.hideShopping())) return;
    document.querySelectorAll(".shop-malls[data-query]").forEach(function (el) {
      var q = el.getAttribute("data-query"), product = el.getAttribute("data-product");
      el.innerHTML = A.links(q).filter(function (l) { return MALLS.indexOf(l.key) >= 0; }).map(function (l) {
        var partner = el.getAttribute("data-link-" + l.key);
        var what = l.key === "11st" && partner && product ? product + " 보기" : q + " 검색";
        return '<a style="--mall:' + esc(l.color) + '" data-shop="' + esc(l.key) + '" href="' + esc(partner || l.url) + '" target="_blank" rel="nofollow ' + (partner || l.affiliated ? "sponsored " : "") + 'noopener" aria-label="' + esc(l.label) + "에서 " + esc(what) + '(새 창)">' + esc(l.short) + "</a>";
      }).join("");
    });
  });
})();
