import {test,expect} from "@playwright/test";
test("offline map search and explicit detailed map opt-in",async({page})=>{
  const errors:string[]=[];page.on("pageerror",e=>errors.push(e.message));
  const external:string[]=[];await page.route("https://tile.openstreetmap.org/**",async route=>{external.push(route.request().url());await route.fulfill({status:403,body:"blocked test tile"});});
  await page.goto("/login");await page.getByRole("button",{name:"Open offline snapshot (no backend needed)"}).click();await page.waitForURL("**/control");
  await page.goto("/map");await expect(page.getByRole("application",{name:"Supply-chain command map"})).toBeVisible();expect(external).toEqual([]);
  await page.getByLabel("Find network location").fill("Chennai");await expect(page.locator(".map-search-results")).toBeVisible();
  await page.getByRole("button",{name:"Street map",exact:true}).click();await expect.poll(()=>external.length).toBeGreaterThan(0);
  await expect(page.getByRole("status").filter({hasText:/tiles unavailable|outline restored/})).toBeVisible();
  expect(errors).toEqual([]);
});
