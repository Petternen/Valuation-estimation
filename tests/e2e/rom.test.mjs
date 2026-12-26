// Flere telefoner i samme rom. Bruker en lokal meldingstjeneste, ikke PeerJS sin.
import { test, before, after, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { fork } from 'node:child_process';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';
import { startServer, closeBrowser, closeContexts, newPage, leggTil, gjettAlle, tilstand, fasit, noHScroll, devices } from './helpers.mjs';

let srv, base, signal, port;
before(async () => {
  srv = await startServer(); base = srv.url;
  signal = fork(fileURLToPath(new URL('meldingstjeneste.cjs', import.meta.url)));
  [port] = await once(signal, 'message');
});
afterEach(closeContexts);
after(async () => { await closeBrowser(); srv.server.close(); signal.kill(); });

const side = (opt = {}) => newPage(base, { ...opt, signal: { host: '127.0.0.1', port, path: '/', secure: false, config: { iceServers: [] } } });
async function aapne(page) {
  await page.click('[data-act=aapne-rom]');
  await page.waitForSelector('#rom-qr svg');
  await page.waitForFunction(() => !document.querySelector('#rom-spillere').textContent.includes('Åpner'));
  return (await page.textContent('.rom-kode')).trim();
}
async function bliMed(kode, navn, opt = { device: devices['iPhone SE'] }) {
  const p = await side({ ...opt, path: '#/bli-med/' + kode });
  await p.fill('#rom-navn', navn);
  await p.press('#rom-navn', 'Enter');
  return p;
}
const venterPaaStart = p => p.waitForSelector('text=Du er med');

test('helt spill på tre telefoner: alle gjetter samtidig, prisen vises av seg selv', async () => {
  const vert = await side();
  await leggTil(vert, 'Kari');
  const kode = await aapne(vert);
  assert.match(kode, /^[A-Z2-9]{5}$/);
  const [ola, per] = await Promise.all([bliMed(kode, 'Ola'), bliMed(kode, 'Per')]);
  await Promise.all([venterPaaStart(ola), venterPaaStart(per)]);
  assert.ok(await noHScroll(ola), 'venteskjerm');
  assert.equal((await ola.locator('.rom-merke').boundingBox()).width, 72, 'logoen fyller ikke venteskjermen');
  await vert.click('[data-act=start]');
  await Promise.all([ola, per].map(p => p.waitForSelector('#gjett-inp')));
  const f = await fasit(vert);
  assert.equal(await ola.textContent('.produkt-hode h1'), await vert.textContent('.produkt-hode h1'), 'samme vare');
  assert.ok(await noHScroll(ola), 'gjetting');

  // Verten skriver mens Ola låser inn: tallet til verten blir stående
  await vert.fill('#gjett-inp', '12');
  await gjettAlle(ola, f);
  await ola.waitForSelector('text=Låst inn');
  await vert.waitForSelector('.levert .ja:has-text("Ola")');
  assert.equal(await vert.inputValue('#gjett-inp'), '12');
  await gjettAlle(vert, f + 300);
  await vert.waitForSelector('text=Venter på Per');
  await gjettAlle(per, f * 3);

  await Promise.all([vert, ola, per].map(p => p.waitForSelector('.fasit')));
  for (const p of [vert, ola, per]) assert.match(await p.textContent('.resultatkort h2'), /Ola vinner runden/);
  assert.equal(await ola.locator('[data-act=neste], [data-act=ferdig], [data-act=en-til]').count(), 0, 'bare verten styrer');
  await vert.click('#hoved');
  await Promise.all([ola, per].map(p => p.waitForSelector('.seier h1:has-text("Ola vinner")')));
  assert.ok(await noHScroll(per), 'resultat');

  // Spill igjen tar med alle uten ny skanning
  await vert.click('[data-act=spill-igjen]');
  await Promise.all([ola, per].map(p => p.waitForSelector('#gjett-inp')));
  assert.deepEqual((await tilstand(vert)).spillere.map(s => s.navn).sort(), ['Kari', 'Ola', 'Per']);
  for (const p of [vert, ola, per]) assert.deepEqual(p.errors, []);
});

test('prisen sendes ikke til telefonene før fasiten', async () => {
  const vert = await side(), kode = await aapne(vert);
  await vert.evaluate(() => { window.__sendt = []; const s = window.Peer && JSON.stringify; JSON.stringify = (...a) => { const t = s(...a); if (a[0]?.t === 'tilstand') window.__sendt.push(t); return t; }; });
  const ola = await bliMed(kode, 'Ola');
  await venterPaaStart(ola);
  await vert.click('[data-act=start]');
  await ola.waitForSelector('#gjett-inp');
  const gjettMeldinger = await vert.evaluate(() => window.__sendt.filter(t => t.includes('"fase":"gjett"')));
  assert.ok(gjettMeldinger.length);
  for (const m of gjettMeldinger) assert.ok(!/"(totalpris|pris|url|prisjakt_url)":/.test(m), m);
});

test('omlasting: gjest og vert kommer tilbake i samme spill', async () => {
  const vert = await side();
  await leggTil(vert, 'Kari');
  const kode = await aapne(vert);
  const ola = await bliMed(kode, 'Ola');
  await venterPaaStart(ola);
  await vert.click('[data-act=start]');
  await ola.waitForSelector('#gjett-inp');
  await ola.reload();
  await ola.waitForSelector('#gjett-inp');
  await vert.reload();
  await vert.waitForSelector('#gjett-inp');
  await gjettAlle(vert, 500);
  await ola.waitForSelector('.levert .ja:has-text("Kari")', { timeout: 25000 });
  await gjettAlle(ola, 900);
  await Promise.all([vert, ola].map(p => p.waitForSelector('.fasit')));
  assert.equal((await tilstand(vert)).spillere.length, 2);
});

test('opptatt navn avvises, verten kan fjerne spillere og vise prisen uten dem som mangler', async () => {
  const vert = await side();
  await leggTil(vert, 'Kari');
  const kode = await aapne(vert);
  const ola = await bliMed(kode, 'kari');
  await ola.waitForSelector('#rom-feil:has-text("allerede med")');
  await ola.fill('#rom-navn', 'Ola'); await ola.press('#rom-navn', 'Enter');
  await venterPaaStart(ola);
  const per = await bliMed(kode, 'Per');
  await venterPaaStart(per);
  await vert.click('[data-act=kast-ut][data-navn=Per]');
  await per.waitForSelector('#rom-feil:has-text("fjernet deg")');
  await vert.click('[data-act=start]');
  await gjettAlle(vert, 1000);
  await vert.click('[data-act=uten-dem]');
  await Promise.all([vert, ola].map(p => p.waitForSelector('.fasit')));
  assert.equal(await vert.locator('.rangering li').count(), 1);
  await vert.click('[data-act=en-til]');
  await ola.waitForSelector('#gjett-inp');   // Ola er fortsatt tilkoblet og er med i neste runde
});

test('angre stopper den automatiske visningen, og gjelder bare gjetninger på egen skjerm', async () => {
  const vert = await side();
  await leggTil(vert, 'Kari');
  const kode = await aapne(vert), ola = await bliMed(kode, 'Ola');
  await venterPaaStart(ola);
  await vert.click('[data-act=start]');
  await ola.waitForSelector('#gjett-inp');
  await gjettAlle(vert, 1000);
  await gjettAlle(ola, 2000);
  await vert.waitForSelector('#hoved.teller-ned');
  await vert.click('[data-act=angre]');
  await vert.waitForTimeout(3000);
  const s = await tilstand(vert);
  assert.equal(s.runder[0].fasit, false);
  assert.deepEqual(s.runder[0].gjett.map(g => g.navn), ['Ola']);
});

test('ukjent rom og ugyldig kode gir forklaring', async () => {
  const p = await bliMed('ZZZZZ', 'Ola');
  await p.waitForSelector('#rom-status:has-text("Finner ikke rommet")');
  await p.click('[data-act=forlat-rom]');
  await p.waitForSelector('.oppsett');
  await p.keyboard.press('b');
  await p.waitForSelector('#rom-kode');
  await p.fill('#rom-kode', 'AB'); await p.press('#rom-kode', 'Enter');
  await p.waitForSelector('#rom-feil:has-text("fem tegn")');
});

test('ondsinnet vert: lenker, bilder og tekst fra verten kan ikke kjøre kode', async () => {
  const vert = await side(), kode = await aapne(vert), ola = await bliMed(kode, 'Ola');
  await venterPaaStart(ola);
  await vert.click('[data-act=start]');
  await vert.evaluate(() => {
    const p = window.__prisgjett.S.runder[0].prod;
    p.navn = '<img src=x onerror="window.__hacket=1">'; p.prisjakt_url = 'javascript:window.__hacket=1'; p.tilbud.url = 'javascript:window.__hacket=1';
    p.tilbud.leveringsdager = { min: '<img src=x onerror="window.__hacket=1">', max: 2 }; p.bilder = ['https://ond.example/x.png'];
  });
  await ola.waitForSelector('#gjett-inp');
  await gjettAlle(ola, 100);
  await ola.waitForSelector('.fasit');
  assert.match(await ola.textContent('.produkt-hode h1'), /<img/);
  assert.equal(await ola.locator('a[href^=javascript], img[src*=ond]').count(), 0);
  assert.equal(await ola.evaluate(() => window.__hacket), undefined);
});

test('gamle priser: teksten skiller mellom manglende nett og at kilden ikke leverer', async () => {
  const { DATA } = await import('./helpers.mjs');
  const p = await side({ data: { ...DATA, generert: '2026-01-01T00:00:00+00:00' } });
  assert.match(await p.textContent('.melding.advarsel'), /Prisene fra Prisjakt er \d+ dager gamle[\s\S]*Vi har ikke fått nyere/);
});
