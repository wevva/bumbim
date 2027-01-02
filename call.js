/* 장소가 거는 전화. AI가 추천한 곳이 직접 "저 그날 쉬어요"라고 말한다.
   말할 문장은 home.py call_lines() 와 같은 규칙으로 만들고, 목소리는 기기에 든 한국어 음성(speechSynthesis)을 쓴다. 소리는 서버로 오가지 않는다. */
(function (root) {
  var WD = ['일', '월', '화', '수', '목', '금', '토'];
  function parts(iso) { return iso.split('-').map(Number); }
  function wday(iso) { var p = parts(iso); return WD[new Date(Date.UTC(p[0], p[1] - 1, p[2])).getUTCDay()]; }
  function short(iso) { var p = parts(iso); return p[1] + '월 ' + p[2] + '일(' + wday(iso) + ')'; }
  function spoken(iso) { var p = parts(iso); return p[1] + '월 ' + p[2] + '일 ' + wday(iso) + '요일'; }
  function iam(n) {   // 이에요/예요
    var c = n.charCodeAt(n.length - 1); return n + ((c >= 0xAC00 && c <= 0xD7A3 ? (c - 0xAC00) % 28 : '013678'.indexOf(n.slice(-1)) >= 0) ? '이에요' : '예요');
  }
  function nextOpen(p, i) { if (p.c[i] !== 1) return -1; for (var k = i + 1; k < p.c.length; k++) if (p.c[k] === 0) return k; return -1; }
  function lines(p, days, i, weeks) {
    var c = p.c[i], k = nextOpen(p, i), out = ['여보세요, ' + iam(p.n) + '.'];
    out.push(p.m ? 'AI가 ' + weeks + '주 동안 저를 ' + p.m[1] + '번 추천했어요.' + (p.m[2] === null ? '' : ' 쉬는 요일을 맞게 알려 준 건 ' + p.m[2] + '번이고요.') : '요즘 AI 답에는 제가 안 나와요.');
    out.push(c === 1 ? '그런데 저 ' + spoken(days[i]) + '에는 쉬어요.' : c === null ? '제가 쉬는 날은 아직 확인되지 않았어요. 오기 전에 꼭 알아봐 주세요.' : p.o ? '저는 정해진 휴관일이 없어요.' : spoken(days[i]) + '에는 문 열어요.');
    if (c === 1) out.push(k >= 0 ? spoken(days[k]) + '에 오세요. 기다릴게요.' : '앞으로 30일 안에는 여는 날을 찾지 못했어요.');
    else if (c === 0) out.push('오기 전에 휴관 공지를 한 번만 더 봐 주세요.');
    return out;
  }
  function today() { return new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10); }   // 어느 나라에서 열어도 한국 날짜
  // 붙여 넣은 글·주소의 한글이 자모로 풀려 오거나(맥, 아이폰) 안 보이는 글자가 끼어 있으면 바로잡는다
  function tidy(t) { return t.normalize('NFC').replace(/[\u200b-\u200d\u2060\ufeff\u00ad]/g, ''); }
  // 주소의 # 뒤: 앱이 덧붙인 꼬리표나 두 번 감싼 % 를 견딘다
  function hash(h) {
    var o = {}; for (var k = 0; k < 2 && /%25/.test(h); k++) h = h.replace(/%25/g, '%');
    h.replace(/^#/, '').split('&').forEach(function (x) { var i = x.indexOf('='); if (i < 1) return; try { o[x.slice(0, i)] = tidy(decodeURIComponent(x.slice(i + 1))); } catch (err) { o[x.slice(0, i)] = ''; } });
    var d = /^\d{4}-\d\d-\d\d/.exec(o.d || ''); o.d = d ? d[0] : ''; return o;
  }
  // 캘린더 규격(RFC 5545): 한 줄은 75바이트까지, 넘으면 줄을 바꾸고 빈칸으로 잇는다
  function fold(line) {
    var out = '', n = 0; Array.from(line).forEach(function (ch) { var c = ch.codePointAt(0), b = c < 128 ? 1 : c < 2048 ? 2 : c < 65536 ? 3 : 4; if (n + b > 74) { out += '\r\n '; n = 1; } out += ch; n += b; }); return out;
  }
  function icsText(t) { return t.replace(/\\/g, '\\\\').replace(/([,;])/g, '\\$1').replace(/\n/g, '\\n'); }
  function ics(iso, title, desc, url, stamp, alarm) {
    var p = parts(iso), n = new Date(Date.UTC(p[0], p[1] - 1, p[2] + 1)).toISOString().slice(0, 10).replace(/-/g, '');
    return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//bumbim//KO', 'BEGIN:VEVENT', 'UID:plan-' + iso + '-' + stamp + '@wevva.github.io', 'DTSTAMP:' + stamp,
      'DTSTART;VALUE=DATE:' + iso.replace(/-/g, ''), 'DTEND;VALUE=DATE:' + n, 'SUMMARY:' + icsText(title), 'DESCRIPTION:' + icsText(desc), 'URL:' + url,
      'BEGIN:VALARM', 'TRIGGER:-PT4H', 'ACTION:DISPLAY', 'DESCRIPTION:' + icsText(alarm || '내일 나들이, 휴관 공지를 한 번 더 확인하세요'), 'END:VALARM', 'END:VEVENT', 'END:VCALENDAR'].map(fold).join('\r\n') + '\r\n';
  }
  // 받는 사람은 장소와 날짜만 담긴 주소를 연다. # 뒤의 날짜는 서버로 보내지지 않는다.
  function urlOf(p, iso) { return p.l ? p.l + '#d=' + iso : root.HOME_URL + '#d=' + iso + '&p=' + encodeURIComponent(p.n); }
  var api = { lines: lines, ics: ics, nextOpen: nextOpen, urlOf: urlOf, tidy: tidy, hash: hash, today: today };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }

  var doc = root.document, synth = root.speechSynthesis, turn = 0;
  function el(tag, cls, text) { var n = doc.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
  function link(href, text, cls) { var a = el('a', cls, text); a.href = href; a.rel = 'noopener'; return a; }
  function btn(c, text, cls) { var b = el('button', 'btn' + (cls ? ' ' + cls : ''), text); b.type = 'button'; b.dataset.c = c; return b; }
  function buzz(v) { try { if (root.navigator.vibrate) root.navigator.vibrate(v); } catch (err) { /* 진동이 막힌 기기 */ } }
  // 복사: 안전하지 않은 주소나 앱 안 브라우저에는 clipboard 가 없어 옛 방식으로 한 번 더 해 본다
  function copy(t) {
    function old() {
      var a = el('textarea'), f = doc.activeElement, ok = false; a.value = t; a.readOnly = true; a.style.cssText = 'position:fixed;top:0;opacity:0;font-size:16px'; doc.body.appendChild(a); a.select(); a.setSelectionRange(0, t.length);
      try { ok = doc.execCommand('copy'); } catch (err) { ok = false; } a.remove(); if (f && f.focus) f.focus({ preventScroll: true }); return ok ? Promise.resolve() : Promise.reject(new Error('copy'));
    }
    try { return root.navigator.clipboard.writeText(t).catch(old); } catch (err) { return old(); }
  }
  // 보내기: 사람이 닫은 것(AbortError)은 그대로 두고, 막힌 것이면 복사로 바꾼다
  function send(b, title, text, url, done) {
    var c = function () { return copy(text + '\n' + url).then(function () { b.textContent = done; }, function () { b.textContent = '복사하지 못했습니다'; }); };
    if (!root.navigator.share) { c(); return; }
    try { root.navigator.share({ title: title, text: text, url: url }).catch(function (err) { if (!err || err.name !== 'AbortError') c(); }); } catch (err) { c(); }
  }
  // 카카오톡 같은 앱 안 브라우저는 캘린더 파일을 막는다. 카카오톡이면 기본 브라우저로 넘기고, 나머지는 방법을 알린다.
  var UA = root.navigator.userAgent, KAKAO = /KAKAOTALK/i.test(UA), INAPP = KAKAO || /Instagram|FBAN|FBAV|NAVER\(inapp|Line\/|DaumApps|; wv\)/i.test(UA);
  function outside(url) { root.location.href = 'kakaotalk://web/openExternal?url=' + encodeURIComponent(url); }
  function save(text, name, url) {
    if (KAKAO) { outside(url); return '기본 브라우저에서 다시 눌러 주세요'; }
    var a = el('a'), u = URL.createObjectURL(new Blob([text], { type: 'text/calendar;charset=utf-8' })); a.href = u; a.download = name; doc.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(u); }, 6e4);
    return INAPP ? '안 열리면 메뉴에서 다른 브라우저로 열어 주세요' : '캘린더에 담았습니다';
  }

  // home.py call_html() 과 같은 구조. st = {p, days, i, weeks, week, one(장소 페이지인가)}
  function draw(box, st) {
    stop(); var p = st.p, i = st.i, k = nextOpen(p, i), t = k >= 0 ? k : i, s = el('section', 'call ring'), w = el('p', 'cw'), ol = el('ol', 'said'), a = el('div', 'ca'), n = el('p', 'cn'), h = el(st.one ? 'h1' : 'h2', '', p.n);
    s.setAttribute('aria-labelledby', 'call-n'); h.id = 'call-n';
    s.appendChild(el('p', 'ct', '전화가 왔어요')); s.appendChild(h); s.appendChild(el('p', 'cd', short(st.days[i]) + '에 갈 곳'));
    var b = el('div', 'cb'); b.appendChild(btn('take', '받기', 'yes')); b.appendChild(btn('read', '글로 보기')); b.appendChild(btn('end', '끊기')); s.appendChild(b);
    lines(p, st.days, i, st.weeks).forEach(function (x, m) { ol.appendChild(el('li', p.c[i] === 1 && m === 2 ? 'no' : '', x)); }); s.appendChild(ol);
    if (k >= 0) { if (st.one) a.appendChild(link(root.HOME_URL + '#d=' + st.days[k] + '&p=' + encodeURIComponent(p.n), short(st.days[k]) + ' 일정 보기', 'btn')); else { var g = btn('', short(st.days[k]) + '로 바꾸기'); g.dataset.d = k; a.appendChild(g); } }
    else a.appendChild(link('https://map.naver.com/p/search/' + encodeURIComponent(p.n), '길찾기', 'btn'));
    a.appendChild(btn('share', '가족에게 이 전화 보내기')); if (st.days[t] > (st.days[0] > today() ? st.days[0] : today()) && p.c[t] !== 1) a.appendChild(btn('later', '가기 전날 저녁 8시에 또 받기')); s.appendChild(a);
    if (p.m && p.g) { w.appendChild(link(p.g, 'GenRank.com: AI ' + p.m[0] + '곳이 ' + p.m[1] + '번 추천')); w.append(' '); w.appendChild(el('span', '', '측정 주 ' + st.week)); } else if (p.g) w.appendChild(link(p.g, 'GenRank.com에서 보기')); else w.append('최근 AI 답에는 나오지 않음'); s.appendChild(w);
    n.append('장소가 직접 거는 전화가 아닙니다. 붐빔예보가 '); if (p.src) n.appendChild(link(p.src, p.by + ' 안내')); else n.append('가진 자료'); n.append('를 대신 읽습니다.'); s.appendChild(n);
    var was = box.firstElementChild && box.firstElementChild.classList.contains('full'); box.textContent = ''; box.appendChild(s); if (was) shut(box);
    mount(box, st);
  }
  function stop() { turn++; try { if (synth && (synth.speaking || synth.pending)) { synth.cancel(); return true; } } catch (err) { /* 목소리가 막힌 기기 */ } return false; }
  function shut(box, back) {   // 끊기. 휴대폰의 뒤로 가기로도 끊긴다
    if (box._deep) { box._deep = false; if (!back) root.history.back(); }
    stop(); var s = box.firstElementChild, f = box._from; s.className = 'call ring'; s.removeAttribute('tabindex'); s.removeAttribute('role'); s.removeAttribute('aria-modal'); doc.documentElement.classList.remove('oncall'); box.style.minHeight = '';
    if (f && f.isConnected) f.focus({ preventScroll: true }); box._from = null;
  }
  function full(box, from) {   // 휴대폰에서는 화면 전체가 전화 화면이 된다
    if (box._st && box._st.one || root.innerWidth >= 900) return; var s = box.firstElementChild; if (s.classList.contains('full')) return;
    box.style.minHeight = box.offsetHeight + 'px'; box._from = from || null; s.classList.add('full'); s.tabIndex = -1; s.setAttribute('role', 'dialog'); s.setAttribute('aria-modal', 'true'); doc.documentElement.classList.add('oncall');
    try { root.history.pushState({ call: 1 }, ''); box._deep = true; } catch (err) { box._deep = false; }
  }
  // 한 문장씩 말하고 자막을 띄운다. 목소리가 없거나 막히면 글로 보여 준다.
  //   아이폰·파이어폭스: cancel() 바로 뒤의 speak() 는 무시된다 → 말하던 중일 때만 멈추고 잠깐 뒤에 다시 말한다
  //   크롬: 끝났다는 신호(onend)가 오지 않을 때가 있다 → 문장 길이만큼 기다렸다 넘어가고, 말하는 동안 u 를 붙잡아 둔다
  function talk(box, loud) {
    var s = box.firstElementChild, li = Array.prototype.slice.call(s.querySelectorAll('.said li')), me, vs = [], ko, busy = stop(), old = s.querySelector('.cv'); me = turn;
    if (old) old.remove(); s.classList.remove('ring', 'bz'); s.classList.add('talk'); li.forEach(function (x) { x.classList.remove('on'); });
    function text(why) {
      if (me !== turn) return; turn++; li.forEach(function (x) { x.classList.add('on'); }); if (!why) return;
      var n = el('p', 'cv', '여기서는 목소리가 나오지 않아 글로 보여 드립니다. '); if (KAKAO) { var o = btn('out', '기본 브라우저에서 듣기'); n.appendChild(o); } s.insertBefore(n, s.querySelector('.ca'));
    }
    if (!loud) { text(); return; }
    try { vs = synth ? synth.getVoices() || [] : []; } catch (err) { vs = []; }
    ko = vs.filter(function (v) { return /^ko/i.test(v.lang); })[0];
    if (!synth || !root.SpeechSynthesisUtterance || (vs.length && !ko)) { text(true); return; }
    function say(k) {
      if (me !== turn || k >= li.length) return; li[k].classList.add('on');
      var u = new root.SpeechSynthesisUtterance(li[k].textContent), done = false, timer; u.lang = 'ko-KR'; if (ko) u.voice = ko; box._u = u;
      function next() { if (done) return; done = true; clearTimeout(timer); say(k + 1); }
      timer = setTimeout(next, 2500 + li[k].textContent.length * 230);
      u.onend = next; u.onerror = function (ev) { if (done) return; done = true; clearTimeout(timer); if (!ev || !/^(canceled|interrupted)$/.test(ev.error)) text(true); };
      try { if (synth.paused) synth.resume(); synth.speak(u); } catch (err) { done = true; clearTimeout(timer); text(true); }
    }
    if (busy) setTimeout(function () { say(0); }, 250); else say(0);   // 처음에는 누른 바로 그 순간에 말해야 아이폰이 허락한다
  }
  function mount(box, st) {
    box._st = st; if (box._on) return; box._on = true;
    box.addEventListener('click', function (ev) {   // 문을 두 번 톡톡 누른 손가락이 끊기나 링크까지 누르지 않게 한다
      if (ev.detail && Date.now() - (box._rang || 0) < 400 && ev.target.closest('a, [data-c=end]')) { ev.preventDefault(); ev.stopPropagation(); }
    }, true);
    box.addEventListener('click', function (ev) {
      var b = ev.target.closest('[data-c]'); if (!b) return; var c = b.dataset.c, st = box._st;
      if (c === 'take' || c === 'read') { full(box, b); talk(box, c === 'take'); var x = box.querySelector('[data-c=end]'); x.focus({ preventScroll: true }); return; }
      if (c === 'end') { shut(box); return; }
      if (c === 'out') { outside(root.location.href); return; }
      if (!c) return; if (!st) { b.textContent = '받는 중입니다. 잠시 뒤 다시 눌러 주세요'; return; }
      var p = st.p, i = st.i, k = nextOpen(p, i), t = k >= 0 ? k : i;
      if (c === 'share') {
        var url = urlOf(p, st.days[i]), text = p.n + '한테서 전화가 왔어요. ' + short(st.days[i]) + '에 가기 전에 받아 보세요.';
        send(b, p.n + '한테서 전화가 왔어요', text, url, '주소를 복사했습니다');
      }
      if (c === 'later') {
        var u = urlOf(p, st.days[t]), stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z';
        b.textContent = save(ics(st.days[t], p.n + ' 가는 날', '전화 받기: ' + u + '\n출처: GenRank.com, 공식 휴관 안내', u, stamp, p.n + '한테서 전화가 왔어요. 내일 문 여는지 들어 보세요'), p.n.replace(/\s/g, '-') + '-전화-' + st.days[t] + '.ics', u);
      }
    });
    doc.addEventListener('keydown', function (ev) {
      var s = box.firstElementChild; if (!s || !s.classList.contains('full')) return;
      if (ev.key === 'Escape') { shut(box); return; }
      if (ev.key !== 'Tab') return;   // 통화 중에는 전화 화면 안에서만 움직인다
      var f = Array.prototype.filter.call(s.querySelectorAll('button, a'), function (x) { return x.offsetParent !== null || x.getClientRects().length; }), a = f[0], z = f[f.length - 1];
      if (ev.shiftKey && doc.activeElement === a) { ev.preventDefault(); z.focus(); } else if (!ev.shiftKey && doc.activeElement === z) { ev.preventDefault(); a.focus(); }
    });
  }
  function ring(box, from) { box._rang = Date.now(); full(box, from); buzz([400, 200, 400]); var s = box.firstElementChild; s.classList.remove('bz'); void s.offsetWidth; s.classList.add('bz'); try { if (root.bumbimEar) root.bumbimEar(box); } catch (err) { /* 센서가 막힌 기기 */ } box.querySelector('[data-c=take]').focus({ preventScroll: true }); }
  api.draw = draw; api.mount = mount; api.ring = ring; api.hangUp = shut; api.copy = copy; api.send = send; api.save = save; root.bumbimCall = api;
  try { if (synth) synth.getVoices(); } catch (err) { synth = null; }
  root.addEventListener('pagehide', stop);
  root.addEventListener('popstate', function () { var b = doc.getElementById('callbox'); if (b && b._deep) shut(b, true); });

  // 전화 한 통짜리 페이지(/call/<장소>/)
  var one = doc.getElementById('one'); if (!one) return;
  var v = JSON.parse(one.textContent), box = doc.getElementById('callbox'), late = doc.getElementById('late'), first = v.i;
  function open() {
    var d = hash(root.location.hash).d, i = d ? v.days.indexOf(d) : first, t = today(); late.hidden = true;
    if (i >= 0 && v.days[i] < t || i < 0) {   // 지난 날이거나 30일 밖이면 앞으로 쉬는 날로 받는다
      if (d) { late.textContent = short(d) + (d < t ? '은 지난 날입니다. ' : '은 볼 수 있는 30일을 벗어났습니다. '); late.hidden = false; }
      i = -1; for (var k = 0; k < v.days.length && i < 0; k++) if (v.days[k] >= t && v.p.c[k] === 1) i = k; if (i < 0) i = v.days.length - 1;
      if (d) late.textContent += short(v.days[i]) + ' 기준으로 받습니다.';
    }
    if (i === v.i) mount(box, v); else { v.i = i; draw(box, v); }
  }
  open(); root.addEventListener('hashchange', open);
})(typeof window !== 'undefined' ? window : this);
