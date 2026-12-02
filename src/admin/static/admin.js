/* User popup: hovering or focusing any user id (.sk-uid) shows the user's key information.
   The card is fetched once per id from /admin/users/card/<id>/ and cached. */
(function () {
  'use strict';
  var cache = {};
  var pop = null;
  var anchor = null;
  var showTimer = null;
  var hideTimer = null;
  var meta = document.querySelector('meta[name="sk-user-card"]');
  var cardUrl = meta && meta.getAttribute('content'); // ends with /0/

  function popup() {
    if (!pop) {
      pop = document.createElement('div');
      pop.className = 'sk-popup';
      pop.setAttribute('role', 'tooltip');
      pop.id = 'sk-user-popup';
      pop.addEventListener('mouseenter', function () { clearTimeout(hideTimer); });
      pop.addEventListener('mouseleave', scheduleHide);
      document.body.appendChild(pop);
    }
    return pop;
  }

  function place() {
    if (!pop || !anchor) return;
    var r = anchor.getBoundingClientRect();
    var w = pop.offsetWidth;
    var h = pop.offsetHeight;
    var left = Math.min(Math.max(8, r.left), window.innerWidth - w - 8);
    var top = r.bottom + 6;
    if (top + h > window.innerHeight - 8 && r.top - h - 6 > 8) top = r.top - h - 6;
    pop.style.left = (left + window.scrollX) + 'px';
    pop.style.top = (top + window.scrollY) + 'px';
  }

  function render(html) {
    var p = popup();
    p.innerHTML = html;
    p.classList.add('sk-popup-open');
    place();
  }

  function show(el) {
    var id = el.getAttribute('data-uid');
    if (!id || !cardUrl) return;
    anchor = el;
    el.setAttribute('aria-describedby', 'sk-user-popup');
    if (cache[id]) { render(cache[id]); return; }
    render('<div class="sk-popup-loading"><span class="fa fa-spinner fa-spin"></span></div>');
    fetch(cardUrl.replace(/\/0\/$/, '/' + encodeURIComponent(id) + '/'), {credentials: 'same-origin'})
      .then(function (response) {
        if (response.redirected) throw new Error('logged out');
        return response.text();
      })
      .then(function (html) {
        cache[id] = html;
        if (anchor === el) render(html);
      })
      .catch(function () {
        if (anchor === el) render('<div class="text-muted">…</div>');
      });
  }

  function hide() {
    if (pop) pop.classList.remove('sk-popup-open');
    if (anchor) anchor.removeAttribute('aria-describedby');
    anchor = null;
  }

  function scheduleHide() {
    clearTimeout(showTimer);
    clearTimeout(hideTimer);
    hideTimer = setTimeout(hide, 200);
  }

  function uidOf(target) {
    return target && target.closest ? target.closest('.sk-uid') : null;
  }

  document.addEventListener('mouseover', function (event) {
    var el = uidOf(event.target);
    if (!el) return;
    clearTimeout(hideTimer);
    if (el === anchor) return;
    clearTimeout(showTimer);
    showTimer = setTimeout(function () { show(el); }, 150);
  });
  document.addEventListener('mouseout', function (event) {
    var el = uidOf(event.target);
    if (el && !el.contains(event.relatedTarget)) scheduleHide();
  });
  document.addEventListener('focusin', function (event) {
    var el = uidOf(event.target);
    if (el) show(el);
  });
  document.addEventListener('focusout', function (event) {
    if (uidOf(event.target)) scheduleHide();
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') hide();
  });
  window.addEventListener('scroll', place, {passive: true});
  window.addEventListener('resize', place);
})();
