const assert = require("node:assert/strict");

async function pickFilter(page, label, value) {
  const trigger = page.getByRole("combobox", { name: label, exact: true });
  await trigger.click();
  const list = page.getByRole("listbox", { name: label, exact: true });
  await list.getByRole("option", { name: value, exact: true }).click();
  assert.equal(await trigger.getAttribute("aria-expanded"), "false");
}

async function checkFilterControls(page, url, checkAccessibility, screenshot) {
  await page.setViewportSize({width: 1440, height: 900});
  await page.emulateMedia({reducedMotion:"no-preference", colorScheme:"light"});
  await page.goto(url);
  const trigger = page.getByRole("combobox", {name:"Relation", exact:true});
  const menu = page.getByRole("listbox", {name:"Relation", exact:true});
  await page.evaluate(() => {
    window.filterChanges = [];
    const source = document.querySelector("#filter");
    for (const type of ["input", "change"]) source.addEventListener(type, () => window.filterChanges.push([type,source.value]));
  });
  const appearance = await trigger.evaluate(async button => {
    const popup = document.getElementById(button.getAttribute("aria-controls"));
    button.click();
    const sizes = [popup.clientHeight];
    const animated = popup.getAnimations().some(animation => animation.animationName === "filter-panel-appear");
    for (let i = 0; i < 12; i++) {
      await new Promise(requestAnimationFrame);
      sizes.push(popup.clientHeight);
    }
    return {animated, stableHeight: sizes[0] > 0 && new Set(sizes).size === 1};
  });
  assert.deepEqual(appearance, {animated:true, stableHeight:true});
  await checkAccessibility(page);
  await screenshot(page, "light-relation-dropdown");
  await trigger.press("End");
  const last = menu.getByRole("option").last();
  assert.equal(await trigger.getAttribute("aria-activedescendant"), await last.getAttribute("id"));
  assert.equal(await menu.getByRole("option", {selected:true}).innerText(), "All");
  await trigger.press("Escape");
  assert.equal(await trigger.getAttribute("aria-expanded"), "false");
  assert.deepEqual(await page.evaluate(() => window.filterChanges), []);
  await trigger.press("Space");
  await page.keyboard.type("cal");
  await trigger.press("Enter");
  assert.deepEqual(await page.evaluate(() => window.filterChanges), [["input","calls"],["change","calls"]]);
  assert.equal(await trigger.getAttribute("title"), "calls");
  await trigger.press("ArrowDown");
  await page.keyboard.type("con");
  await trigger.press("Space");
  assert.equal(await trigger.getAttribute("title"), "contains");
  await trigger.press("ArrowDown");
  await trigger.press("Tab");
  assert.equal(await trigger.getAttribute("aria-expanded"), "false");
  await trigger.press("ArrowDown");
  await page.locator("#viewTitle").click();
  assert.equal(await trigger.getAttribute("aria-expanded"), "false");

  // The relation filter and the active option remain usable in the platform palette.
  await page.emulateMedia({reducedMotion:"reduce", forcedColors:"active"});
  await trigger.click();
  const instant = await menu.evaluate(popup => popup.clientHeight > 0 && !popup.getAnimations({subtree:true}).length);
  assert.ok(instant, "reduced motion opens the options without animation");
  await trigger.press("Home");
  await trigger.press("Enter");
  assert.equal(await trigger.getAttribute("title"), "All");
  const nativeFallback = await page.evaluate(() => {
    const control = document.createElement("select");
    control.id = "native-test-filter";
    control.multiple = true;
    const label = document.createElement("label");
    label.htmlFor = control.id;
    document.body.append(label, control);
    createReportDropdown(control).sync();
    const native = !control.hidden && label.control === control && !document.getElementById(control.id + "Trigger");
    label.remove();
    control.remove();
    return native;
  });
  assert.ok(nativeFallback, "a select outside the supported single-select contract stays native");
  await page.emulateMedia({forcedColors:"none", colorScheme:"dark"});
}

async function checkLongFilterMenu(page, url) {
  await page.setViewportSize({width: 375, height: 620});
  await page.goto(url);
  const trigger = page.getByRole("combobox", {name:"Module", exact:true});
  await trigger.scrollIntoViewIfNeeded();
  await trigger.click();
  const menu = page.getByRole("listbox", {name:"Module", exact:true});
  await trigger.press("End");
  const last = menu.getByRole("option").last();
  assert.equal(await last.getAttribute("id"), await trigger.getAttribute("aria-activedescendant"));
  const geometry = await menu.evaluate(list => {
    const popup = list.getBoundingClientRect(), option = list.lastElementChild.getBoundingClientRect();
    return {overflow:list.scrollTop > 0,
      visible:option.top >= popup.top - 1 && option.bottom <= popup.bottom + 1,
      contained:popup.left >= 0 && popup.top >= 0 && popup.right <= innerWidth + 1 && popup.bottom <= innerHeight + 1};
  });
  assert.deepEqual(geometry, {overflow:true, visible:true, contained:true});
  await trigger.press("Enter");
  assert.equal(await trigger.getAttribute("title"), "directory-59");
  assert.match(await page.locator("#items").innerText(), /unit_59.py/);
  await page.setViewportSize({width:1440, height:900});
}

module.exports = { pickFilter, checkFilterControls, checkLongFilterMenu };
