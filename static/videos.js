// Videos：点击卡片 → 把缩略图换成 YouTube 嵌入播放器（youtube-nocookie，不重载页面）
(function () {
  function play(card) {
    if (card.dataset.playing) return;
    var id = card.getAttribute('data-video');
    if (!id) return;
    var thumb = card.querySelector('.vthumb');
    if (!thumb) return;
    card.dataset.playing = '1';
    var iframe = document.createElement('iframe');
    iframe.src = 'https://www.youtube-nocookie.com/embed/' + encodeURIComponent(id) + '?autoplay=1&rel=0';
    iframe.className = 'vframe';
    iframe.setAttribute('title', card.getAttribute('data-title') || 'YouTube video');
    iframe.setAttribute('allow', 'accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share');
    iframe.setAttribute('allowfullscreen', '');
    iframe.setAttribute('frameborder', '0');
    thumb.innerHTML = '';
    thumb.appendChild(iframe);
  }

  Array.prototype.forEach.call(document.querySelectorAll('.vcard'), function (card) {
    card.addEventListener('click', function (e) {
      // 新标签打开（Ctrl/⌘/中键）照常走原链接；普通点击才就地播放
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      play(card);
    });
  });
})();
