// Finpuss i oppsett, fasit og temavelger som lett går i stykker uten at spillet stopper.
import { test, before, after, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { startServer, closeBrowser, closeContexts, newPage, leggTil, gjettAlle, fasit, noHScroll, rolig } from './helpers.mjs';

let srv, base;
before(async () => { srv = await startServer(); base = srv.url; });
afterEach(closeContexts);
after(async () => { await closeBrowser(); srv.server.close(); });

for (const width of [320, 390, 1280]) test(`fasit ${width} px: stolpene er like lange og alt får plass`, async () => {
  const page = await newPage(base, { viewport: { width, height: 800 } });
  await leggTil(page, 'Kari', 'Maximiliane Alexandra Sø', 'Per');
  await page.click('[data-act=start]');
  const f = Math.round(await fasit(page));
  await gjettAlle(page, f, 999999, f * 2);
  await page.click('#hoved');
  await page.waitForSelector('.rangering');
  await rolig(page);
  const bredder = await page.$$eval('.stolpe', e => e.map(x => Math.round(x.getBoundingClientRect().width)));
  assert.equal(new Set(bredder).size, 1, `ulike stolper: ${bredder}`);
  assert.ok(bredder[0] >= 24, `for kort stolpe: ${bredder[0]}`);
  assert.ok(await noHScroll(page));
  assert.ok(await page.$$eval('.rangering li', e => e.every(li => [...li.querySelectorAll('.tall')].every(x => x.getBoundingClientRect().right <= li.getBoundingClientRect().right + 1))));
});

test('kategorigruppe kan velges bort og på igjen uten å åpnes', async () => {
  const page = await newPage(base, { viewport: { width: 320, height: 700 } });
  assert.ok(await noHScroll(page));
  const g = page.locator('.gruppe').first();
  const [n, av] = (await g.locator('.teller').textContent()).split('/');
  assert.equal(n, av);
  await g.locator('.gruppe-alle').click();
  assert.equal(await g.locator('.teller').textContent(), `0/${av}`);
  assert.equal(await g.locator('.gruppe-alle').textContent(), 'Velg alle');
  assert.equal(await g.locator('details').evaluate(d => d.open), false);
});

test('temavelgeren viser hvert tema i sine egne farger, uansett aktivt tema', async () => {
  const farger = async tema => {
    const page = await newPage(base, { storage: { tema } });
    await page.click('.topp [data-act=tema]');
    return page.$$eval('.tema-prov-pris', e => e.map(x => { const s = getComputedStyle(x); return s.backgroundColor + s.backgroundImage + s.borderRadius; }));
  };
  assert.deepEqual(await farger('hylle'), await farger('riso'));
});
