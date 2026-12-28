/* 회수·판매중지 목록(recalls.html, 빌드 생성) — 제품명·업체명 검색으로 카드를 거른다. 검색어는 기기 안에서만 쓰고 주소·분석에 남기지 않는다.
   카드의 data-search(공백·구분자를 뺀 소문자)는 build_site.py 의 recall_norm 과 같은 규칙이다. */
(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    var input = document.getElementById("recall-filter");
    if (!input) return;
    var cards = Array.prototype.slice.call(document.querySelectorAll("[data-recall]"));
    var empty = document.getElementById("recall-empty"), count = document.getElementById("recall-count");
    function norm(s) { return String(s || "").normalize("NFC").toLowerCase().replace(/[\s·\-()（）.,/&]+/g, ""); }
    input.addEventListener("input", function () {
      var q = norm(input.value), n = 0;
      cards.forEach(function (c) {
        var ok = !q || (c.getAttribute("data-search") || "").indexOf(q) >= 0;
        c.classList.toggle("hidden", !ok);
        if (ok) n++;
      });
      if (empty) empty.classList.toggle("hidden", n > 0);
      if (count) count.textContent = String(n);
    });
  });
})();
