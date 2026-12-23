// Run against the isolated GramlotX demo only. See gramlotx/README.md.
import assert from "node:assert/strict";
import { chromium, webkit } from "playwright";

const url = process.env.GITAPP_DEMO_URL;
assert.ok(url, "Set GITAPP_DEMO_URL to the demo /app/ URL");

for (const engine of [webkit, chromium]) {
    const browser = await engine.launch();
    try {
        const page = await browser.newPage({ viewport: { width: 1250, height: 840 } });
        const errors = [];
        page.on("pageerror", error => errors.push(error.message));
        await page.goto(url);
        page.setDefaultTimeout(6000);
        await page.getByText("Dati dimostrativi", { exact: false }).first().waitFor();
        const search = page.locator(".side input").first();
        await search.fill("gateway");
        const gateway = page.locator(".projecttree .row").filter({ hasText: "gateway" });
        await gateway.waitFor();
        const counters = gateway.locator('[part~="counter"]');
        assert.deepEqual(await counters.allTextContents(), ["1"]);
        await search.fill("report");
        const both = page.locator(".projecttree .row").filter({ hasText: "report" });
        await both.waitFor();
        assert.deepEqual(await both.locator('[part~="counter"]').allTextContents(), ["1", "1"]);
        assert.deepEqual(await both.locator('[part~="counter"]').evaluateAll(nodes => nodes.map(n => getComputedStyle(n).backgroundColor)),
            ["rgb(187, 81, 0)", "rgb(23, 104, 195)"]);
        await search.fill("");
        await page.locator(".projectname").filter({ hasText: "atlante" }).click();
        await page.locator(".projectname").filter({ hasText: "gateway" }).click();

        const tab = name => page.getByRole("tab", { name: new RegExp("^" + name + "\\b") });
        const grid = page.locator(".records:visible");
        const detail = page.locator(".detail:visible h2");
        await grid.waitFor();
        assert.equal(await page.getByRole("tab").count(), 9);
        assert.equal(await page.locator(".records").count(), 1);
        await grid.locator("[role=row]").last().click();
        await detail.filter({ hasText: "main" }).waitFor();
        await grid.locator("input:visible").first().fill("main");
        await tab("Issue").click();
        await detail.filter({ hasText: "Ricerca per data" }).waitFor();
        await tab("Branch").click();
        await detail.filter({ hasText: "main" }).waitFor();
        assert.equal(await grid.locator("input:visible").first().inputValue(), "main");
        assert.equal(await page.locator(".records").count(), 2);

        for (const item of await page.getByRole("tab").all()) {
            await item.click();
            await grid.waitFor();
        }
        assert.equal(await page.locator(".records").count(), 9);
        await tab("Issue").click();
        const actions = page.locator(".mast [role=menuitem]");
        await actions.nth(3).click();
        await page.locator(".records").nth(1).waitFor({ state: "detached" });
        await detail.filter({ hasText: "Ricerca per data" }).waitFor();
        assert.equal(await tab("Issue").getAttribute("aria-selected"), "true");
        await actions.last().click();
        await page.locator(".assistant textarea").fill("/aiuto");
        await page.getByRole("button", { name: "Invia messaggio" }).click();
        await page.getByText(/Per esplorare i repository/).waitFor();
        await actions.last().click();
        await page.locator(".assistant").waitFor({ state: "hidden" });
        await page.getByText("Tutte le tabelle", { exact: true }).first().click();
        await page.getByRole("heading", { name: "Tutte le tabelle", exact: true }).waitFor();
        assert.equal(await page.locator(".content .jump").count(), 19);
        await actions.nth(2).click();
        const picker = page.locator(".picker-tree:visible");
        await picker.waitFor();
        await page.getByRole("button", { name: "Nessuno" }).click();
        await picker.locator("input").first().click();
        await page.getByText("4 / 8", { exact: true }).waitFor();
        await picker.locator(".expander").first().click();
        await picker.locator("input").nth(1).click();
        await page.getByText("3 / 8", { exact: true }).waitFor();
        await tab("Sage").click();
        await page.getByText("0 / 8", { exact: true }).waitFor();
        await tab("Personale").click();
        await page.getByRole("button", { name: "Applica alla sessione" }).click();
        await page.getByText("Repository · 3", { exact: true }).waitFor();
        assert.equal(await page.locator(".projectname").count(), 1);
        await actions.nth(2).click();
        await page.getByText("3 / 8", { exact: true }).waitFor();
        assert.equal(await picker.locator("input").count(), 10);
        await page.setViewportSize({ width: 390, height: 844 });
        await page.reload();
        await page.locator(".projectname").first().waitFor();
        await page.locator(".side").waitFor({ state: "hidden" });
        await actions.first().click();
        await search.waitFor();
        assert.deepEqual(errors, []);
        console.log(engine.name(), "workspace passed");
    } finally {
        await browser.close();
    }
}
