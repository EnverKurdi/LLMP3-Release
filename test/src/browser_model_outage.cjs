const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright-core");
const ui = "https://localhost:8443";
const api = "https://localhost:9443/api/v1";
const credentials = Object.fromEntries(fs.readFileSync(process.env.LLMP3_BROWSER_LOGINS || ".local-db/demo/demo-login.env", "utf8")
  .trim().split("\n").map((line) => line.split("=")));
async function main() {
  const browser = await chromium.launch({ executablePath: process.env.LLMP3_CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" });
  const page = await browser.newPage();
  const data = { browser: browser.version(), model_outage_simulated_by_process_suspend: true, model_restarted_after: false, chats: [] };
  try {
    await page.goto(ui);
    await page.getByText("API-forbindelsen er klar", { exact: true }).waitFor();
    await page.getByRole("button", { name: "Åbn chat", exact: true }).click();
    for (const question of ["Hvornår lukker I?", "Kan jeg komme forbi om lørdagen?"]) {
      const before = await page.locator("#chat-feed .chat-message").count();
      const start = Date.now();
      const pending = page.waitForResponse((response) => response.url() === api + "/chat" && response.request().method() === "POST");
      await page.getByLabel("Dit spørgsmål").fill(question);
      await page.getByRole("button", { name: "Send", exact: true }).click();
      const response = await pending;
      await page.waitForFunction((count) => document.querySelectorAll("#chat-feed .chat-message").length >= count + 2, before);
      const result = await response.json();
      data.chats.push({ http_status: response.status(), seconds: (Date.now() - start) / 1000,
        topic: result.fact?.topic || null, fallback: result.message || null });
    }
    assert.equal(data.chats[0].http_status, 200);
    assert.equal(data.chats[0].topic, "aabent");
    assert.equal(data.chats[1].http_status, 200);
    assert.ok(data.chats[0].seconds < 5 && data.chats[1].seconds < 5);
    assert.ok(data.chats[1].fallback || data.chats[1].topic);

    // Booking remains usable while only the model-server process is suspended.
    await page.getByRole("button", { name: "Luk chatten" }).click();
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
    await page.getByLabel(/Jeg accepterer/).check();
    const [confirmation] = await Promise.all([
      page.waitForResponse((response) => response.url() === api + "/customer/bookings" && response.request().method() === "POST"),
      page.getByRole("button", { name: "Bekræft booking" }).click(),
    ]);
    assert.equal(confirmation.status(), 200);
    data.booking_succeeded = true;
    const confirmationJson = await confirmation.json();
    await page.getByRole("button", { name: "Se mine bookinger" }).click();
    const booking = page.locator(".case-card").filter({ hasText: confirmationJson.reference });
    await booking.getByRole("button", { name: "Annullér booking" }).click();
    await booking.getByRole("button", { name: "Bekræft annullering" }).click();
    await booking.getByText(/Annulleret/).waitFor();
    data.synthetic_booking_cancelled = true;
  } finally {
    await browser.close();
    fs.writeFileSync(process.env.LLMP3_BROWSER_RESULT || "test/evidence/07/model-outage-browser.json", JSON.stringify(data, null, 2) + "\n");
    console.log(JSON.stringify(data));
  }
}
main().catch((error) => { console.error(error.message); process.exitCode = 1; });
