// Markets 顶部行情条：每 60 秒从 /api/quotes 拉一次，就地更新，不刷新整页。
(function () {
  var ticker = document.querySelector('.ticker');
  if (!ticker) return;
  var meta = document.querySelector('.ticker-meta');

  function dir(pct) {
    var v = parseFloat(String(pct).replace('%', '').replace(',', ''));
    if (isNaN(v)) return { cls: 'flat', arrow: '·' };
    if (v > 0) return { cls: 'up', arrow: '▲' };
    if (v < 0) return { cls: 'down', arrow: '▼' };
    return { cls: 'flat', arrow: '·' };
  }

  function apply(data) {
    if (!data || !data.ok || !data.quotes) return;
    data.quotes.forEach(function (q) {
      var el = ticker.querySelector('.ticker__item[data-symbol="' + String(q.symbol).replace(/"/g, '\\"') + '"]');
      if (!el) return;
      var last = el.querySelector('.ticker__last');
      var pct = el.querySelector('.ticker__pct');
      if (last) last.textContent = q.last;
      var d = dir(q.pct);
      if (pct) pct.textContent = d.arrow + ' ' + q.pct;
      el.classList.remove('up', 'down', 'flat');
      el.classList.add(d.cls);
    });
    if (meta) {
      var t = new Date(data.asOf);
      meta.textContent = 'Quotes via CNBC · ' + t.toLocaleString('en-US', {
        month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
      }) + ' · auto-refresh 60s';
    }
  }

  function load() {
    fetch('/api/quotes', { cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(apply)
      .catch(function () { /* 失败就保留旧数据 */ });
  }

  setInterval(load, 60000);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
})();
