// Point only at isolated Gitlot previews, never at the personal profile.
import assert from "node:assert/strict";
import { chromium, webkit } from "playwright";

const targets = [process.env.GITAPP_DEMO_URL, process.env.GITAPP_WEB_URL].filter(Boolean);
assert.ok(targets.length, "Set GITAPP_DEMO_URL or GITAPP_WEB_URL");

async function verify(browser, url, width) {
    const page = await browser.newPage({ viewport: { width, height: 844 } });
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    page.setDefaultTimeout(12000);
    try {
        await page.goto(url);
        await page.locator(".projectname").first().waitFor();
        const gear = page.locator("#gitlot-settings-button button");
        const pane = page.locator(".gramlot-options-pane");
        const theme = pane.locator("#gitlot-theme");
        const tree = pane.locator("[role=treeitem]");
        const desktop = url === process.env.GITAPP_DEMO_URL;
        const group = desktop ? "gitlot-desktop" : "gitlot-web";
        const key = "gramlot.index.theme:group:" + group;
        assert.equal(await gear.count(), 1);
        const gearBox = await gear.boundingBox();
        const actions = page.locator(".mast [role=menuitem]");
        const positions = await actions.evaluateAll(items => items.map(n => n.getBoundingClientRect().x));
        assert.equal(positions.filter(x => x > gearBox.x + gearBox.width / 2).length, desktop ? 1 : 0);
        await gear.click();
        await pane.waitFor();
        assert.equal(await pane.count(), 1);
        const box = await pane.boundingBox();
        assert.ok(box.x >= 0 && box.x + box.width <= width);
        assert.deepEqual(await tree.evaluateAll(items => items.map(n => n.dataset.path)),
            ["appearance", "appearance.theme", "appearance.style", "appearance.widgets"]);
        for (const section of ["style", "widgets", "theme"]) {
            await pane.locator('[data-path="appearance.' + section + '"]').click();
        }
        await theme.locator("input").fill("Scuro");
        await theme.getByRole("option", {name: "Scuro", exact: true}).click();
        await page.locator("html[data-theme=dark]").waitFor();
        await gear.click();
        await pane.waitFor({state: "hidden"});
        await gear.press("Enter");
        await theme.waitFor();
        assert.equal(await theme.locator("input").inputValue(), "Scuro");
        await page.reload();
        await page.locator("html[data-theme=dark]").waitFor();
        await gear.click();
        await theme.waitFor();
        assert.equal(await pane.count(), 1);
        assert.equal(await theme.locator("input").inputValue(), "Scuro");
        const saved = await page.evaluate(key => JSON.parse(localStorage.getItem(key)), key);
        assert.equal(saved.theme, "dark");
        assert.doesNotMatch(JSON.stringify(saved), /credential|token|password|provider|repository/i);
        await theme.locator("input").fill("Chiaro");
        await theme.getByRole("option", {name: "Chiaro", exact: true}).click();
        await page.locator("html[data-theme=light]").waitFor();
        assert.deepEqual(errors, []);
        console.log(browser.browserType().name(), group, width, "passed");
    } finally {
        await page.close();
    }
}

for (const engine of [chromium, webkit]) {
    const browser = await engine.launch();
    try {
        await Promise.all(targets.flatMap(url => [1250, 390].map(width => verify(browser, url, width))));
    } finally {
        await browser.close();
    }
}
