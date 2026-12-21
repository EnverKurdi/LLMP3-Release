// Browser UI with intercepted transport to the isolated Flask test client.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || "playwright-core");
const lines = require("node:readline").createInterface({input:process.stdin})[Symbol.asyncIterator]();
const read = async () => JSON.parse((await lines.next()).value);
(async () => {
  const {password, day} = await read();
  const browser = await chromium.launch({executablePath:"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"});
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(7500);
    page.on("pageerror", e => console.error(e.message));
    await page.route("**/*", async r => {
      const req = r.request(), url = new URL(req.url());
      if (url.port === "8443") {
        const name = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
        return require("fs").existsSync("frontend/"+name) ? r.fulfill({path:"frontend/"+name}) : r.abort();
      }
      if (url.port !== "9443") return r.abort();
      const headers = {"Access-Control-Allow-Origin":"https://localhost:8443","Access-Control-Allow-Credentials":"true",
        "Access-Control-Allow-Headers":"content-type,x-csrf-token","Access-Control-Allow-Methods":"GET,POST,OPTIONS"};
      if (req.method()==="OPTIONS") return r.fulfill({status:204,headers});
      console.log(JSON.stringify({path:url.pathname.slice(7)+url.search,method:req.method(),body:req.postDataJSON(),token:req.headers()["x-csrf-token"]||null}));
      await r.fulfill({...await read(),headers,contentType:"application/json"});
    });
    await page.goto("https://localhost:8443");
    await page.locator('[data-open="account"]').first().click();
    await page.fill("#login-name","kunde-a");
    await page.fill("#login-password",password);
    await page.click("#login-form button");
    await page.getByText("Du er logget ind.",{exact:true}).waitFor();
    await page.click("#account [data-close]");
    await page.click('[data-open="chat"]');
    async function ask(text) {
      await page.fill("#chat-question",text);
      await page.click("#chat-form button");
    }
    await ask("Hvad er et serviceeftersyn?");
    await page.locator("#chat-feed").getByText(/Kilde:/).waitFor();
    await ask("Ja tak");
    await page.getByText(/Hvilken dag passer dig/).waitFor();
    await ask("Hvad koster det?");
    await page.getByText(/Det koster 895/).waitFor();
    await ask("Har I tid "+day+" efter klokken 12?");
    await page.locator("#chat-feed button:enabled").nth(1).waitFor();
    await ask("Den anden passer mig bedst.");
    const click = name => page.getByRole("button",{name}).click();
    await click("Vælg bil");
    await click(/Se forslag for/);
    await page.getByText(/Bookingforslag · endnu/).waitFor();
    await ask("Ja, book den bare");
    await page.getByText(/En besked kan ikke/).waitFor();
    await click("Gennemgå og bekræft");
    await page.check("#confirm-check");
    await page.click("#accept-form button");
    await page.getByText(/Booking bekræftet/).waitFor();
  } finally { await browser.close(); }
})().then(()=>process.exit(0)).catch(e=>{console.error(e.message);process.exit(1);});
