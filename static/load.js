// 자료(plan.json) 받기와 화면 안내. 문구는 첫 HTML의 #net 에 적혀 있다(data-slow, data-fail).
//   3초가 넘으면   → "연결이 느려 조금 걸립니다"
//   15초, 오류, 끊김 → "받지 못했습니다" + [다시 불러오기]
//   받고 나면      → 안내를 지우고 결과를 보여 준다
// 붙여 넣은 글은 보내지 않는다. 받는 파일은 plan.json 하나다.
(function (root) {
  var SLOW_MS = 3000, STOP_MS = 15000;

  // #net 에 안내를 적는다. retry 가 있으면 다시 불러오기 단추를 붙인다.
  root.bumbimTell = function (net, text, retry) {
    net.textContent = text;
    net.hidden = !text;
    if (!retry) return;
    var b = net.ownerDocument.createElement('button');
    b.type = 'button'; b.id = 'retry'; b.className = 'btn'; b.textContent = '다시 불러오기';
    b.addEventListener('click', retry);
    net.appendChild(b);
  };

  // onState('loading' | 'failed'), onData(자료)
  root.bumbimLoad = function load(url, net, onState, onData) {
    var ac = root.AbortController ? new AbortController() : null, tell = root.bumbimTell;
    var slow = setTimeout(function () { tell(net, net.dataset.slow); }, SLOW_MS);
    var stop = setTimeout(function () { if (ac) ac.abort(); }, STOP_MS);
    function end() { clearTimeout(slow); clearTimeout(stop); }
    tell(net, ''); onState('loading');
    fetch(url, ac ? { signal: ac.signal } : {}).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (d) {
      if (!d.places || !d.places.length) throw new Error('빈 자료');
      end(); tell(net, ''); return d;
    }).catch(function () {
      end(); tell(net, net.dataset.fail, function () { load(url, net, onState, onData); }); onState('failed');
    }).then(function (d) { if (d) onData(d); });
  };
})(window);
