// 붐빔예보 화면 동작: 시간·종류·순서 고르기, 지도, 캘린더·공유. 내용은 HTML에 이미 있고 여기서는 다시 고르기만 한다.
(function () {
  var LV = ['여유', '보통', '약간 붐빔', '붐빔'];
  var COLOR = { '여유': '#2f855a', '보통': '#c49600', '약간 붐빔': '#dc681c', '붐빔': '#c43028' };
  var CLS = { '여유': 'l0', '보통': 'l1', '약간 붐빔': 'l2', '붐빔': 'l3' };

  // ── 목록 페이지
  var B = window.BUMBIM;
  if (B) {
    var state = { h: 0, k: '', s: 'ai' };
    var byCd = {};
    B.rows.forEach(function (r) { byCd[r.cd] = r; });
    var whenBox = document.getElementById('when');
    var hours = (B.rows.find(function (r) { return r.fc.length; }) || { fc: [] }).fc.slice(0, 6);
    hours.forEach(function (f, i) {
      var b = document.createElement('button');
      b.type = 'button'; b.dataset.h = String(i + 1); b.setAttribute('aria-pressed', 'false'); b.textContent = f[0];
      whenBox.appendChild(b);
    });
    function levelAt(r) {
      if (state.h === 0) return r.level;
      var f = r.fc[state.h - 1];
      return f ? f[1] : null;
    }
    var map = null, markers = {};
    if (window.L) {
      map = L.map('map', { scrollWheelZoom: false }).setView([37.548, 126.99], 12);
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 17, attribution: '&copy; OpenStreetMap contributors'
      }).addTo(map);
      B.rows.forEach(function (r) {
        var m = L.circleMarker([r.lat, r.lng], { radius: 5 + r.n * 1.6, weight: 2, color: '#161616', fillOpacity: 0.9 });
        m.bindTooltip(r.name + ' · AI ' + r.n + '/6');
        m.on('click', function () { location.href = B.site + '/p/' + r.cd + '/'; });
        m.addTo(map); markers[r.cd] = m;
      });
    }
    function render() {
      var list = document.getElementById('list');
      var items = Array.prototype.slice.call(list.children);
      items.forEach(function (li) {
        var r = byCd[li.dataset.cd], lv = levelAt(r);
        li.hidden = !!state.k && r.kind !== state.k;
        var cr = li.querySelector('.cr');
        cr.innerHTML = '<span class="chip ' + (CLS[lv] || 'lx') + '">' + (lv || '정보 없음') + '</span>' +
          (state.h ? ' <small class="muted">' + hours[state.h - 1][0] + ' 예보</small>' : '');
        if (markers[r.cd]) markers[r.cd].setStyle({ fillColor: COLOR[lv] || '#8a857c' }).setTooltipContent(r.name + ' · AI ' + r.n + '/6 · ' + (lv || '정보 없음'));
      });
      items.sort(function (a, b) {
        var ra = byCd[a.dataset.cd], rb = byCd[b.dataset.cd];
        if (state.s === 'quiet') {
          var d = LV.indexOf(levelAt(ra)) - LV.indexOf(levelAt(rb));
          if (d) return d;
        }
        return rb.n - ra.n;
      });
      items.forEach(function (li) { list.appendChild(li); });
    }
    function seg(id, key, attr) {
      document.getElementById(id).addEventListener('click', function (ev) {
        var b = ev.target.closest('button'); if (!b) return;
        Array.prototype.forEach.call(this.querySelectorAll('button'), function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
        state[key] = key === 'h' ? Number(b.dataset[attr]) : b.dataset[attr];
        render();
      });
    }
    seg('when', 'h', 'h'); seg('kind', 'k', 'k'); seg('sort', 's', 's');
    render();

    // 내 장소: 저장한 곳의 지난번 혼잡도와 지금을 견줌(이 기기 브라우저에만 저장)
    var fav = loadFav(), cds = Object.keys(fav);
    if (cds.length) {
      var ul = document.getElementById('mine-list');
      cds.forEach(function (cd) {
        var r = byCd[cd]; if (!r) return;
        var before = fav[cd].level, now = r.level;
        var chg = before && now && before !== now ? '지난번 ' + before + ' → 지금 ' + now : (before ? '지난번과 같음' : '');
        var li = document.createElement('li');
        li.innerHTML = '<a href="' + B.site + '/p/' + cd + '/">' + r.name + '</a> <span class="chip ' + (CLS[now] || 'lx') + '">' + (now || '정보 없음') + '</span><span class="chg">' + chg + '</span>';
        ul.appendChild(li);
        fav[cd].level = now; fav[cd].at = B.crowdTime;
      });
      saveFav(fav);
      document.getElementById('mine').hidden = false;
    }
  }

  function loadFav() { try { return JSON.parse(localStorage.getItem('bumbim:fav') || '{}'); } catch (e) { return {}; } }
  function saveFav(f) { try { localStorage.setItem('bumbim:fav', JSON.stringify(f)); } catch (e) {} }

  // ── 장소 페이지: 캘린더(.ics)와 공유
  var place = document.querySelector('main.place');
  if (place) {
    var name = place.dataset.name;
    var ics = document.getElementById('ics');
    if (ics) ics.addEventListener('click', function () {
      var sel = document.getElementById('go-time');
      var t = sel && sel.value ? sel.value : null; // "YYYY-MM-DD HH:MM" (KST)
      if (!t) { ics.textContent = '예보 시각이 아직 없어요'; ics.disabled = true; return; }
      var s = t.replace(/[-: ]/g, '').slice(0, 12) + '00';
      var endH = String(Math.min(23, Number(t.slice(11, 13)) + 2)).padStart(2, '0');
      var en = t.slice(0, 10).replace(/-/g, '') + endH + t.slice(14, 16) + '00';
      var body = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//bumbim//KO', 'BEGIN:VEVENT',
        'UID:' + place.dataset.cd + '-' + s + '@bumbim', 'DTSTAMP:' + new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z',
        'DTSTART;TZID=Asia/Seoul:' + s, 'DTEND;TZID=Asia/Seoul:' + en,
        'SUMMARY:' + name + ' 가기', 'DESCRIPTION:붐빔예보 ' + location.href, 'END:VEVENT', 'END:VCALENDAR'].join('\r\n');
      var a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([body], { type: 'text/calendar' }));
      a.download = name + '.ics'; a.click();
    });
    var save = document.getElementById('save');
    if (save) {
      var f0 = loadFav();
      function paint() {
        var on = !!loadFav()[place.dataset.cd];
        save.setAttribute('aria-pressed', on ? 'true' : 'false');
        save.textContent = on ? '내 장소에서 빼기' : '내 장소에 저장';
      }
      paint();
      save.addEventListener('click', function () {
        var f = loadFav();
        if (f[place.dataset.cd]) delete f[place.dataset.cd];
        else f[place.dataset.cd] = { level: place.dataset.level || null, at: new Date().toISOString() };
        saveFav(f); paint();
      });
    }
    var share = document.getElementById('share');
    if (share) share.addEventListener('click', function () {
      var text = document.title;
      if (navigator.share) { navigator.share({ title: text, url: location.href }).catch(function () {}); return; }
      navigator.clipboard.writeText(location.href).then(function () { share.textContent = '주소를 복사했어요'; });
    });
  }
})();
