/* Prisgjett – forbindelsen mellom telefonene i et rom (WebRTC via PeerJS).
   Verten eier spillet. De andre sender bare navn og gjetning, og får tilbake det de skal vise.
   Meldingstjenesten til PeerJS kobler enhetene sammen; selve spillet går direkte mellom dem når nettet tillater det.
   Denne filen kjenner ikke spillereglene – de ligger i app.js. */
'use strict';
(() => {
  const PREFIKS = 'prisgjett-no-';
  const TEGN = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';   // uten I, O, 0 og 1, som er lette å forveksle
  const PULS = 4000, STILLE = 13000, NYTT_FORSOK = 2000;

  const lastet = {};
  const last = src => (lastet[src] ||= new Promise((ok, feil) => {
    const s = document.createElement('script');
    s.src = src; s.onload = ok;
    s.onerror = () => { delete lastet[src]; s.remove(); feil(new Error('Fikk ikke lastet ' + src)); };
    document.head.append(s);
  }));

  const nyKode = () => [...crypto.getRandomValues(new Uint8Array(5))].map(b => TEGN[b % TEGN.length]).join('');
  const rensKode = s => String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 5);
  const valg = () => ({ debug: 0, ...(window.PRISGJETT_SIGNAL || {}) });   // testene bruker en lokal meldingstjeneste
  const send = (c, m) => { try { if (c?.open) c.send(JSON.stringify(m)); } catch { /* forbindelsen forsvant */ } };
  const les = d => { try { const m = JSON.parse(d); return m && typeof m === 'object' ? m : null; } catch { return null; } };

  /** Åpner et rom. cb: status(tekstnøkkel), melding(conn, m), lukket(conn), opptatt() */
  function vert(kode, cb) {
    let peer, stoppet = false, timer;
    const alle = new Set();
    const igjen = () => { clearTimeout(timer); if (!stoppet) timer = setTimeout(start, NYTT_FORSOK); };
    async function start() {
      try { await last('bibliotek/peerjs.min.js'); } catch { cb.status('uten-nett'); return igjen(); }
      if (stoppet) return;
      peer?.destroy();
      const p = peer = new window.Peer(PREFIKS + kode, valg());
      p.on('open', () => cb.status('aapent'));
      p.on('connection', c => {
        alle.add(c);
        c.on('data', d => { const m = les(d); if (m) cb.melding(c, m); });
        const bort = () => { if (alle.delete(c)) cb.lukket(c); };
        c.on('close', bort); c.on('error', bort);
      });
      // Mistet meldingstjenesten: de som er inne spiller videre, men nye kommer ikke inn før vi er tilbake
      p.on('disconnected', () => { if (!stoppet && !p.destroyed && p === peer) setTimeout(() => { if (!stoppet && p === peer && p.disconnected && !p.destroyed) p.reconnect(); }, NYTT_FORSOK); });
      p.on('error', e => {
        if (stoppet || p !== peer) return;
        if (e.type === 'unavailable-id') { cb.opptatt(); return igjen(); }
        if (['network', 'server-error', 'socket-error', 'socket-closed'].includes(e.type)) { cb.status('uten-nett'); if (p.destroyed) igjen(); }
      });
    }
    const puls = setInterval(() => alle.forEach(c => send(c, { t: 'puls' })), PULS);
    start();
    return {
      send,
      kast(c, m) { send(c, m); setTimeout(() => c.close(), 300); },
      stopp() { stoppet = true; clearInterval(puls); clearTimeout(timer); alle.forEach(c => send(c, { t: 'slutt' })); setTimeout(() => peer?.destroy(), 300); },
      slipp() { peer?.destroy(); },      // siden lukkes: gi slipp på romkoden med en gang
      vekk() { if (!stoppet && (!peer || peer.destroyed)) start(); },
    };
  }

  /** Kobler til et rom og prøver på nytt til stopp() kalles. cb: status(tekstnøkkel), aapen(), melding(m) */
  function gjest(kode, cb) {
    let peer, conn, stoppet = false, timer, sist = 0;
    const igjen = () => { clearTimeout(timer); if (!stoppet) timer = setTimeout(start, NYTT_FORSOK); };
    async function start() {
      clearTimeout(timer);
      try { await last('bibliotek/peerjs.min.js'); } catch { cb.status('uten-nett'); return igjen(); }
      if (stoppet) return;
      const gammel = peer; peer = conn = null; gammel?.destroy();
      sist = Date.now();
      const p = peer = new window.Peer(valg());
      const na = () => !stoppet && p === peer;
      p.on('open', () => {
        if (!na()) return;
        const c = conn = p.connect(PREFIKS + kode, { reliable: true });
        c.on('open', () => { if (na()) { sist = Date.now(); cb.aapen(); } });
        c.on('data', d => { if (!na()) return; sist = Date.now(); const m = les(d); if (m && m.t !== 'puls') cb.melding(m); });
        c.on('close', () => { if (na()) { cb.status('brutt'); igjen(); } });
      });
      p.on('error', e => { if (na()) { cb.status(e.type === 'peer-unavailable' ? 'finnes-ikke' : 'brutt'); igjen(); } });
    }
    const vakt = setInterval(() => { if (Date.now() - sist > STILLE) { cb.status('brutt'); start(); } }, 2000);
    start();
    return {
      send: m => send(conn, m),
      stopp() { stoppet = true; clearInterval(vakt); clearTimeout(timer); setTimeout(() => peer?.destroy(), 200); },
      slipp() { peer?.destroy(); },
      vekk() { if (!stoppet && !conn?.open) start(); },
    };
  }

  /** QR-kode som SVG. */
  async function qr(tekst) {
    await last('bibliotek/qrcode.js');
    const q = window.qrcode(0, 'M');
    q.addData(tekst); q.make();
    return q.createSvgTag({ cellSize: 4, margin: 8, scalable: true });
  }

  // Skjermen skal ikke slukke mens rommet er åpent – da sovner forbindelsen
  let laas = null, holdVaken = false;
  async function vaken(paa) {
    holdVaken = paa;
    try {
      if (paa && !laas && document.visibilityState === 'visible') { laas = await navigator.wakeLock.request('screen'); laas.addEventListener('release', () => { laas = null; }); }
      if (!holdVaken) { await laas?.release(); laas = null; }
    } catch { /* støttes ikke */ }
  }
  document.addEventListener('visibilitychange', () => { if (holdVaken) vaken(true); });

  window.rom = { vert, gjest, qr, nyKode, rensKode, vaken };
})();
