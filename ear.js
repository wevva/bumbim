/* 진짜 전화처럼: 벨이 울릴 때 휴대폰을 귀에 대면 받고, 통화 중에 엎으면 끊는다. 귀에 대고 있는 동안에는 뺨이 단추를 누르지 않게 터치를 막는다.
   기울기 센서 값은 이 화면에서만 쓰고 저장하거나 보내지 않는다. 센서가 없거나 막혀 있으면 아무 일도 하지 않고 단추가 그대로 남는다.
   아이폰은 센서를 쓰려면 따로 허락 창을 띄워야 해서 단추로만 받는다. */
(function (root) {
  var R = Math.PI / 180, off = null;
  function pose(ev) {   // 화면이 바라보는 쪽(n)과 휴대폰 위쪽(top)이 하늘을 향한 정도
    var a = ev.alpha * R, b = ev.beta * R, g = ev.gamma * R;
    return { x: Math.cos(a) * Math.sin(g) + Math.sin(a) * Math.sin(b) * Math.cos(g), y: Math.sin(a) * Math.sin(g) - Math.cos(a) * Math.sin(b) * Math.cos(g), z: Math.cos(b) * Math.cos(g), top: Math.sin(b) };
  }
  function turn(p, q) { var d = Math.abs(Math.atan2(p.y, p.x) - Math.atan2(q.y, q.x)) / R; return d > 180 ? 360 - d : d; }
  function listen(box) {
    if (off) off();
    var E = root.DeviceOrientationEvent; if (!E || typeof E.requestPermission === 'function') return;
    var t0 = Date.now(), look = null, ear = 0, down = 0, flip = null, cheek = 0;
    function free() { clearTimeout(cheek); cheek = 0; if (box.style.pointerEvents) box.style.pointerEvents = ''; }
    function stop() { free(); root.removeEventListener('deviceorientation', on); if (off === stop) off = null; }
    function on(ev) {
      var s = box.firstElementChild, now = Date.now(); if (!s || !s.classList.contains('full')) { stop(); return; }
      if (ev.alpha === null || ev.beta === null || ev.gamma === null) return;
      var p = pose(ev), ringing = s.classList.contains('ring'); if (flip === null) flip = p.z > 0;   // 누워서 올려다보는 사람은 엎기로 끊지 않는다
      if (p.z > .3 && p.z < .97 && p.top > .1 && (!look || turn(p, look) < 35)) look = p;   // 화면을 보고 있는 자세
      if (ringing && look && !s.dataset.ear) { s.dataset.ear = '1'; s.querySelector('.ct').textContent = '전화가 왔어요. 귀에 대면 받아요'; }
      if (now - t0 < 900) return;
      var at = look && Math.abs(p.z) < .5 && p.top > .3 && turn(p, look) > 50;
      if (at && !ringing) { clearTimeout(cheek); box.style.pointerEvents = 'none'; cheek = setTimeout(free, 600); } else if (cheek) free();   // 센서 값이 끊겨도 0.6초 뒤에는 다시 눌린다
      if (ringing && at) { ear = ear || now; if (now - ear > 300) { ear = 0; s.querySelector('[data-c=take]').click(); return; } } else ear = 0;
      if (flip && p.z < -.75) { down = down || now; if (now - down > 450) { stop(); s.querySelector('[data-c=end]').click(); } } else down = 0;
    }
    off = stop; root.addEventListener('deviceorientation', on);
  }
  root.bumbimEar = listen;
})(window);
