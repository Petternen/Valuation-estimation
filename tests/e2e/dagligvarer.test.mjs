// Dagligvarer fra Kassalapp: egne vilkår, pant, og alder per kilde.
import { test, before, after, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { startServer, closeBrowser, closeContexts, newPage, leggTil, gjettAlle, DATA } from './helpers.mjs';

let srv, base;
before(async () => { srv = await startServer(); base = srv.url; });
afterEach(closeContexts);
after(async () => { await closeBrowser(); srv.server.close(); });

const VARE = { id: 'k1', kilde: 'kassalapp', navn: 'Oskar Sylte Pærebrus 0,5l', bilder: ['https://bilder.ngdata.no/1/meny/large.jpg'], totalpris: 31.9,
  tilbud: { butikk: 'SPAR', pris: 31.9, frakt: 0, pant: 2, url: 'https://spar.no/x', tilbudsnavn: 'Pærebrus 0,5l' }, hentet: '2026-12-26T08:00:00+00:00', kategori: 'dagligvare-drikke' };
const data = { ...DATA, kilder: { prisjakt: '2026-01-01T00:00:00+00:00', kassalapp: '2099-01-01T00:00:00+00:00' },
  grupper: { ...DATA.grupper, Dagligvarer: { 'dagligvare-drikke': 'Brus og juice' } }, produkter: [...DATA.produkter, VARE] };

test('dagligvare: riktige vilkår før gjetting og nøyaktig pris i fasiten', async () => {
  const page = await newPage(base, { data, storage: { kategorier: ['dagligvare-drikke'] } });
  await leggTil(page, 'Kari', 'Ola');
  await page.click('[data-act=start]');
  const vilkar = await page.textContent('.vilkar');
  for (const t of ['SPAR', 'funnet på Kassalapp', '2 kr kommer i tillegg', 'uten medlemsrabatt', 'Ikke med']) assert.ok(vilkar.includes(t), `mangler «${t}»`);
  assert.ok(!/Prisjakt|25 %|31,9/.test(vilkar));
  assert.match(await page.textContent('#gjett-hjelp'), /uten pant/);
  await gjettAlle(page, '32', '25,50');
  await page.click('#hoved');
  await page.waitForSelector('.fasit');
  assert.match(await page.textContent('.oppstilling'), /Nøyaktig pris 31,90 kr/);
  assert.match(await page.textContent('.resultatkort h2'), /Kari vinner/);
  assert.equal(await page.locator('.lenker a[href="https://spar.no/x"]').count(), 1);
  assert.deepEqual(page.errors, []);
});

test('kategorier med priser over 14 dager trekkes sjeldnere, men er fortsatt med', async () => {
  const dager = n => new Date(Date.now() - n * 864e5).toISOString();
  const vare = (id, kategori, hentet) => ({ ...VARE, id, kategori, hentet });
  const d = { ...data, grupper: { G: { ny: 'Ny', gammel: 'Gammel' } }, produkter: [vare('k1', 'ny', dager(1)), vare('k2', 'gammel', dager(20))] };
  // Vekt 1 mot 1/3: grensen går ved 0,75. Uten vekting ville 0,6 gitt den gamle.
  for (const [tall, id] of [[0.6, 'k1'], [0.9, 'k2']]) {
    const page = await newPage(base, { data: d });
    await leggTil(page, 'Kari');
    await page.evaluate(t => { Math.random = () => t; }, tall);
    await page.click('[data-act=start]');
    await page.waitForSelector('#gjett-inp');
    assert.equal(await page.evaluate(() => window.__prisgjett.S.runder[0].prod.id), id);
  }
});

test('bare kilden som står stille, får varsel om gamle priser', async () => {
  const page = await newPage(base, { data });
  const info = await page.textContent('.melding.advarsel');
  assert.match(info, /Prisene fra Prisjakt er \d+ dager gamle/);
  assert.match(info, /Priser fra Kassalapp/);
  assert.ok(!/fra Kassalapp er \d+ dager/.test(info));
});
