// node --test kkai_frontend_test.mjs
// Use the upstream HTML, i18n, report renderer and scene controller with an in-memory Wails bridge.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {test} from "node:test";
import {pathToFileURL} from "node:url";

const desktop = import.meta.dirname;
const assets = resolve(desktop, "../../../OnionProtocol-Keyframe-beta-(src)/frontend");
const read = name => readFile(join(assets, name), "utf8");

async function chromiumDriver() {
  try {
    return (await import("playwright-core")).chromium;
  } catch (error) {
    if (error.code !== "ERR_MODULE_NOT_FOUND") throw error;
    // The upstream browser test suite already depends on Python Playwright.
    const path = execFileSync("python", ["-c",
      "import pathlib,playwright;print(pathlib.Path(playwright.__file__).parent/'driver/package/index.mjs')"],
      {encoding:"utf8"}).trim();
    return (await import(pathToFileURL(path))).chromium;
  }
}

test("KKAI · scene report overlay", async t => {
  const anchor = "    window.onionI18n.present(report, () => window.onionReportText(raw));";
  const [html, controller, addon] = await Promise.all([
    read("index.html"), read("scene.js"), readFile(join(desktop, "ask.js"), "utf8")
  ]);
  assert.equal(controller.split(anchor).length, 2);
  const scene = process.env.KKAI_TEST_BUILT_SCENE
    ? await readFile(join(desktop, "scene.js"), "utf8")
    : controller.replace(anchor, () => anchor + "\n" + addon);
  assert.ok(scene.includes(addon.trim()), "Rebuild the scene overlay after changing ask.js");
  const chromium = await chromiumDriver();
  const browser = await chromium.launch({channel: process.env.KKAI_TEST_BROWSER || "chrome"});
  t.after(() => browser.close());
  const page = await browser.newPage({viewport:{width:900, height:700}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.setDefaultTimeout(5000);
  await page.route("**/*", async route => {
    const name = new URL(route.request().url()).pathname.slice(1);
    if (name === "index.html") {
      const body = html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, "");
      return route.fulfill({contentType:"text/html; charset=utf-8", body});
    }
    if (name === "scene.js") return route.fulfill({contentType:"application/javascript; charset=utf-8", body:scene});
    if (["i18n.js", "report-locale.js"].includes(name) ||
        /^locales\/[\w-]+\/[\w-]+\.json$/.test(name) || /^[\w-]+\.css$/.test(name)) {
      return route.fulfill({path:join(assets, name)});
    }
    return route.abort();
  });
  await page.goto("http://localhost/index.html");
  await page.evaluate(() => {
    document.getElementById("scenes-page").hidden = false;
    window.calls = [];
    window.exports = [];
    window.onionDesktopApp = {
      SceneSource: async path => {
        if (path === "gone.png") throw new Error("missing file");
        return {name:path, path, size:10};
      },
      SceneAnalyze: async path => ({id:path, report:"original", details:{isScene:path !== "invalid.png",
        game:"KK", timeline:{classification:"static"}}}),
      KKAIAsk(id, prompt) {
        window.calls.push([id,prompt]);
        return new Promise((resolve,reject) => { window.reply = {resolve,reject}; });
      },
      async KKAIExportDraft(id, raw) {
        window.exports.push([id,JSON.parse(raw)]);
        return "result.xml";
      }
    };
  });
  for (const name of ["i18n.js", "report-locale.js", "scene.js"]) await page.addScriptTag({url:"/" + name});
  const drop = async path => {
    await page.evaluate(path => document.getElementById("scenes-page")
      .dispatchEvent(new CustomEvent("onion:scene-drop", {detail:[path]})), path);
    await page.waitForSelector("#scene-report", {state:"attached"});
    await page.locator("#scene-tab-report").evaluate(el => el.click());
  };
  const section = page.locator("#scene-report-panel details");
  const ask = section.locator("form button");
  const input = section.locator("input");
  const output = section.locator("[aria-live]");
  const submit = () => section.locator("form").evaluate(el => el.requestSubmit());
  const locale = lang => page.evaluate(l => window.onionI18n.activate(l), lang);
  await drop("invalid.png");
  assert.equal(await section.count(), 0);
  await drop("A.png");
  await section.locator("summary").click();
  await input.fill("  test  ");
  const captions = new Set();
  for (const lang of ["zh-CN", "zh-TW", "ja-JP", "ko-KR", "ru-RU", "en-US"]) {
    await locale(lang);
    assert.equal(await input.inputValue(), "  test  ");
    assert.ok(await input.getAttribute("placeholder"));
    assert.ok(await input.getAttribute("aria-label"));
    captions.add(await section.locator("summary").innerText());
  }
  assert.equal(captions.size, 6);
  assert.equal(await ask.innerText(), "Ask");
  await submit();
  await submit();
  assert.deepEqual(await page.evaluate(() => window.calls), [["A.png","test"]]);
  assert.ok(await ask.isDisabled());
  await locale("zh-CN");
  assert.match(await output.innerText(), /正在查询/);
  const response = {answer:"保存 <button>literal</button>", preflights:[{canAddAll:false}], executions:[{status:"cancelled"}], layouts:[{object:1}], drafts:[{key:3}], fullBody:[{keys:[1,2]}]};
  await page.evaluate(value => window.reply.resolve(value), response);
  const fields = output.locator("textarea");
  assert.equal(await fields.count(), 6);
  assert.deepEqual(JSON.parse(await fields.nth(1).inputValue()), response.preflights[0]);
  assert.deepEqual(JSON.parse(await fields.nth(2).inputValue()), response.executions[0]);
  assert.match(await output.innerText(), /轨道预检/);
  assert.equal(await fields.first().inputValue(), response.answer);
  assert.deepEqual(JSON.parse(await fields.last().inputValue()), response.fullBody[0]);
  assert.equal(await output.locator("button").count(), 1);
  await locale("en-US");
  assert.equal(await fields.first().inputValue(), response.answer);
  assert.match(await output.innerText(), /Studio execution result/);
  assert.equal(await page.locator("#scene-report").inputValue(), "original");
  await output.locator("button").click();
  assert.deepEqual(await page.evaluate(() => window.exports), [["A.png",{key:3}]]);
  await page.locator("#scene-dialog").evaluate(dialog => dialog.close());
  await submit();
  await page.evaluate(() => window.reply.reject(new Error("<b>provider failed</b>")));
  assert.match(await output.innerText(), /<b>provider failed<\/b>/);
  assert.equal(await output.locator("b").count(), 0);
  assert.ok(await ask.isEnabled());

  await submit();
  await page.evaluate(() => {
    document.getElementById("scenes-page").dispatchEvent(new CustomEvent("onion:scene-select", {detail:"B.png"}));
    window.reply.resolve({answer:"stale answer"});
  });
  await page.waitForSelector("#scene-report", {state:"detached"});
  await page.locator("#scene-analyze").evaluate(el => el.click());
  await page.locator("#scene-tab-report").evaluate(el => el.click());
  await section.locator("summary").click();
  assert.equal(await output.innerText(), "");
  await input.fill("  ");
  await submit();
  assert.equal(await page.evaluate(() => window.calls.length), 3);
  await input.fill("next");
  await submit();
  await page.evaluate(() => window.reply.resolve({fullBody:[{tracks:13}, {tracks:13, variant:2}]}));
  assert.deepEqual(await page.evaluate(() => window.calls.at(-1)), ["B.png","next"]);
  assert.equal(await output.locator("button").count(), 0);
  assert.equal(await fields.count(), 2);
  assert.deepEqual(JSON.parse(await fields.first().inputValue()), {tracks:13});
  await submit();
  await page.evaluate(() => {
    document.getElementById("scenes-page").dispatchEvent(new CustomEvent("onion:scene-select", {detail:"gone.png"}));
    window.reply.reject(new Error("stale request"));
  });
  assert.equal(await output.innerText(), "");
  assert.match(await page.locator("#scene-feedback").innerText(), /missing file/);
  assert.equal(await input.inputValue(), "next");
  await submit();
  await page.evaluate(() => {
    window.onionDesktopApp.KKAIExportDraft = async () => { throw new Error("export blocked"); };
    window.reply.resolve({drafts:[{key:5}]});
  });
  await output.locator("button").click();
  assert.match(await page.locator("#scene-feedback").innerText(), /export blocked/);
  assert.ok(await output.locator("button").isEnabled());
  assert.deepEqual(JSON.parse(await fields.first().inputValue()), {key:5});
  assert.deepEqual(errors, []);
});
