const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright-core");

const syntheticUsers = Object.fromEntries(fs.readFileSync(
  process.env.LLMP3_BROWSER_LOGINS || ".local-db/demo/demo-login.env", "utf8",
).trim().split("\n").map((line) => line.split("=")));
const chrome = process.env.LLMP3_CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const frontend = "https://localhost:8443";
const api = "https://localhost:9443";

async function login(page, user) {
  await page.getByRole("button", { name: "Log ind / Mine sager" }).click();
  await page.getByLabel("Brugernavn").fill(user);
  await page.getByLabel("Adgangskode").fill(syntheticUsers[user]);
  await page.getByRole("button", { name: "Log ind", exact: true }).click();
  await page.getByText("Du er logget ind.", { exact: true }).waitFor();
}

async function start(page) {
  await page.goto(frontend);
  await page.getByText("API-forbindelsen er klar", { exact: true }).waitFor();
}

async function main() {
  const pin = process.env.LLMP3_BROWSER_SPKI;
  const browser = await chromium.launch({
    executablePath: chrome,
    args: pin ? ["--ignore-certificate-errors-spki-list=" + pin] : [],
  });
  const result = { browser: browser.version(), cases: [] };
  try {
    const customer = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    const foreman = await browser.newPage();
    await start(customer);
    await customer.getByRole("button", { name: "Åbn chat", exact: true }).click();
    await customer.getByLabel("Dit spørgsmål").fill("Hvornår har I åbent?");
    await customer.getByRole("button", { name: "Send", exact: true }).click();
    await customer.getByText(/Kilde: .*syntetisk demokatalog/).waitFor();
    await customer.getByRole("button", { name: /Se bookingformular/ }).click();
    await customer.getByText("En booking kræver et kundelogin.").waitFor();
    result.cases.push("Offentlig chat med kilde og åbning af bookingformular");

    await customer.getByRole("button", { name: "Log ind for at booke" }).click();
    await customer.getByLabel("Brugernavn").fill("kunde-a");
    await customer.getByLabel("Adgangskode").fill(syntheticUsers["kunde-a"]);
    await customer.getByRole("button", { name: "Log ind", exact: true }).click();
    await customer.getByRole("button", { name: "Book en tid" }).click();
    await customer.getByLabel("Ydelse").selectOption("service");
    await customer.getByLabel("Bil", { exact: true }).selectOption("bil-a");
    const day = new Date();
    do { day.setDate(day.getDate() + 1); } while ([0, 6].includes(day.getDay()));
    const isoDay = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Copenhagen" }).format(day);
    await customer.getByLabel("Ønsket dato").fill(isoDay);
    await customer.getByRole("button", { name: "Find ledige tider" }).click();
    await customer.locator("#booking-slot option").nth(1).waitFor({ state: "attached" });
    await customer.getByLabel("Ledig tid").selectOption({ index: 1 });
    await customer.getByRole("button", { name: "Se bookingforslag" }).click();
    await customer.getByText("Dit bookingforslag", { exact: true }).waitFor();
    await customer.getByLabel(/Jeg accepterer/).check();
    const [confirmation] = await Promise.all([
      customer.waitForResponse((response) => response.url() === api + "/api/v1/customer/bookings" && response.request().method() === "POST"),
      customer.getByRole("button", { name: "Bekræft booking" }).click(),
    ]);
    assert.equal(confirmation.status(), 200);
    const reference = (await confirmation.json()).reference;
    await customer.getByText(/Booking bekræftet/).waitFor();
    await customer.getByRole("button", { name: "Se mine bookinger" }).click();
    const customerCase = customer.locator(".case-card").filter({ hasText: reference });
    await customerCase.getByText(/Bekræftet/).waitFor();
    result.cases.push("Kundelogin, bil, tid, vilkår, særskilt accept og egen status");

    await start(foreman);
    await login(foreman, "vaerkfoerer");
    const foremanCase = foreman.locator(".case-card").filter({ hasText: reference });
    await foremanCase.getByRole("button", { name: "Opret prøveordre" }).click();
    await foremanCase.getByText(/Prøveordre:/).waitFor();
    result.cases.push("Værkførerlogin, værkstedsoversigt og prøveordre");

    await customerCase.getByRole("button", { name: "Annullér booking" }).click();
    await customerCase.getByRole("button", { name: "Bekræft annullering" }).click();
    await customerCase.getByText(/Annulleret/).waitFor();
    await foreman.getByRole("button", { name: "Luk konto", exact: true }).click();
    await foreman.getByRole("button", { name: "Log ind / Mine sager" }).click();
    await foremanCase.getByText(/Annulleret/).waitFor();
    await customer.getByRole("button", { name: "Log ud", exact: true }).click();
    await customer.getByText("Du er logget ud.", { exact: true }).waitFor();
    await foreman.getByRole("button", { name: "Log ud", exact: true }).click();
    await foreman.getByText("Du er logget ud.", { exact: true }).waitFor();
    result.cases.push("Kundens annullering, opdateret værkførerstatus og begge logout");
  } finally {
    await browser.close();
    if (process.env.LLMP3_BROWSER_RESULT) fs.writeFileSync(process.env.LLMP3_BROWSER_RESULT, JSON.stringify(result, null, 2) + "\n");
    console.log(JSON.stringify(result));
  }
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
