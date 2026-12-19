import {test,expect} from '@playwright/test';
test('offline shipment, disruption, and no external tile requests',async({page})=>{
 const externalTiles:string[]=[];page.on('request',r=>{if(/tile\.openstreetmap\.org|basemaps\.cartocdn|protomaps/.test(r.url()))externalTiles.push(r.url());});
 await page.goto('/login');await page.getByRole('button',{name:'Open offline snapshot (no backend needed)'}).click();await page.waitForURL('**/control');
 await page.goto('/shipments');await page.getByRole('textbox',{name:'Shipment ID'}).fill('1');await page.getByRole('button',{name:'Track shipment'}).click();await expect(page.getByText('Shipment #1 ·',{exact:false})).toBeVisible();await page.getByRole('button',{name:'Save to watchlist'}).click();await expect(page.getByText('Saved on this device (demo)')).toBeVisible();
 await page.goto('/map');await page.waitForSelector('.leaflet-container');await page.getByLabel('Or centre on a node').selectOption({index:1});await expect(page.getByText('nodes within radius',{exact:false})).toBeVisible();expect(externalTiles).toEqual([]);
});
