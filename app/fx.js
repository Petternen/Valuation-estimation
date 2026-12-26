/* Konfetti på ett lerret over hele skjermen. */
'use strict';
window.fx = (() => {
  const cv = document.getElementById('fx');
  const g = cv.getContext('2d');
  // Temaets egne farger, lest når konfettien slippes
  const farger = () => { const s = getComputedStyle(document.documentElement); return ['--primary', '--pink', '--yellow', '--green'].map(v => s.getPropertyValue(v).trim()); };
  const redusert = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const velg = a => a[Math.floor(Math.random() * a.length)];
  let deler = [], kjorer = false, dpr = 1;

  function storrelse() {
    dpr = Math.min(2, devicePixelRatio || 1);
    cv.width = innerWidth * dpr; cv.height = innerHeight * dpr;
  }
  storrelse();
  addEventListener('resize', storrelse);

  function sloyfe() {
    if (kjorer) return;
    kjorer = true;
    const steg = () => {
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, innerWidth, innerHeight);
      deler = deler.filter(p => p.liv > 0 && p.y < innerHeight + 40);
      for (const p of deler) {
        p.vx *= p.drag; p.vy = p.vy * p.drag + p.tyngde; p.x += p.vx; p.y += p.vy; p.rot += p.vr; p.liv--;
        g.save(); g.translate(p.x, p.y); g.rotate(p.rot);
        g.globalAlpha = Math.min(1, p.liv / 30); g.fillStyle = p.farge;
        g.fillRect(-p.str / 2, -p.str / 4, p.str, p.str / 2);
        g.restore();
      }
      if (deler.length) requestAnimationFrame(steg);
      else { kjorer = false; g.clearRect(0, 0, innerWidth, innerHeight); }
    };
    requestAnimationFrame(steg);
  }

  function konfetti(n = 140) {
    if (redusert) n = 30;
    const f = farger();
    for (let i = 0; i < n; i++) {
      deler.push({ x: Math.random() * innerWidth, y: -20 - Math.random() * innerHeight * 0.4, vx: (Math.random() - 0.5) * 3,
        vy: 2 + Math.random() * 3, tyngde: 0.05, drag: 0.99, rot: Math.random() * 6, vr: (Math.random() - 0.5) * 0.3,
        str: 8 + Math.random() * 8, farge: velg(f), liv: 220 });
    }
    sloyfe();
  }

  // Stjernene bak temaet «Stjernehimmel» (skjult i de andre temaene)
  const sky = document.querySelector('.sky');
  if (sky) for (let i = 0; i < 18; i++) {
    const s = document.createElement('i');
    s.style.cssText = `left:${Math.random() * 100}%;top:${Math.random() * 100}%;--s:${0.6 + Math.random() * 1.6};animation-delay:${-Math.random() * 3.2}s`;
    sky.appendChild(s);
  }

  return { konfetti };
})();
