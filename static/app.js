// 붐빔예보 화면 동작. 내용은 HTML에 이미 있고(검색엔진·느린 기기용), 여기서는 다시 고르기·지도·캘린더·공유만 한다.
(function () {
  var LV = ['여유', '보통', '약간 붐빔', '붐빔'];
  var COLOR = { '여유': '#2f855a', '보통': '#c49600', '약간 붐빔': '#dc681c', '붐빔': '#c43028' };
  var CLS = { '여유': 'l0', '보통': 'l1', '약간 붐빔': 'l2', '붐빔': 'l3' };

  function loadFav() { try { return JSON.parse(localStorage.getItem('bumbim:fav') || '{}'); } catch (e) { return {}; } }
  function saveFav(f) { try { localStorage.setItem('bumbim:fav', JSON.stringify(f)); } catch (e) {} }
  function chip(lv) { return '<span class="chip ' + (CLS[lv] || 'lx') + '">' + (lv || '정보 없음') + '</span>'; }

  // 캘린더 파일(.ics). events: [{name, t:"YYYY-MM-DD HH:MM", min}] — 출발 30분 전 알림을 넣는다
  function downloadIcs(filename, events) {
    var stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z';
    var lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//bumbim//KO'];
    events.forEach(function (ev, i) {
      var s = ev.t.replace(/[-: ]/g, '').slice(0, 12) + '00';
      var end = new Date(Date.UTC(+ev.t.slice(0, 4), +ev.t.slice(5, 7) - 1, +ev.t.slice(8, 10), +ev.t.slice(11, 13), +ev.t.slice(14, 16) + (ev.min || 90)));
      var e2 = end.toISOString().slice(0, 16).replace(/[-:]/g, '') + '00'; // KST 숫자를 그대로 UTC 칸에 넣어 계산했으므로 같은 숫자
      lines.push('BEGIN:VEVENT', 'UID:bumbim-' + s + '-' + i + '@wevva.github.io', 'DTSTAMP:' + stamp,
        'DTSTART;TZID=Asia/Seoul:' + s, 'DTEND;TZID=Asia/Seoul:' + e2,
        'SUMMARY:' + ev.name + ' (붐빔예보)', 'DESCRIPTION:' + location.href,
        'BEGIN:VALARM', 'TRIGGER:-PT30M', 'ACTION:DISPLAY', 'DESCRIPTION:' + ev.name + ' 출발 30분 전', 'END:VALARM', 'END:VEVENT');
    });
    lines.push('END:VCALENDAR');
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([lines.join('\r\n')], { type: 'text/calendar' }));
    a.download = filename; a.click();
  }

  function bindShare() {
    var share = document.getElementById('share');
    if (share) share.addEventListener('click', function () {
      function old() {   // clipboard 가 없는 앱 안 브라우저
        var a = document.createElement('textarea'), ok = false; a.value = location.href; a.style.cssText = 'position:fixed;top:0;opacity:0;font-size:16px'; document.body.appendChild(a); a.select();
        try { ok = document.execCommand('copy'); } catch (e) { ok = false; } a.remove(); share.textContent = ok ? '주소를 복사했어요' : '복사하지 못했어요';
      }
      function copy() { try { navigator.clipboard.writeText(location.href).then(function () { share.textContent = '주소를 복사했어요'; }, old); } catch (e) { old(); } }
      if (!navigator.share) { copy(); return; }
      try { navigator.share({ title: document.title, url: location.href }).catch(function (e) { if (!e || e.name !== 'AbortError') copy(); }); } catch (e) { copy(); }
    });
  }

  // ── 첫 화면: 서울 46곳 목록·지도
  var B = window.BUMBIM;
  if (B) {
    var state = { h: 0, k: '', s: 'ai' };
    var byCd = {};
    B.rows.forEach(function (r) { byCd[r.cd] = r; });
    var whenBox = document.getElementById('when');
    var hours = (B.rows.find(function (r) { return r.fc.length; }) || { fc: [] }).fc.slice(0, 12);
    hours.slice(0, 6).forEach(function (f, i) {
      var b = document.createElement('button');
      b.type = 'button'; b.dataset.h = String(i + 1); b.setAttribute('aria-pressed', 'false'); b.textContent = f[0];
      whenBox.appendChild(b);
    });
    function levelAt(r) {
      if (state.h === 0) return r.level;
      var f = r.fc[state.h - 1];
      return f ? f[1] : null;
    }
    var markers = {}, lastSig = '';
    function render() {
      var sig = state.h + '|' + state.k + '|' + state.s;
      if (sig === lastSig) return; // 바뀐 게 없으면 다시 그리지 않는다
      lastSig = sig;
      var list = document.getElementById('list');
      var items = Array.prototype.slice.call(list.children);
      items.forEach(function (li) {
        var r = byCd[li.dataset.cd], lv = levelAt(r);
        li.hidden = !!state.k && r.kind !== state.k;
        li.querySelector('.cr').innerHTML = chip(lv) + (state.h ? ' <small class="muted">' + hours[state.h - 1][0] + ' 예보</small>' : '');
        if (markers[r.cd]) markers[r.cd].setStyle({ fillColor: COLOR[lv] || '#8a857c' }).setTooltipContent(r.name + ' · AI ' + r.n + '/6 · ' + (lv || '정보 없음'));
      });
      items.sort(function (a, b) {
        var ra = byCd[a.dataset.cd], rb = byCd[b.dataset.cd];
        if (state.s === 'quiet') {
          var d = (LV.indexOf(levelAt(ra)) + 9) % 9 - (LV.indexOf(levelAt(rb)) + 9) % 9;
          if (d) return d;
        }
        return rb.n - ra.n;
      });
      var frag = document.createDocumentFragment();
      items.forEach(function (li) { frag.appendChild(li); });
      list.appendChild(frag);
      var empty = document.getElementById('empty');
      if (empty) empty.hidden = items.some(function (li) { return !li.hidden; });
    }
    function press(box, b) {
      Array.prototype.forEach.call(box.querySelectorAll('button'), function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
    }
    function seg(id, key, attr) {
      document.getElementById(id).addEventListener('click', function (ev) {
        var b = ev.target.closest('button'); if (!b) return;
        press(this, b);
        state[key] = key === 'h' ? Number(b.dataset[attr]) : b.dataset[attr];
        render();
      });
    }
    seg('when', 'h', 'h'); seg('kind', 'k', 'k'); seg('sort', 's', 's');
    render();

    // 지도: 화면에 보일 때만 Leaflet을 불러온다(첫 화면을 빠르게)
    function loadMap() {
      var css = document.createElement('link'); css.rel = 'stylesheet'; css.href = 'https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css';
      document.head.appendChild(css);
      var js = document.createElement('script'); js.src = 'https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js';
      js.onload = function () {
        var map = L.map('map', { scrollWheelZoom: false }).setView([37.548, 126.99], 12);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 17, attribution: '&copy; OpenStreetMap contributors' }).addTo(map);
        B.rows.forEach(function (r) {
          var m = L.circleMarker([r.lat, r.lng], { radius: 5 + r.n * 1.6, weight: 2, color: '#161616', fillOpacity: 0.9 });
          m.bindTooltip(r.name + ' · AI ' + r.n + '/6');
          m.on('click', function () { location.href = B.site + '/p/' + r.cd + '/'; });
          m.addTo(map); markers[r.cd] = m;
        });
        lastSig = ''; render();
      };
      js.onerror = function () { document.getElementById('map').textContent = '지도를 불러오지 못했습니다. 아래 목록은 그대로 쓸 수 있습니다.'; };
      document.body.appendChild(js);
    }
    var mapEl = document.getElementById('map');
    if ('IntersectionObserver' in window) {
      var io = new IntersectionObserver(function (es) { if (es[0].isIntersecting) { io.disconnect(); loadMap(); } }, { rootMargin: '300px' });
      io.observe(mapEl);
    } else { loadMap(); }

    // 12시간 재생: 지도와 목록의 색이 한 시간씩 넘어간다
    var play = document.getElementById('play');
    if (play) {
      if (!hours.length) { play.hidden = true; }
      play.addEventListener('click', function () {
        var i = 0, box = document.getElementById('when');
        play.disabled = true;
        var tick = setInterval(function () {
          i += 1;
          if (i > Math.min(6, hours.length)) { clearInterval(tick); play.disabled = false; state.h = 0; press(box, box.querySelector('[data-h="0"]')); render(); return; }
          state.h = i; press(box, box.querySelector('[data-h="' + i + '"]')); render();
        }, 900);
      });
    }

    // 내 장소: 저장한 곳의 지난번 혼잡도와 가장 최근 값을 견줌(이 기기 브라우저에만 저장)
    var fav = loadFav(), cds = Object.keys(fav);
    if (cds.length) {
      var ul = document.getElementById('mine-list');
      cds.forEach(function (cd) {
        var r = byCd[cd]; if (!r) return;
        var before = fav[cd].level, now = r.level;
        var chg = before && now && before !== now ? '지난번 ' + before + ' → ' + B.at + ' ' + now : (before ? '지난번과 같음' : '');
        var li = document.createElement('li');
        li.innerHTML = '<a href="' + B.site + '/p/' + cd + '/">' + r.name + '</a> ' + chip(now) + '<span class="chg">' + chg + '</span>';
        ul.appendChild(li);
        fav[cd].level = now; fav[cd].at = B.crowdTime;
      });
      saveFav(fav);
      document.getElementById('mine').hidden = false;
    }
  }

  // ── 질문 페이지: 코스 전체를 캘린더에
  var cbtn = document.getElementById('course-ics');
  if (cbtn) cbtn.addEventListener('click', function () {
    var c = JSON.parse(cbtn.dataset.course);
    downloadIcs('붐빔예보 코스.ics', c.stops.map(function (s) { return { name: s.name, t: s.t, min: 90 }; }));
  });

  // ── 장소 페이지: 캘린더·저장
  var place = document.querySelector('main.place');
  if (place) {
    var ics = document.getElementById('ics');
    if (ics) ics.addEventListener('click', function () {
      var sel = document.getElementById('go-time');
      if (!sel || !sel.value) { ics.textContent = '예보 시각이 아직 없어요'; ics.disabled = true; return; }
      downloadIcs(place.dataset.name + '.ics', [{ name: place.dataset.name, t: sel.value, min: 120 }]);
    });
    var save = document.getElementById('save');
    if (save) {
      var paint = function () {
        var on = !!loadFav()[place.dataset.cd];
        save.setAttribute('aria-pressed', on ? 'true' : 'false');
        save.textContent = on ? '내 장소에서 빼기' : '내 장소에 저장';
      };
      paint();
      save.addEventListener('click', function () {
        var f = loadFav();
        if (f[place.dataset.cd]) delete f[place.dataset.cd];
        else f[place.dataset.cd] = { level: place.dataset.level || null, at: new Date().toISOString() };
        saveFav(f); paint();
      });
    }
  }
  bindShare();
})();
