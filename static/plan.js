// 첫 화면: 붙여넣은 AI 답에서 장소를 찾아 쉬는 날과 덜 몰리는 날을 보여 준다.
// 글은 이 브라우저 밖으로 나가지 않는다. 화면에는 textContent 로만 넣는다(HTML로 해석하지 않음).
(function (root) {
  var WD = '일월화수목금토';
  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function parts(iso) { return iso.split('-').map(Number); }
  function wday(iso) { var p = parts(iso); return new Date(Date.UTC(p[0], p[1] - 1, p[2])).getUTCDay(); }
  function dayKo(iso) { var p = parts(iso); return p[1] + '월 ' + p[2] + '일(' + WD[wday(iso)] + ')'; }

  // 긴 이름부터 잡고, 한 번 잡은 글자는 다시 쓰지 않는다. '경복궁역'처럼 역 이름이면 건너뛴다. (visit.py find 와 같은 규칙)
  function find(text, places) { return spans(text, places).map(function (x) { return x.p; }); }
  function spans(text, places) {
    var low = text.toLowerCase(), used = new Uint8Array(low.length), hit = {}, pairs = [];
    places.forEach(function (p, i) { p.a.forEach(function (a) { pairs.push([a.toLowerCase(), i]); }); });
    pairs.sort(function (x, y) { return y[0].length - x[0].length || (x[0] < y[0] ? -1 : 1); });
    var every = [], pos = [], tight = '';   // 띄어쓰기를 뺀 글과 원래 자리
    for (var n = 0; n < low.length; n++) if (low[n] !== ' ' && low[n] !== '\u00a0') { pos.push(n); tight += low[n]; }
    pairs.forEach(function (pr) {   // 다섯 글자 이상이면 '국립 중앙 박물관'처럼 띄어 써도 찾는다
      var b = pr[0].replace(/ /g, ''); if (b.length < 5) return;
      for (var q = tight.indexOf(b); q >= 0; q = tight.indexOf(b, q + 1)) {
        var s = pos[q], end = pos[q + b.length - 1] + 1;
        if (used.subarray(s, end).indexOf(1) >= 0) continue;
        used.fill(1, s, end);
        if (!(low[end] === '역' && low[end + 1] !== '사')) { every.push({ p: places[pr[1]], s: s, e: end }); if (!hit[pr[1]] || s < hit[pr[1]].s) hit[pr[1]] = every[every.length - 1]; }
      }
    });
    pairs.forEach(function (pr) {
      if (pr[0].replace(/ /g, '').length >= 5) return;
      var a = pr[0], s = low.indexOf(a);
      while (s >= 0) {
        var free = true, end = s + a.length;
        for (var j = s; j < end; j++) if (used[j]) { free = false; break; }
        if (free && a.length <= 2 && s && low[s - 1] >= '가' && low[s - 1] <= '힣') free = false;   // '아쿠아리움' 속 '리움'은 뺌
        if (free) {
          for (j = s; j < end; j++) used[j] = 1;
          var station = low[end] === '역' && low[end + 1] !== '사';
          if (!station) { every.push({ p: places[pr[1]], s: s, e: end }); if (!hit[pr[1]] || s < hit[pr[1]].s) hit[pr[1]] = every[every.length - 1]; }
        }
        s = low.indexOf(a, s + 1);
      }
    });
    var out = Object.keys(hit).map(function (i) { return hit[i]; }).sort(function (x, y) { return x.s - y.s; });
    out.every = every.sort(function (x, y) { return x.s - y.s; });   // 같은 이름이 여러 번 나온 자리까지
    return out;
  }

  // 장소가 처음 나온 자리의 앞 18자, 뒤 46자를 같은 줄 안에서 자르고 겹치면 잇는다. (home.py windows 와 같은 규칙)
  function windows(text, sp) {
    var out = [];
    sp.forEach(function (x) {
      var ls = text.lastIndexOf('\n', x.s - 1) + 1, le = text.indexOf('\n', x.e), k, w = out[out.length - 1];
      if (x.s === 0) ls = 0;
      if (le < 0) le = text.length;
      var a = Math.max(ls, x.s - 18), b = Math.min(le, x.e + 46);
      if (a > ls) { k = text.indexOf(' ', a); if (k >= 0 && k < x.s) a = k + 1; }
      if (b < le) { k = text.slice(x.e, b).lastIndexOf(' '); if (k >= 0) b = x.e + k; }
      if (w && a <= w.b && w.ls === ls) { w.b = Math.max(b, w.b); w.tail = w.b < le; w.at.push(x); }
      else out.push({ a: a, b: b, ls: ls, head: a > ls, tail: b < le, at: [x] });
    });
    return out;
  }
  function clean(t) { return t.replace(/[*_#`|]/g, '').replace(/\s+/g, ' '); }

  // 저장한 일정(그때 값)과 새 데이터를 견준다. 집중률은 5 이상 달라졌을 때만 알린다.
  function changes(sv, d) {
    var i = d.days.indexOf(sv.d), out = [];
    if (i < 0) return null;
    sv.p.forEach(function (o) {
      var p = d.places.filter(function (x) { return x.n === o.n; })[0]; if (!p) return;
      var c = p.c[i], r = p.r ? p.r[i] : null;
      if (c === 1 && o.c !== 1) out.push(o.n + ', 쉬는 날로 바뀜');
      else if (c !== 1 && o.c === 1) out.push(o.n + (c === 0 ? ', 여는 날로 바뀜' : ', 휴관일 확인 안 됨으로 바뀜'));
      if (r !== null && o.r !== null && Math.abs(r - o.r) >= 5) out.push(o.n + ', 집중률 ' + o.r + ' → ' + r + (r > o.r ? '(더 몰림)' : '(덜 몰림)'));
    });
    return out;
  }

  // 쉬는 곳이 적은 날 → 장소마다 '그 장소의 30일 중 낮은 쪽인가'의 평균이 낮은 날 → 빠른 날
  function score(ps, i) {
    var shut = 0, sum = 0, n = 0;
    ps.forEach(function (p) {
      if (p.c[i] === 1) shut++;
      if (p.r && p.r[i] !== null) {
        var v = p.r.filter(function (x) { return x !== null; });
        sum += v.filter(function (x) { return x < p.r[i]; }).length / v.length; n++;
      }
    });
    return [shut, n ? sum / n : 1];
  }
  function bestDay(days, ps, weekend, from) {
    var best = -1, bs = null;
    days.forEach(function (d, i) {
      if (i < from || (weekend && wday(d) % 6 !== 0)) return;
      var s = score(ps, i);
      if (!bs || s[0] < bs[0] || (s[0] === bs[0] && s[1] < bs[1] - 1e-9)) { bs = s; best = i; }
    });
    return best;
  }
  // 쉬는 곳이 줄지도, 덜 몰리지도 않으면 옮기라고 하지 않는다
  function better(ps, i, j) { var a = score(ps, i), b = score(ps, j); return b[0] < a[0] || (b[0] === a[0] && b[1] < a[1] - 1e-9); }
  function lower(ps, i, j) {
    var both = ps.filter(function (p) { return p.r && p.r[i] !== null && p.r[j] !== null; });
    return [both.filter(function (p) { return p.r[j] < p.r[i]; }).length, both.filter(function (p) { return p.r[j] > p.r[i]; }).length, both.length];
  }
  // 이 장소들을 AI가 몇 번 추천했고 쉬는 요일은 몇 번 말했나. p.m = GenRank.com 답 원문에서 센 [AI 수, 답 수, 맞게 말한 수]
  function told(ps, weeks) {
    var m = ps.filter(function (p) { return p.m; }).map(function (p) { return p.m; }), j = m.filter(function (x) { return x[2] !== null; });
    function sum(v, k) { return v.reduce(function (a, x) { return a + x[k]; }, 0); }
    if (!m.length) return null;
    if (j.length) return ['AI는 요일을 정해 쉬는 ' + j.length + '곳을 ' + weeks + '주 동안 ' + sum(j, 1) + '번 추천하면서 쉬는 요일은 ', sum(j, 2) + '번', ' 맞게 말했습니다.'];
    return ['AI는 이 가운데 ' + m.length + '곳을 ' + weeks + '주 동안 ', sum(m, 1) + '번', ' 추천했습니다.'];
  }
  // 질문 하나의 답 가운데 그날 쉬는 곳이 나온 답의 수 (home.py slip_hits)
  function slipHits(D, q, i) { return q.a.filter(function (a) { return a[2].some(function (x) { return D.places[x].c[i] === 1; }); }).length; }
  function placeTold(p) { return p.m ? ['GenRank.com: AI ' + p.m[0] + '곳이 ' + p.m[1] + '번 추천', p.m[2] === null ? '' : ', 요일 ' + p.m[2] + '번 맞힘'] : ['최근 AI 답에는 나오지 않음', '']; }
  // AI에게 다시 보낼 말. 쉬는 곳과 옮길 날, 근거 주소만 적는다.
  function askText(ps, days, i, j) {
    var shut = ps.filter(function (p) { return p.c[i] === 1; }), move = j !== i && better(ps, i, j);
    var a = shut.length ? '추천해 준 곳 가운데 ' + shut.map(function (p) { return p.n + '(' + p.t + ', ' + p.src + ')'; }).join(', ') + ' 때문에 ' + dayKo(days[i]) + '에는 갈 수 없어.' : dayKo(days[i]) + '에 ' + ps.map(function (p) { return p.n; }).join(', ') + '에 갈 거야.';
    return a + ' ' + (move ? dayKo(days[j]) + '로 옮겨서 같은 곳으로 일정을 다시 짜 줘.' : shut.length ? '그날 여는 곳으로 바꿔 줘.' : '이 순서로 일정을 짜 줘.') + ' 장소마다 쉬는 날과 근거 주소도 같이 적어 줘.';
  }
  // ── AI가 고쳤나: 되묻기 전 일정(old)과 새 답(sp)을 견준다 ──
  // 새 답이 장소마다 적은 쉬는 요일. 이름부터 다음 장소 이름 앞까지(길어도 300자) 읽는다. 0 = 월요일(visit.py 의 wd 와 같음)
  function saidDays(text, sp) {
    var out = {}, ev = sp.every || sp, K = '월화수목금토일';
    ev.forEach(function (x, k) {
      var t = text.slice(x.e, Math.min(k + 1 < ev.length ? ev[k + 1].s : text.length, x.e + 300)).replace(/[*_`]/g, ''), o = out[x.p.n] = out[x.p.n] || [], m;
      var after = /([월화수목금토일])요일[^\n.]{0,14}?(휴관|휴궁|휴무|휴원|휴장|쉬|쉽|닫)([^\n.,]{0,6})/g, before = /(휴관|휴궁|휴무|휴원|휴장|쉬는 날)일?[^\n.]{0,10}?([월화수목금토일])요일/g, range = /([월화수목금토일])(?:요일)?\s*[~～–-]\s*([월화수목금토일])(?:요일)?(?=[\s,:)(]|$)/g;
      while ((m = after.exec(t))) if (!/없|않|아니/.test(m[3])) o.push(K.indexOf(m[1]));
      while ((m = before.exec(t))) o.push(K.indexOf(m[2]));
      while ((m = range.exec(t))) { var a = K.indexOf(m[1]), b = K.indexOf(m[2]); if ((b + 2) % 7 === a) o.push((b + 1) % 7); }   // '화~일'만 열면 월요일에 쉰다는 말
    });
    return out;
  }
  // 새 답이 말한 날. 부탁한 날이 있으면 그날, 없으면 휴관 이야기가 아닌 날짜가 하나뿐일 때만 그날로 본다.
  function findDay(text, days, want) {
    var re = /(?:(\d{4})\s*[-.\/년]\s*)?(\d{1,2})\s*(?:월|[-.\/])\s*(\d{1,2})(일?)/g, m, got = [];
    while ((m = re.exec(text))) {
      if (!m[1] && !m[4]) continue;   // '1/10'처럼 연도도 '일'도 없으면 날짜로 보지 않는다
      var iso = days.filter(function (d) { var p = parts(d); return p[1] === +m[2] && p[2] === +m[3] && (!m[1] || p[0] === +m[1]); })[0];
      if (iso === want) return want;
      if (iso && !/^[^\n.]{0,14}(휴관|휴궁|휴무|쉬|쉽|닫)/.test(text.slice(re.lastIndex)) && got.indexOf(iso) < 0) got.push(iso);
    }
    return got.length === 1 ? got[0] : want;
  }
  // old = { n: 되묻기 전 장소들, s: 그날 쉬던 곳들 }. 결과 k: still 또 쉬는 날, new 새로 넣었는데 쉬는 날, moved 날을 옮겨 쉬게 됨, fixed 이제 여는 날, drop 뺐음, unk 확인 못 함
  function compare(old, ps, i, places) {
    var has = {}, rows = [], open = 0;
    ps.forEach(function (p) { has[p.n] = p; });
    old.s.forEach(function (n) {
      var p = has[n] || places.filter(function (x) { return x.n === n; })[0]; if (!p) return;
      rows.push({ p: p, k: !has[n] ? 'drop' : p.c[i] === 1 ? 'still' : p.c[i] === null ? 'unk' : 'fixed' });
    });
    ps.forEach(function (p) {
      if (old.s.indexOf(p.n) >= 0) return;
      if (p.c[i] === 1) rows.push({ p: p, k: old.n.indexOf(p.n) >= 0 ? 'moved' : 'new' });
      else if (p.c[i] === null) rows.push({ p: p, k: 'unk' });
      else open++;
    });
    var rank = { still: 0, new: 1, moved: 2, unk: 3, fixed: 4, drop: 5 };
    rows.sort(function (a, b) { return rank[a.k] - rank[b.k]; });
    return { rows: rows, open: open, before: old.s.length, after: ps.filter(function (p) { return p.c[i] === 1; }).length };
  }
  function verdict(r, day) {
    if (!r.after) return r.before ? ['AI가 고쳤습니다', day + ', 쉬는 날로 확인된 곳은 없습니다.'] : ['여전히 괜찮습니다', day + ', 쉬는 날로 확인된 곳은 없습니다.'];
    if (r.after < r.before) return ['AI가 덜 고쳤습니다', day + '에 쉬는 곳이 ' + r.before + '곳에서 ' + r.after + '곳으로 줄었습니다.'];
    return ['AI가 고치지 못했습니다', day + '에 쉬는 곳이 ' + (r.after > r.before ? r.before + '곳에서 ' + r.after + '곳으로 늘었습니다.' : '그대로 ' + r.after + '곳입니다.')];
  }
  function icsText(t) { return t.replace(/\\/g, '\\\\').replace(/([,;])/g, '\\$1').replace(/\n/g, '\\n'); }
  function ics(iso, title, desc, url, stamp, alarm) {
    var p = parts(iso), n = new Date(Date.UTC(p[0], p[1] - 1, p[2] + 1)).toISOString().slice(0, 10).replace(/-/g, '');
    return ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//bumbim//KO', 'BEGIN:VEVENT', 'UID:plan-' + iso + '-' + stamp + '@wevva.github.io', 'DTSTAMP:' + stamp,
      'DTSTART;VALUE=DATE:' + iso.replace(/-/g, ''), 'DTEND;VALUE=DATE:' + n, 'SUMMARY:' + icsText(title), 'DESCRIPTION:' + icsText(desc), 'URL:' + url,
      'BEGIN:VALARM', 'TRIGGER:-PT4H', 'ACTION:DISPLAY', 'DESCRIPTION:' + icsText(alarm || '내일 나들이, 휴관 공지를 한 번 더 확인하세요'), 'END:VALARM', 'END:VEVENT', 'END:VCALENDAR'].join('\r\n') + '\r\n';
  }
  var api = { slipHits: slipHits, find: find, spans: spans, windows: windows, changes: changes, score: score, better: better, bestDay: bestDay, lower: lower, dayKo: dayKo, ics: ics, told: told, placeTold: placeTold, askText: askText, saidDays: saidDays, findDay: findDay, compare: compare, verdict: verdict };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }

  var doc = root.document, $ = function (id) { return doc.getElementById(id); };
  var form = $('plan'); if (!form) return;
  var txt = $('txt'), day = $('day'), weekend = $('weekend'), res = $('res'), acts = $('acts'), exnote = $('exnote'), scene = $('scene'), ans = $('ans'), who = $('who'), saved = $('saved'), net = $('net'), toldBox = $('told'), fixed = $('fixed'), asked = $('asked'), qsel = $('qsel'), slips = $('slips');
  var ASK = 'bumbim.ask', round = null;   // round: 견주는 중인 되묻기 전 일정
  var examples = JSON.parse($('examples').textContent), D = null, cur = null, waiting = false, failed = false;

  function el(tag, cls, text) { var n = doc.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; }
  function link(href, text, cls) { var a = el('a', cls, text); a.href = href; a.rel = 'noopener'; return a; }
  function say(title, body) {
    scene.hidden = fixed.hidden = true; res.textContent = ''; var h = el('h2', '', title); h.id = 'res-h'; res.appendChild(h);
    if (body) res.appendChild(el('p', 'move', body)); acts.hidden = true; cur = null;
  }

  // 붙여 넣은 글 위에 도장. 글자는 모두 텍스트 노드로 들어간다.
  function drawScene(text, sp, i) {
    var iso = dayKo(D.days[i]), shut = sp.filter(function (x) { return x.p.c[i] === 1; }).length, h = el('h2'), paper = el('div', 'paper'), ws = windows(text, sp);
    h.id = 'scene-h';
    if (shut && sp.length === 1) { h.append(iso + '에 가면 '); h.appendChild(el('b', '', '쉽니다')); }
    else if (shut) { h.append(iso + '에 가면 ' + sp.length + '곳 가운데 '); h.appendChild(el('b', '', shut + '곳이 쉽니다')); } else h.textContent = iso + ', 쉬는 날로 확인된 곳은 없습니다';
    if (ws.length > 6) {   // 긴 답은 쉬는 곳이 나온 부분만
      var only = ws.filter(function (w) { return w.at.some(function (x) { return x.p.c[i] === 1; }); });
      ws = only.length ? only : ws.slice(0, 6);
    }
    ws.forEach(function (w) {
      var p = el('p', '', w.head ? '…' : ''), k = w.a;
      w.at.forEach(function (x) {
        var off = x.p.c[i] === 1;
        p.append(clean(text.slice(k, x.s))); p.appendChild(el('b', off ? 'hit shut' : 'hit', clean(text.slice(x.s, x.e)))); k = x.e;
        var josa = off && /^[*_]*(?:은|는|이|가|을|를|의|에|과|와|도|로|으로|에서)(?=[\s,.]|$)/.exec(text.slice(x.e, w.b)); if (josa) { p.append(clean(josa[0])); k += josa[0].length; }   // 도장은 조사 뒤에
        if (off) { var st = el('span', 'stamp'); st.appendChild(el('small', '', iso)); st.append(' 쉽니다'); p.appendChild(st); }
      });
      p.append(clean(text.slice(k, w.b)) + (w.tail ? '…' : '')); paper.appendChild(p);
    });
    var w = told(sp.map(function (x) { return x.p; }), D.weeks); toldBox.textContent = '';
    if (w) { toldBox.append(w[0]); toldBox.appendChild(el('b', '', w[1])); toldBox.append(w[2]); }
    ans.textContent = ''; ans.appendChild(h); ans.appendChild(paper); scene.hidden = false;
  }
  // 맨 위 표: 고른 질문의 4주치 답을 AI마다 한 칸씩. (home.py slips_html 과 같은 구조)
  var AI = ['ChatGPT', 'Claude', 'Gemini', '구글 AI 개요', '네이버 AI 브리핑', '네이버 AI탭'], SHORT = ['ChatGPT', 'Claude', 'Gemini', '구글', '네이버', 'AI탭'], QKEY = 'bumbim.q';
  var doors = { q: '', at: {} };
  function curQ() { return D.qs.filter(function (q) { return q.s === qsel.value; })[0]; }
  // 장소 하나 = 문 하나 (home.py door_list, doors_html, knock_html 과 같은 규칙)
  var knocked = -1, shown = {}, eachOpen = false;
  function doorList(q) {
    var c = {}; q.a.forEach(function (a) { a[2].forEach(function (x) { c[x] = (c[x] || 0) + 1; }); });
    return { c: c, ls: Object.keys(c).map(Number).sort(function (x, y) { return !D.places[x].src - !D.places[y].src || c[y] - c[x] || x - y; }).slice(0, 6) };
  }
  function knockBox(x, i) {
    var p = D.places[x], c = p.c[i], box = el('div', 'knock'), a = el('p'), b = el('p', 'kt'), pt = placeTold(p), k = -1;
    box.id = 'knock'; box.setAttribute('aria-live', 'polite');
    if (c === 1) for (var n = i + 1; n < D.days.length && k < 0; n++) if (p.c[n] === 0) k = n;
    a.appendChild(el('b', '', p.n)); a.append(', ' + (c === 1 ? dayKo(D.days[i]) + '에는 쉽니다' + (k >= 0 ? '. 가장 가까운 여는 날은 ' + dayKo(D.days[k]) : '') : c === null ? '휴관일을 확인하지 못했습니다' : p.o ? '정해진 휴관일이 없습니다' : dayKo(D.days[i]) + '에 엽니다') + '. ');
    if (p.src) a.appendChild(link(p.src, p.t)); box.appendChild(a);
    if (p.g) b.appendChild(link(p.g, pt[0])); else b.append(pt[0]); b.append(pt[1]); box.appendChild(b);
    if (k >= 0) { var g = el('button', 'btn', '그날로'); g.type = 'button'; g.dataset.d = k; box.appendChild(g); }
    else box.appendChild(link('https://map.naver.com/p/search/' + encodeURIComponent(p.n), '길찾기', 'btn'));
    return box;
  }
  function doorRow(q, i) {
    var r = doorList(q), box = el('div', 'doors'), was = shown.q === q.s ? shown.at : {}, now = {};
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'AI가 추천한 곳의 문');
    if (r.ls.indexOf(knocked) < 0) { knocked = r.ls.filter(function (x) { return D.places[x].c[i] === 1; })[0]; if (knocked === undefined) knocked = r.ls[0]; }
    r.ls.forEach(function (x) {
      var p = D.places[x], s = p.c[i], k = s === 1 ? 'shut' : s === null ? 'unk' : 'open', b = el('button', 'door ' + k + (x === knocked ? ' on' : '') + (was[x] && was[x] !== k ? ' turn' : '')), f = el('span', 'leaf');
      now[x] = k; b.type = 'button'; b.dataset.p = x; b.setAttribute('aria-pressed', String(x === knocked));
      b.setAttribute('aria-label', p.n + ', ' + (s === 1 ? '쉬는 날' : s === null ? '휴관일 확인 못 함' : '여는 날') + ', 답 ' + q.a.length + '건 중 ' + r.c[x] + '건이 추천');
      f.appendChild(el('em', '', s === 1 ? '쉽니다' : s === null ? '모름' : '엽니다')); b.appendChild(el('b', '', p.n)); b.appendChild(f); b.appendChild(el('i', '', '답 ' + r.c[x] + '건')); box.appendChild(b);
    });
    shown = { q: q.s, at: now }; return box;
  }
  function freshText(q) {
    var last = D.wk.length - 1, set = function (w) { var o = {}; q.a.forEach(function (a) { if (a[0] === w) a[2].forEach(function (x) { o[x] = 1; }); }); return o; }, now = set(last), old = set(last - 1);
    var diff = function (a, b) { var v = Object.keys(a).map(Number).filter(function (x) { return !b[x]; }).sort(function (x, y) { return x - y; }); return v.length ? v.slice(0, 2).map(function (x) { return D.places[x].n; }).join(', ') + (v.length > 2 ? ' 외 ' + (v.length - 2) + '곳' : '') : ''; };
    var a = diff(now, old), b = diff(old, now), t = [a && '새로 추천한 곳 ' + a, b && '빠진 곳 ' + b].filter(Boolean);
    return t.length ? '이번 주 AI가 ' + t.join(' · ') : '이번 주 AI가 추천한 곳은 지난주와 같습니다';
  }
  function drawFresh() {
    var q = curQ(), p = parts(D.wk[D.wk.length - 1]), nx = Date.UTC(p[0], p[1] - 1, p[2] + 7), n = Math.round((nx - Math.floor((Date.now() + 9 * 36e5) / 864e5) * 864e5) / 864e5), d = new Date(nx);
    $('fresh').textContent = freshText(q); $('nextwk').textContent = '다음 답은 ' + (d.getUTCMonth() + 1) + '월 ' + d.getUTCDate() + '일 주' + (n > 0 ? ', ' + n + '일 남음' : '');
  }
  // 다음 측정 주에 같은 질문으로 돌아오는 알림
  $('next').addEventListener('click', function () {
    if (!D) { tell('휴관일을 받는 중입니다. 잠시 뒤 다시 눌러 주세요.'); return; }
    var q = curQ(), p = parts(D.wk[D.wk.length - 1]), iso = new Date(Date.UTC(p[0], p[1] - 1, p[2] + 7)).toISOString().slice(0, 10), stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z', a = el('a');
    a.href = URL.createObjectURL(new Blob([ics(iso, 'AI 새 답 확인: ' + q.t, '새로 추천한 곳과 쉬는 날을 봅니다.\n출처: GenRank.com', root.HOME_URL + '#q=' + q.s, stamp, 'AI의 새 답이 들어올 때입니다')], { type: 'text/calendar' }));
    a.download = 'AI-새-답-' + iso + '.ics'; a.click(); store({ s: q.s, w: D.wk[D.wk.length - 1] }, QKEY); this.textContent = '담았습니다';
  });
  function drawSlips() {
    var q = D && curQ(), i = D ? D.days.indexOf(day.value) : -1; if (!q || i < 0) return;
    var n = q.a.length, hit = slipHits(D, q, i), h = el('h2'), box = el('div', 'slips'), at = {}, week = el('div', 'week'), mon = i - (wday(D.days[i]) + 6) % 7, now = {};
    h.id = 'odds-h';
    if (hit === n) { h.append(dayKo(D.days[i]) + '에 가면 AI 답 '); h.appendChild(el('b', '', n + '건 모두')); h.append('에 쉬는 곳이 있습니다'); }
    else if (hit) { h.append(dayKo(D.days[i]) + '에 가면 AI 답 ' + n + '건 중 '); h.appendChild(el('b', '', hit + '건')); h.append('에 쉬는 곳이 있습니다'); }
    else h.textContent = dayKo(D.days[i]) + ', AI 답 ' + n + '건에 쉬는 날로 확인된 곳은 없습니다';
    week.setAttribute('role', 'group'); week.setAttribute('aria-label', '이 주의 날마다 쉬는 곳이 나온 답 수');
    for (var k = mon; k < mon + 7; k++) {   // 고른 날이 든 주(월~일)
      if (k < 0 || k >= D.days.length) { week.appendChild(el('span')); continue; }
      var m = slipHits(D, q, k), wb = el('button', 'd' + (m ? ' shut' : '') + (k === i ? ' sel' : '')); wb.type = 'button'; wb.dataset.d = k; wb.disabled = k < todayIdx();
      wb.setAttribute('aria-pressed', String(k === i)); wb.setAttribute('aria-label', dayKo(D.days[k]) + ', 답 ' + n + '건 중 ' + m + '건에 쉬는 곳');
      wb.appendChild(el('b', '', WD[wday(D.days[k])] + ' ' + parts(D.days[k])[2])); wb.appendChild(el('i', '', m + '건')); week.appendChild(wb);
    }
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', '측정 주와 AI마다 그날 쉬는 곳 수');
    box.appendChild(el('span')); SHORT.forEach(function (x) { box.appendChild(el('span', 'wd', x)); });
    q.a.forEach(function (a) { at[a[0] + '-' + a[1]] = a[2]; });
    D.wk.forEach(function (wk, w) {
      var p = parts(wk); box.appendChild(el('span', 'wk', p[1] + '/' + p[2]));
      AI.forEach(function (ai, a) {
        var v = at[w + '-' + a], b;
        if (!v) { b = el('span', 'no', '–'); b.title = '서울 장소가 나오지 않음'; box.appendChild(b); return; }
        var s = v.filter(function (x) { return D.places[x].c[i] === 1; }).length;
        now[w + '-' + a] = !!s;   // 지난 화면과 달라진 문만 움직인다
        b = el('button', 's' + (s ? ' shut' : '') + (doors.q === q.s && doors.at[w + '-' + a] !== !!s ? ' turn' : '')); b.appendChild(el('b', '', s + '곳' + (s ? ' 쉼' : ''))); b.type = 'button'; b.dataset.slip = w + '-' + a;
        b.setAttribute('aria-label', ai + ', ' + wk + ' 주, 장소 ' + v.length + '곳 중 ' + s + '곳 쉼'); box.appendChild(b);
      });
    });
    var all = el('details', 'all'), was = slips.querySelector('details'); all.open = !!(was && was.open); all.appendChild(el('summary', '', 'AI 6곳의 답 ' + n + '건 하나씩 보기')); all.appendChild(box);
    slips.textContent = ''; slips.appendChild(h); slips.appendChild(week); slips.appendChild(doorRow(q, i)); slips.appendChild(knockBox(knocked, i)); slips.appendChild(all); drawFresh(); doors = { q: q.s, at: now };
    var note = el('p', 'note', '답 ' + n + '건, 측정 주 ' + D.wk[0] + '~' + D.wk[D.wk.length - 1].slice(5) + ', ');
    note.appendChild(link('https://www.genrank.com/ko-kr/q/' + encodeURIComponent(q.s), 'GenRank.com 원문')); slips.appendChild(note);
  }
  slips.addEventListener('click', function (ev) {
    var dr = ev.target.closest('[data-p]');
    if (dr && D) {   // 똑똑
      knocked = +dr.dataset.p; var j = D.days.indexOf(day.value); if (j < 0) return;
      Array.prototype.forEach.call(slips.querySelectorAll('.door'), function (b) { b.classList.remove('knk'); b.classList.toggle('on', b === dr); b.setAttribute('aria-pressed', String(b === dr)); });
      void dr.offsetWidth; dr.classList.add('knk'); if (root.navigator.vibrate) root.navigator.vibrate([25, 90, 25]);
      slips.replaceChild(knockBox(knocked, j), $('knock')); return;
    }
    var t = ev.target.closest('[data-d]');
    if (t && D) { var d = t.dataset.d; day.value = D.days[d]; run(false); var f = slips.querySelector('.week [data-d="' + d + '"]'); if (f) f.focus({ preventScroll: true }); return; }
    var b = ev.target.closest('[data-slip]'); if (!b || !D) return;
    var k = b.dataset.slip.split('-').map(Number), q = curQ(), a = q.a.filter(function (x) { return x[0] === k[0] && x[1] === k[1]; })[0];
    var ex = examples.filter(function (x) { return x.slug === q.s && x.week === D.wk[k[0]] && x.ai === AI[k[1]]; })[0];   // 발췌해 둔 답은 문장까지, 나머지는 장소 이름만
    round = null; txt.value = ex ? ex.text : a[2].map(function (x) { return D.places[x].n; }).join('\n'); who.textContent = AI[k[1]] + (ex ? '의 답' : '의 답에 나온 장소');
    exnote.hidden = false; exnote.textContent = (ex ? '발췌, ' : '') + '측정 주 ' + D.wk[k[0]] + ', '; exnote.appendChild(link('https://www.genrank.com/ko-kr/q/' + encodeURIComponent(q.s), 'GenRank.com 원문'));
    run(true);
  });
  qsel.addEventListener('change', function () { drawSlips(); store({ s: qsel.value, w: D ? D.wk[D.wk.length - 1] : '' }, QKEY); });
  // 지난번에 고른 질문을 그대로 두고, 그사이 새 측정이 들어왔으면 새 줄의 결과를 알린다.
  function drawBack() {
    var v = store(undefined, QKEY), i = D.days.indexOf(day.value), last = D.wk.length - 1; if (!v || !D.qs.some(function (q) { return q.s === v.s; })) return;
    qsel.value = v.s; if (!v.w || v.w >= D.wk[last]) return;
    var q = curQ(), row = { a: q.a.filter(function (a) { return a[0] === last; }) };
    saved.appendChild(el('h2', '', '지난번 고른 질문에 새 답이 들어왔습니다'));
    saved.appendChild(el('p', '', '“' + q.t + '” ' + D.wk[last] + ' 주 답 ' + row.a.length + '건 중 ' + slipHits(D, row, i) + '건에 ' + dayKo(D.days[i]) + ' 쉬는 곳이 있습니다.')); saved.hidden = false;
    store({ s: v.s, w: D.wk[last] }, QKEY);
  }

  // 30일 달력: 날마다 쉬는 곳 수. 누르면 그날로 다시 그린다. (home.py cal_html 과 같은 구조)
  function cal(ps, i, j) {
    var box = el('div', 'cal'), first = (wday(D.days[0]) + 6) % 7, t = todayIdx();
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', '날짜마다 쉬는 곳 수');
    '월화수목금토일'.split('').forEach(function (x) { box.appendChild(el('span', 'wd', x)); });
    for (var n = 0; n < first; n++) box.appendChild(el('span'));
    D.days.forEach(function (d, k) {
      var s = ps.filter(function (p) { return p.c[k] === 1; }).length, m = parts(d), b = el('button', 'd' + (s ? ' shut' : '') + (k === j ? ' best' : '') + (k === i ? ' sel' : ''));
      b.type = 'button'; b.dataset.day = k; b.disabled = k < t; b.setAttribute('aria-pressed', String(k === i));
      b.setAttribute('aria-label', dayKo(d) + ', ' + (s ? s + '곳 쉼' : '쉬는 곳 없음') + (k === j ? ', 권하는 날' : ''));
      b.appendChild(el('b', '', m[2] === 1 || !k ? m[1] + '/' + m[2] : String(m[2]))); b.appendChild(el('i', '', s ? s + '곳 쉼' : k === j ? '추천' : ''));
      box.appendChild(b);
    });
    return box;
  }

  function draw(ps, i, j) {
    var to = j;
    var stay = j !== i && !better(ps, i, j); if (stay) j = i;
    var iso = D.days[i];
    var unk = ps.filter(function (p) { return p.c[i] === null; }).length;
    res.textContent = '';
    var mv = el('h2', 'move'); mv.id = 'res-h';
    if (stay) mv.textContent = (weekend.checked ? '앞으로 30일의 주말' : '앞으로 30일') + ' 가운데 ' + dayKo(iso) + '보다 나은 날은 없습니다.';
    else if (j === i) mv.textContent = dayKo(iso) + '이 ' + (weekend.checked ? '앞으로 30일의 주말' : '앞으로 30일') + ' 가운데 이 일정에 가장 나은 날입니다.';
    else {
      var sj = score(ps, j)[0], lo = lower(ps, i, j);
      mv.appendChild(el('b', '', dayKo(D.days[j])));
      mv.append('로 옮기면 ' + (sj ? '쉬는 곳이 ' + sj + '곳이고' : '쉬는 날로 확인된 곳이 없고') + (lo[2] ? ', 예보로는 ' + lo[0] + '곳이 덜, ' + lo[1] + '곳이 더 몰립니다.' : ' 날짜별 예보는 없습니다.'));
    }
    var row = j !== i ? el('div', 'mv') : res; row.appendChild(mv); if (j !== i) res.appendChild(row);
    if (j !== i) {
      var b = el('button', 'btn', '이날로 바꾸기'); b.type = 'button'; b.id = 'move';
      b.addEventListener('click', function () { var sp = spans(txt.value, D.places); day.value = D.days[j]; drawSlips(); drawScene(txt.value, sp, j); draw(ps, j, j); drawFixed(sp, j); show(); }); row.appendChild(b);
    }
    res.appendChild(cal(ps, i, j));
    var ol = el('ol', 'plan');
    ps.forEach(function (p) {
      var c = p.c[i], li = el('li'), pn = el('p', 'pn'), nb = el('b');
      if (p.u) nb.appendChild(link(p.u, p.n)); else nb.textContent = p.n;
      pn.appendChild(nb);
      var pcr = p.r && p.r[i] !== null ? ' 집중률 ' + p.r[i] + (j !== i && p.r[j] !== null ? ' → ' + p.r[j] : '') : ' 날짜별 예보 없음';
      pn.appendChild(el('span', 'tag ' + (c === 1 ? 'shut' : c === null ? 'unk' : 'open'), c === 1 ? '쉬는 날' : c === null ? '확인 못 함' : p.o ? '휴관일 없음' : '여는 날'));
      pn.appendChild(el('span', 'pc', pcr)); li.appendChild(pn);
      var pt = placeTold(p), pm = el('p', 'pm'), pd = el('p', 'pd'), a;
      if (p.g) { a = link(p.g, pt[0]); a.title = 'GenRank.com에서 ' + p.n + ' 보기'; pm.appendChild(a); } else pm.append(pt[0]);
      pm.append(pt[1]);
      li.appendChild(pm);
      if (p.src) { a = link(p.src, p.t); a.title = '출처: ' + p.by; pd.appendChild(a); if (p.p && c === 1) pd.append(' · ' + p.p); li.appendChild(pd); }
      li.appendChild(link('https://map.naver.com/p/search/' + encodeURIComponent(p.n), '길찾기', 'btn go'));
      ol.appendChild(li);
    });
    var each = el('details', 'all each'); each.open = exnote.hidden || eachOpen; each.appendChild(el('summary', '', ps.length + '곳의 휴관일과 길찾기'));   // 내 답이면 펴 둔다
    each.addEventListener('toggle', function () { eachOpen = each.open && !exnote.hidden; });
    res.appendChild(each); each.appendChild(ol);
    each.appendChild(el('p', 'note', 'GenRank.com은 AI 답 기록, 휴관일은 공식 안내로 갑니다. 집중률' + (j !== i ? '(고른 날 → 권하는 날)' : '') + '은 높을수록 몰립니다.' + (unk ? ' 휴관일을 확인하지 못한 ' + unk + '곳은 가기 전에 직접 확인하세요.' : '')));
    acts.hidden = false; $('kept').hidden = true; $('share').textContent = '일정 보내기'; $('ask').textContent = '1. 되물을 말 복사'; asked.hidden = true; $('card').textContent = '그림 보내기'; cur = { ps: ps, i: i, j: to };
  }

  // 페이지가 어제 만들어졌어도 지난 날짜는 권하지 않는다(한국 시간)
  function todayIdx() {
    var t = new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10), i = 0;
    while (i < D.days.length - 1 && D.days[i] < t) i++;
    return i;
  }

  function show() { (!fixed.hidden ? fixed : scene.hidden ? res : scene).scrollIntoView({ block: 'start', behavior: root.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); }
  function run(scroll, first) {
    if (!D) { waiting = true; say(failed ? '데이터를 불러오지 못했습니다' : '데이터를 불러오는 중입니다', failed ? '입력칸 아래의 다시 불러오기를 눌러 주세요. 붙여 넣은 글은 그대로 있습니다.' : '받는 대로 결과를 보여 줍니다.'); return; }
    if (!first) drawSlips();
    var sp = spans(txt.value, D.places), ps = sp.map(function (x) { return x.p; }), i = D.days.indexOf(day.value);
    if (!txt.value.trim()) { say('붙여 넣은 글이 없습니다', 'AI에게 받은 답을 붙여 넣거나 맨 위 질문의 답을 하나 눌러 보세요.'); }
    else if (!ps.length) {
      say('아는 장소를 찾지 못했습니다', '서울 ' + D.places.length + '곳의 이름만 알아봅니다. 식당이나 다른 지역은 찾지 못합니다.');
      res.appendChild(link(root.HOME_URL + 'places/', '알아보는 장소 보기'));
    } else if (i < 0) say('그 날짜의 예보가 없습니다', dayKo(D.days[0]) + '부터 ' + dayKo(D.days[D.days.length - 1]) + ' 사이에서 골라 주세요.');
    else { var j = bestDay(D.days, ps, weekend.checked, todayIdx()); if (!first) drawScene(txt.value, sp, i); draw(ps, i, j < 0 ? i : j); drawFixed(sp, i); }
    if (scroll) show();
  }

  // 새 답 위에 '무엇이 고쳐졌나'. 장소마다 공식 휴관일과 AI가 적은 요일을 맞춰 본다.
  var KIND = { still: ['또 쉬는 날', 'shut'], new: ['새로 넣었는데 쉬는 날', 'shut'], moved: ['옮긴 날에 쉼', 'shut'], fixed: ['이제 여는 날', 'open'], drop: ['답에서 뺌', 'open'], unk: ['확인 못 함', 'unk'] };
  function drawFixed(sp, i) {
    fixed.textContent = ''; fixed.hidden = true; if (!round) return;
    var ps = sp.map(function (x) { return x.p; }), r = compare(round, ps, i, D.places), v = verdict(r, dayKo(D.days[i])), said = saidDays(txt.value, sp), h = el('h2', '', round.weeks ? '지난주 ' + r.before + '곳, 이번 주 ' + r.after + '곳이 쉽니다' : v[0]), ul = el('ul'), counts = round.h.concat(r.after), bad = [];
    h.id = 'fixed-h'; fixed.appendChild(h);
    fixed.appendChild(el('p', '', round.weeks ? round.weeks + ' ' + dayKo(D.days[i]) + '에 간다고 보고 견줬습니다.' : v[1] + (counts.length > 2 ? ' 답마다 쉬는 곳: ' + counts.join(' → ') : '')));
    r.rows.forEach(function (x) {
      var li = el('li'), w = said[x.p.n] || [], off = x.k !== 'drop' && x.p.w !== null, t = '';
      li.appendChild(el('b', '', x.p.n)); li.appendChild(el('span', 'tag ' + KIND[x.k][1], KIND[x.k][0]));
      if (off && w.length && w.indexOf(x.p.w) < 0) bad.push(x.p.n);
      if (off) t = w.indexOf(x.p.w) >= 0 ? 'AI가 쉬는 요일을 맞게 적음' : w.length ? 'AI는 ' + '월화수목금토일'[w[0]] + '요일에 쉰다고 적음' : '답에서 쉬는 요일을 찾지 못함';
      if (x.k !== 'drop' && x.p.src) { var s = el('small', '', t + (t ? '. 공식 안내: ' : '공식 안내: ')), a = link(x.p.src, x.p.t); s.appendChild(a); li.appendChild(s); }
      ul.appendChild(li);
    });
    fixed.appendChild(ul);
    if (bad.length) fixed.appendChild(el('p', 'bad', '새 답이 쉬는 요일을 틀리게 적은 곳: ' + bad.join(', ')));
    if (r.open) fixed.appendChild(el('p', 'note', '그 밖에 ' + r.open + '곳은 쉬는 날이 아닙니다.'));
    if (r.after && !round.weeks) { var b = el('button', 'btn', '또 되묻기'); b.type = 'button'; b.addEventListener('click', function () { ask(b); }); fixed.appendChild(b); }
    fixed.hidden = false;
  }
  function askNote(t) { asked.textContent = t; asked.hidden = !t; if (t) $('again').open = true; }
  // 되물을 말을 복사하고, 돌아와서 견줄 장소 이름과 날짜만 이 브라우저에 둔다.
  function ask(b) {
    if (!cur) return;
    var t = askText(cur.ps, D.days, cur.i, cur.j), off = cur.ps.filter(function (p) { return p.c[cur.i] === 1; }).map(function (p) { return p.n; }), move = cur.j !== cur.i && better(cur.ps, cur.i, cur.j);
    var v = { d: D.days[cur.i], q: D.days[move ? cur.j : cur.i], n: cur.ps.map(function (p) { return p.n; }), s: off, h: (round && !round.weeks ? round.h : []).concat(off.length), t: t };
    root.navigator.clipboard.writeText(t).then(function () {
      b.textContent = '복사했습니다'; var ok = store(v, ASK); if (!ok) asking = v;
      askNote('쓰던 AI에 붙여 보내고, 새 답을 복사해 돌아와 "새 답 붙여넣기"를 누르세요.' + (ok ? ' 창을 닫아도 이어집니다.' : ''));
    }, function () { b.textContent = '복사하지 못했습니다'; });
  }
  var asking = null;
  function useNew(t) {
    var v = store(undefined, ASK) || asking;
    if (!v || !Array.isArray(v.s) || !Array.isArray(v.n) || !Array.isArray(v.h)) { askNote('먼저 "되물을 말 복사"를 눌러 AI에게 물어보세요.'); return; }
    if (!t.trim()) { askNote('복사한 글이 없습니다. AI의 새 답을 복사한 뒤 다시 눌러 주세요.'); return; }
    if (t.trim() === v.t) { askNote('되물은 말이 아직 복사돼 있습니다. AI에 보내고 받은 답을 복사해 오세요.'); return; }
    askNote(''); round = v; txt.value = t.slice(0, 20000); exnote.hidden = true; who.textContent = 'AI의 새 답';
    var d = findDay(txt.value, D.days, v.q); if (D.days.indexOf(d) >= todayIdx()) day.value = d;
    run(true);
  }
  function pasteNew() {
    if (!D) { askNote('휴관일을 받는 중입니다. 잠시 뒤 다시 눌러 주세요.'); return; }
    if (!store(undefined, ASK) && !asking) { useNew(''); return; }
    var no = function () { round = store(undefined, ASK) || asking; day.value = round.q; txt.value = ''; who.textContent = 'AI의 새 답'; exnote.hidden = true; txt.focus(); tell('브라우저가 붙여넣기를 막았습니다. 새 답을 입력칸에 붙여 넣고 아래 단추를 누르면 견줘 봅니다.'); };
    if (!root.navigator.clipboard || !root.navigator.clipboard.readText) { no(); return; }
    root.navigator.clipboard.readText().then(useNew, no);
  }
  $('newans').addEventListener('click', pasteNew);
  // GenRank.com 에 있는 같은 질문의 두 주치 답으로 해 보기
  $('weeks').addEventListener('click', function () {
    if (!D) { askNote('휴관일을 받는 중입니다. 잠시 뒤 다시 눌러 주세요.'); return; }
    var x = JSON.parse($('weekly').textContent), i = D.days.indexOf(day.defaultValue), old = find(x.old.text, D.places); if (i < todayIdx()) i = todayIdx();
    round = { weeks: x.ai + '에게 “' + x.q + '”라고 물은 답입니다(측정 주 ' + x.old.week + ', ' + x.new.week + ').', n: old.map(function (p) { return p.n; }), s: old.filter(function (p) { return p.c[i] === 1; }).map(function (p) { return p.n; }), h: [] };
    txt.value = x.new.text; day.value = D.days[i]; who.textContent = x.ai + '의 이번 주 답'; exnote.hidden = false; exnote.textContent = '발췌, 측정 주 ' + x.new.week + ', ';
    exnote.appendChild(link('https://www.genrank.com/ko-kr/q/' + encodeURIComponent(x.slug), 'GenRank.com 원문')); run(true);
  });

  res.addEventListener('click', function (ev) {
    var b = ev.target.closest('[data-day]'); if (!b || !D) return;
    var k = b.dataset.day; day.value = D.days[k]; run(false);
    var n = res.querySelector('[data-day="' + k + '"]'); if (n) n.focus({ preventScroll: true });
  });
  $('paste').addEventListener('click', function () {
    var no = function () { txt.select(); tell('브라우저가 붙여넣기를 막았습니다. 입력칸에 직접 붙여 넣어 주세요.'); };
    if (!root.navigator.clipboard || !root.navigator.clipboard.readText) { no(); return; }
    root.navigator.clipboard.readText().then(function (t) {
      if (!t.trim()) { tell('복사한 글이 없습니다. AI 답을 복사한 뒤 다시 눌러 주세요.'); return; }
      tell(''); round = null; txt.value = t.slice(0, 20000); exnote.hidden = true; who.textContent = '붙여 넣은 글'; run(true);
    }, no);
  });
  form.addEventListener('submit', function (ev) { ev.preventDefault(); run(true); });
  day.addEventListener('change', function () { run(false); });
  weekend.addEventListener('change', function () { run(false); });
  txt.addEventListener('input', function () { exnote.hidden = true; who.textContent = '붙여 넣은 글'; });

  function summary() {
    var iso = D.days[cur.i], shut = cur.ps.filter(function (p) { return p.c[cur.i] === 1; }).map(function (p) { return p.n; });
    return dayKo(iso) + ' 서울 나들이\n' + cur.ps.map(function (p) { return p.n; }).join(', ') + (shut.length ? '\n이날 쉬는 곳: ' + shut.join(', ') : '');
  }
  // 받는 사람은 장소 번호와 날짜만 담긴 주소를 연다. # 뒤는 서버로 보내지지 않고, 붙여 넣은 글은 넣지 않는다.
  function shareUrl() { return root.HOME_URL + '#d=' + D.days[cur.i] + '&p=' + cur.ps.map(function (p) { return encodeURIComponent(p.n); }).join('.'); }
  $('ics').addEventListener('click', function () {
    if (!cur) return;
    var stamp = new Date().toISOString().replace(/[-:]/g, '').slice(0, 15) + 'Z', a = el('a');
    a.href = URL.createObjectURL(new Blob([ics(D.days[cur.i], '서울 나들이: ' + cur.ps.map(function (p) { return p.n; }).slice(0, 3).join(', '), summary() + '\n출처: GenRank.com, 한국관광공사', root.HOME_URL, stamp)], { type: 'text/calendar' }));
    a.download = '서울나들이-' + D.days[cur.i] + '.ics'; a.click();
  });
  $('share').addEventListener('click', function () {
    if (!cur) return;
    var b = this, t = summary(), u = shareUrl();
    if (root.navigator.share) { root.navigator.share({ title: '서울 나들이 일정', text: t, url: u }).catch(function () {}); return; }
    root.navigator.clipboard.writeText(t + '\n' + u).then(function () { b.textContent = '복사했습니다'; }, function () { b.textContent = '복사하지 못했습니다'; });
  });

  $('ask').addEventListener('click', function () {
    ask(this);
  });
  // 도장 찍힌 결과를 그림으로. 장소 이름과 날짜만 그리고 붙여 넣은 글은 넣지 않는다.
  function drawCard(ps, i) {
    var c = el('canvas'), g = c.getContext('2d'), css = root.getComputedStyle(doc.documentElement), v = function (n) { return css.getPropertyValue(n).trim(); }, F = 'px "Pretendard Variable", Pretendard, "Malgun Gothic", sans-serif';
    var off = ps.filter(function (p) { return p.c[i] === 1; }), list = off.concat(ps.filter(function (p) { return p.c[i] !== 1; })).slice(0, 6), iso = dayKo(D.days[i]), y = 390, w = told(ps, D.weeks);
    function put(t, x, yy, size, color, weight) { g.fillStyle = color; g.font = (weight || 800) + ' ' + size + F; while (g.measureText(t).width > 1080 - x - 80 && size > 24) { size -= 2; g.font = (weight || 800) + ' ' + size + F; } g.fillText(t, x, yy); }
    c.width = 1080; c.height = 1350; g.fillStyle = v('--paper'); g.fillRect(0, 0, 1080, 1350);
    put('AI가 추천한 서울, 그날 문 여나요?', 80, 120, 40, v('--ink'));
    put(iso + '에 가면', 80, 225, 68, v('--ink')); put(off.length ? ps.length + '곳 가운데 ' + off.length + '곳이 쉽니다' : '쉬는 날로 확인된 곳은 없습니다', 80, 315, 76, off.length ? v('--l3') : v('--ink'));
    g.fillStyle = v('--ink'); g.fillRect(80, 355, 920, 4);
    var step = Math.min(170, 750 / (list.length + (ps.length > 6 ? .6 : 0)));
    list.forEach(function (p, k) {
      var shut = p.c[i] === 1; put(p.n, 80, y + step / 2 + 18, 50, shut ? v('--l3') : v('--ink'));
      if (shut) {
        g.save(); g.translate(885, y + step / 2); if (step < 150) g.scale(.82, .82); g.rotate((k % 2 ? 4 : -6) * Math.PI / 180); g.fillStyle = v('--paper'); g.fillRect(-122, -48, 244, 96);
        g.strokeStyle = v('--l3'); g.lineWidth = 6; g.strokeRect(-112, -40, 224, 80); g.lineWidth = 2; g.strokeRect(-120, -48, 240, 96);
        g.textAlign = 'center'; g.fillStyle = v('--l3'); g.font = '800 48' + F; g.fillText('쉽니다', 0, 17); g.restore();
      }
      y += step;
    });
    if (ps.length > 6) put('그 밖에 ' + (ps.length - 6) + '곳', 80, y + 40, 34, v('--soft'), 600);
    g.fillStyle = v('--ink'); g.fillRect(80, 1165, 920, 4);
    if (w) put(w.join(''), 80, 1222, 32, v('--ink'), 600);
    put('붐빔예보  wevva.github.io/bumbim', 80, 1272, 30, v('--ink'), 700); put('출처: GenRank.com, 각 기관 공식 휴관 안내', 80, 1312, 24, v('--soft'), 500);
    return c;
  }
  $('card').addEventListener('click', function () {
    if (!cur) return; var b = this, name = '서울나들이-' + D.days[cur.i] + '.png';
    drawCard(cur.ps, cur.i).toBlob(function (blob) {
      var f = root.File ? new File([blob], name, { type: 'image/png' }) : null;
      if (f && root.navigator.canShare && root.navigator.canShare({ files: [f] })) { root.navigator.share({ files: [f], title: '서울 나들이' }).catch(function () {}); return; }
      var a = el('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click(); b.textContent = '그림을 저장했습니다';
    }, 'image/png');
  });

  function fromHash() {
    var qm = /^#q=([\w-]+)$/.exec(root.location.hash);   // 질문 페이지에서 넘어온 주소
    if (qm && D.qs.some(function (q) { return q.s === qm[1]; })) { qsel.value = qm[1]; return; }
    var m = /^#d=(\d{4}-\d\d-\d\d)&p=(.+)$/.exec(root.location.hash); if (!m) return;
    var names = m[2].split('.').map(function (x) { try { return decodeURIComponent(x); } catch (err) { return ''; } });
    var ok = D.places.filter(function (p) { return names.indexOf(p.n) >= 0; }); if (!ok.length) return;
    txt.value = names.filter(function (n) { return ok.some(function (p) { return p.n === n; }); }).join(', '); day.value = m[1]; exnote.hidden = true; who.textContent = '받은 일정'; run(false);
  }

  // 저장한 일정: 이 브라우저에 날짜, 장소 이름, 그때의 집중률과 휴관만 둔다. 붙여 넣은 글은 저장하지 않는다.
  var KEY = 'bumbim.plan';
  function store(v, key) { key = key || KEY; try { if (v === undefined) return JSON.parse(root.localStorage.getItem(key)); if (v) root.localStorage.setItem(key, JSON.stringify(v)); else root.localStorage.removeItem(key); return true; } catch (err) { return null; } }
  // 되묻고 창을 닫았다가 다시 열었을 때 맨 위에서 이어 하기
  function drawAsked() {
    var v = store(undefined, ASK); if (!v) return;
    if (!Array.isArray(v.s) || !Array.isArray(v.n) || !Array.isArray(v.h) || D.days.indexOf(v.q) < todayIdx()) { store(null, ASK); return; }
    saved.appendChild(el('h2', '', 'AI에게 되물은 일정')); saved.appendChild(el('p', '', dayKo(v.d) + (v.s.length ? '에 쉬는 곳: ' + v.s.join(', ') : ', ' + v.n.join(', '))));
    var o = el('button', 'btn', '새 답 붙여넣기'), x = el('button', 'btn', '지우기'); o.type = x.type = 'button';
    o.addEventListener('click', pasteNew); x.addEventListener('click', function () { store(null, ASK); drawSaved(); });
    saved.appendChild(o); saved.appendChild(x); saved.hidden = false;
  }
  function drawSaved() {
    var sv = store(); saved.textContent = ''; saved.hidden = true; if (D) drawAsked();
    if (!sv || !Array.isArray(sv.p) || !D) return;
    var ch = changes(sv, D);
    if (ch === null || D.days.indexOf(sv.d) < todayIdx()) { store(null); return; }   // 지난 일정
    saved.appendChild(el('h2', '', '저장한 일정 ' + dayKo(sv.d) + (ch.length ? ', 바뀐 것 ' + ch.length + '개' : ', 바뀐 것 없음')));
    saved.appendChild(el('p', '', sv.p.map(function (o) { return o.n; }).join(', ') + ' (' + dayKo(sv.t) + ' 저장)'));
    if (ch.length) { var ul = el('ul'); ch.forEach(function (c) { ul.appendChild(el('li', '', c)); }); saved.appendChild(ul); }
    var o = el('button', 'btn', '일정 열기'), x = el('button', 'btn', '지우기'); o.type = x.type = 'button';
    o.addEventListener('click', function () { round = null; txt.value = sv.p.map(function (q) { return q.n; }).join(', '); day.value = sv.d; exnote.hidden = true; who.textContent = '저장한 일정'; run(true); });
    x.addEventListener('click', function () { store(null); drawSaved(); });
    saved.appendChild(o); saved.appendChild(x); saved.hidden = false;
  }
  $('keep').addEventListener('click', function () {
    if (!cur) return;
    var ok = store({ d: D.days[cur.i], t: new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10), p: cur.ps.map(function (p) { return { n: p.n, c: p.c[cur.i], r: p.r ? p.r[cur.i] : null }; }) });
    $('kept').textContent = ok ? '이 브라우저에 저장했습니다. 다시 열면 휴관일과 집중률이 바뀌었는지 맨 위에 보여 줍니다.' : '이 브라우저에는 저장할 수 없습니다.'; $('kept').hidden = false;
  });
  // 자료 받기, 느림·실패 안내, 다시 불러오기는 build.py 의 LOAD_JS(첫 HTML 안)
  function tell(t) { root.bumbimTell(net, t); }
  root.bumbimLoad(root.PLAN_URL, net, function (state) {
    failed = state === 'failed'; if (failed && waiting) run(false);
  }, function (d) {
    D = d; Array.prototype.forEach.call(slips.querySelectorAll('[data-slip]'), function (b) { doors.at[b.dataset.slip] = b.classList.contains('shut'); }); doors.q = qsel.querySelector('[selected]').value; shown = { q: doors.q, at: {} }; Array.prototype.forEach.call(slips.querySelectorAll('.door'), function (b) { shown.at[b.dataset.p] = b.className.split(' ')[1]; if (b.classList.contains('on')) knocked = +b.dataset.p; }); drawFresh(); drawSaved(); drawBack(); if (root.location.hash) fromHash(); if (qsel.value !== qsel.querySelector('[selected]').value) drawSlips();
    if (!cur) run(false, !waiting && txt.value === txt.defaultValue && day.value === day.defaultValue);
  });
})(typeof window !== 'undefined' ? window : this);
