const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright-core");

const ui = "https://localhost:8443";
const api = "https://localhost:9443/api/v1";
const credentials = Object.fromEntries(fs.readFileSync(process.env.LLMP3_BROWSER_LOGINS || ".local-db/demo/demo-login.env", "utf8")
  .trim().split("\n").map((line) => line.split("=")));

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.LLMP3_CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" });
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  const evidence = { browser: browser.version(), chat_used: false };
  try {
    const started = Date.now();
    await page.goto(ui);
    await page.getByText("API-forbindelsen er klar", { exact: true }).waitFor();
    await page.getByRole("navigation", { name: "Hovedmenu" }).getByRole("button", { name: "Åbn booking", exact: true }).click();
    await page.getByRole("button", { name: "Log ind for at booke" }).click();
    await page.getByLabel("Brugernavn").fill("kunde-a");
    await page.getByLabel("Adgangskode").fill(credentials["kunde-a"]);
    await page.getByRole("button", { name: "Log ind", exact: true }).click();
    await page.getByText("Du er logget ind.", { exact: true }).waitFor();
    await page.getByRole("button", { name: "Book en tid" }).click();
    await page.getByLabel("Ydelse").selectOption("service");
    await page.getByLabel("Bil", { exact: true }).selectOption("bil-a");
    const date = new Date();
    do { date.setDate(date.getDate() + 1); } while ([0, 6].includes(date.getDay()));
    const day = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Copenhagen" }).format(date);
    await page.getByLabel("Ønsket dato").fill(day);
    await page.getByRole("button", { name: "Find ledige tider" }).click();
    await page.locator("#booking-slot option").nth(1).waitFor({ state: "attached" });
    await page.getByLabel("Ledig tid").selectOption({ index: 1 });
    await page.getByRole("button", { name: "Se bookingforslag" }).click();
    await page.getByText("Dit bookingforslag", { exact: true }).waitFor();
    const terms = await page.locator("#proposal-terms").innerText();
    await page.getByLabel(/Jeg accepterer/).check();

    let committed;
    await page.route(api + "/customer/bookings", async (route) => {
      const response = await route.fetch();
      committed = { status: response.status(), json: await response.json() };
      await route.abort("failed");
    });
    await page.getByRole("button", { name: "Bekræft booking" }).click();
    await page.waitForTimeout(300);
    const statusAfterDrop = await page.locator("#booking-status").innerText();
    assert.equal(/Booking bekræftet/.test(statusAfterDrop), false);
    await page.unroute(api + "/customer/bookings");
    assert.equal(committed.status, 200);
    const known = await page.evaluate(async (url) => {
      const response = await fetch(url, { credentials: "include" });
      return { status: response.status, json: await response.json() };
    }, api + "/customer/bookings");
    assert.equal(known.status, 200);
    const saved = known.json.bookings.find((booking) => booking.reference === committed.json.reference);
    assert.ok(saved, "The server committed the booking before its response was dropped.");
    evidence.dropped_response_status = committed.status;
    evidence.status_after_drop = statusAfterDrop;
    evidence.booking_visible_after_drop = true;
    evidence.false_success_shown_before_retry = false;

    let retry;
    const [retryResponse] = await Promise.all([
      page.waitForResponse((response) => response.url() === api + "/customer/bookings" && response.request().method() === "POST"),
      page.getByRole("button", { name: "Bekræft booking" }).click(),
    ]);
    retry = await retryResponse.json();
    assert.equal(retryResponse.status(), 200);
    assert.equal(retry.reference, committed.json.reference);
    await page.getByText(/Booking bekræftet/).waitFor();
    evidence.retry_reference_matches = true;
    evidence.booking_count_for_reference = known.json.bookings.filter((booking) => booking.reference === retry.reference).length;
    evidence.direct_form_elapsed_seconds = (Date.now() - started) / 1000;
    evidence.terms_include_price = /895/.test(terms);
    evidence.reference = retry.reference;
    await page.screenshot({ path: "test/evidence/02/lost-response.png", fullPage: true });

    await page.getByRole("button", { name: "Se mine bookinger" }).click();
    const card = page.locator(".case-card").filter({ hasText: retry.reference });
    await card.getByRole("button", { name: "Annullér booking" }).click();
    await card.getByRole("button", { name: "Bekræft annullering" }).click();
    await card.getByText(/Annulleret/).waitFor();
    evidence.synthetic_booking_cancelled_after_test = true;
  } finally {
    await browser.close();
    fs.writeFileSync(process.env.LLMP3_BROWSER_RESULT || "test/evidence/02/lost-response.json", JSON.stringify(evidence, null, 2) + "\n");
    console.log(JSON.stringify(evidence));
  }
}
main().catch((error) => { console.error(error.message); process.exitCode = 1; });
