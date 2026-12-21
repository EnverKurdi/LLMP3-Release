(() => {
  const ui = (id) => document.getElementById(id);
  const localPreview = location.protocol === "file:";
  const chatFeed = ui("chat-feed");
  const welcome = chatFeed.firstElementChild.textContent;
  const booking = ui("booking");
  const account = ui("account");
  const formatDate = new Intl.DateTimeFormat("da-DK", {
    timeZone: "Europe/Copenhagen", dateStyle: "medium", timeStyle: "short",
  });
  const calendar = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Copenhagen" });
  const money = new Intl.NumberFormat("da-DK", { style: "currency", currency: "DKK" });
  let role = null;
  let csrf = null;
  let proposal = null;
  let sessionExpires = null;
  let sessionTimer;
  let chatTurn = 0;
  let bookingVisit = 0;

  const label = (id, value) => { ui(id).textContent = value; };
  const display = (id, visible) => { ui(id).hidden = !visible; };
  const serviceError = "Tjenesten svarer ikke som forventet. Prøv igen.";
  const localMessage = "Åbn hjemmesiden via HTTPS for at bruge denne funktion.";
  const signedOut = "Log ind igen for at fortsætte.";

  function appendText(parent, tag, message, className = "") {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = message;
    parent.append(element);
    return element;
  }

  function chatLine(message, customer = false) {
    appendText(chatFeed, "p", message, customer ? "chat-message customer" : "chat-message");
    chatFeed.scrollTop = chatFeed.scrollHeight;
  }

  function clearChat() {
    chatTurn += 1;
    clearTimeout(idleChat);
    ui("chat-thinking").value = "auto";
    english = false;
    historyTurns = [];
    search = {};
    offered = [];
    display("chat-login", false);
    chatFeed.replaceChildren();
    chatLine(welcome);
    ui("chat-question").value = "";
  }

  function errorText(error) {
    if (error.status === 401) return signedOut;
    if (error.status === 409) return "Anmodningen kan ikke gennemføres med de aktuelle vilkår. Opdatér eller vælg en ny tid.";
    if (error.status === 429) return "Vent et øjeblik, før du prøver igen.";
    return serviceError;
  }

  function forgetSession() {
    role = null;
    csrf = null;
    sessionExpires = null;
    clearTimeout(sessionTimer);
    clearChat();
  }

  function scheduleSessionExpiry() {
    clearTimeout(sessionTimer);
    if (!role || !sessionExpires) return;
    const remaining = Math.min(30 * 60 * 1000, sessionExpires * 1000 - Date.now());
    sessionTimer = setTimeout(() => {
      forgetSession();
      if (booking.open) {
        resetProposal();
        display("booking-form", false);
        display("booking-login", true);
        label("booking-status", signedOut);
      }
      if (account.open) {
        ui("account-cases").replaceChildren();
        showAccountControls();
        readSession().then(() => {
          if (account.open) showAccountControls();
        }).catch(() => {});
        label("account-status", signedOut);
      }
    }, Math.max(0, remaining));
  }

  async function sessionRequest(path, body) {
    try {
      const result = await requestApi(path, {body, credentials: true, token: body === undefined ? undefined : csrf});
      scheduleSessionExpiry();
      return result;
    } catch (error) {
      if (error.status === 401) forgetSession();
      throw error;
    }
  }

  async function readSession() {
    const previousRole = role;
    const value = await sessionRequest("/auth/csrf");
    csrf = value.csrf;
    role = value.role;
    sessionExpires = value.expires_at;
    scheduleSessionExpiry();
    if (previousRole && !role) clearChat();
  }

  function bindForm(id, action) {
    const form = ui(id);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const button = form.querySelector('button[type="submit"]');
      if (button.disabled || localPreview) return;
      button.disabled = true;
      try {
        await action();
      } finally {
        button.disabled = false;
      }
    });
  }

  function selectOptions(id, options, startLabel) {
    const select = ui(id);
    select.replaceChildren(new Option(startLabel, ""));
    for (const [value, text] of options) select.add(new Option(text, value));
  }

  let english = false;
  const say = (da, en) => english ? en : da;
  let historyTurns = [];
  let search = {};
  let offered = [];
  let idleChat;
  let chatProposal;
  const localClock = new Intl.DateTimeFormat("da-DK", {
    timeZone: "Europe/Copenhagen", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });

  function clockMinutes(value) {
    const parts = localClock.formatToParts(new Date(value));
    const number = type => Number(parts.find(p => p.type === type).value);
    return number("hour") * 60 + number("minute");
  }

  function beginTurn() {
    clearTimeout(idleChat);
    idleChat = setTimeout(clearChat, 15 * 60 * 1000);
    for (const button of chatFeed.querySelectorAll("button")) button.disabled = true;
    display("chat-login", false);
    return ++chatTurn;
  }

  function option(turn, title, action) {
    const button = appendText(chatFeed, "button", title, "button button-outline");
    button.type = "button";
    button.onclick = async () => {
      if (turn !== chatTurn) return;
      const next = beginTurn();
      try {
        await action(next);
      } catch (error) {
        if (next === chatTurn) chatLine(errorText(error));
      }
    };
  }

  function chooseSlot(index, turn) {
    const slot = offered[index];
    if (!slot || Date.now() >= slot.expiry) {
      chatLine("Bed mig om nye tider, så vi kan se, hvad der stadig er ledigt.");
      return;
    }
    chatLine(say("Du har valgt ", "You chose ") + formatDate.format(new Date(slot.start)) +
      say(". Vælg din bil for at få et forslag.", ". Choose your car to see a proposal."));
    option(turn, say("Vælg bil", "Choose vehicle"), async next => {
      const {vehicles} = await sessionRequest("/customer/vehicles");
      if (next !== chatTurn) return;
      if (!vehicles.length) return chatLine("Der er ingen biler på din konto.");
      for (const car of vehicles) option(next, say("Se forslag for ", "Review proposal for ") + car.label, async current => {
        if (Date.now() >= slot.expiry) return chatLine("Tiden skal slås op igen.");
        const value = await sessionRequest("/customer/proposals", {
          vehicle: car.id, service: slot.service, start: slot.start,
        });
        if (current !== chatTurn) return;
        offered = [];
        chatLine(say("Bookingforslag · endnu ikke reserveret\n", "Proposal · not reserved yet\n") + proposalText(value));
        option(current, say("Gennemgå og bekræft", "Review and confirm"), () => {
          chatProposal = value;
          ui("chat-book").click();
        });
        chatFeed.scrollTop = chatFeed.scrollHeight;
      });
      chatFeed.scrollTop = chatFeed.scrollHeight;
    });
    chatFeed.scrollTop = chatFeed.scrollHeight;
  }

  async function findTimes(turn, services) {
    if (!search.topic) {
      chatLine(search.oil ? "Jeg kan ikke slå olieskift alene op. Vil du i stedet se tider til en af disse ydelser?" :
        "Hvilken ydelse skal jeg finde tid til?");
      for (const topic of new Set(services.map(s => s.topic))) {
        option(turn, services.find(s => s.topic === topic).title, next => {
          search.oil = false;
          search.topic = topic;
          return findTimes(next, services);
        });
      }
    } else if (!search.day) {
      chatLine(say("Hvilken dag passer dig? Skriv fx tirsdag efter kl. 12 eller vælg en dato.", "Which day works for you? Choose a date or try tomorrow after 12."));
      const field = appendText(chatFeed, "input", "");
      field.type = "date";
      field.setAttribute("aria-label", "Ønsket dato");
      field.min = calendar.format(new Date());
      field.max = calendar.format(new Date(Date.now() + 14 * 86400000));
      option(turn, say("Vis tider", "Show appointments"), next => {
        if (field.value && field.checkValidity()) Object.assign(search, {day:field.value, both:false});
        return findTimes(next, services);
      });
    } else {
      const matches = services.filter(s => s.topic === search.topic);
      if (!matches.length) return chatLine("Jeg kan ikke finde en bookbar ydelse. Prøv bookingformularen.");
      if (matches.length === 1) search.service = matches[0].id;
      if (!matches.some(s => s.id === search.service)) {
        chatLine(say("Hvilket værksted passer dig bedst?", "Which workshop works best for you?"));
        for (const item of matches) option(turn, item.workshop, next => {
          search.service = item.id;
          return findTimes(next, services);
        });
      } else {
        await readSession();
        if (turn !== chatTurn) return;
        if (role !== "customer") {
          chatLine(say("Log ind som kunde for at se ledige tider. Åbn derefter chatten igen og angiv ydelse og dag.", "Please sign in as a customer, then reopen this chat and tell me the service and day."));
          display("chat-login", true);
          return;
        }
        const {service, day, after = 0, until = 1440, offset = 0} = search;
        const days = search.both ? [...new Set([calendar.format(new Date()), day])] : [day];
        const data = await Promise.all(days.map(date =>
          sessionRequest("/customer/slots?" + new URLSearchParams({service, date}))));
        if (turn !== chatTurn) return;
        const slots = data.flatMap(d => d.slots).filter(s => {
          const start = clockMinutes(s.start);
          if (search.exact != null) return start === search.exact;
          return (search.exclusive ? start > after : start >= after) && clockMinutes(s.end) <= until;
        });
        offered = slots.slice(offset, offset + 3).map(s => ({...s, service, expiry: Date.now() + 300000}));
        const item = matches.find(s => s.id === service);
        chatLine(offered.length ? item.title + " · " + item.workshop + say("\nVælg en tid eller skriv fx ‘den anden’.", "\nPick a time or type ‘the second’.") :
          english ? "No more appointments match that time. Would another time work?" : "Jeg fandt ingen flere tider til " + item.title.toLowerCase() + " (" + item.duration +
          " min.) i det ønskede tidsrum. Skal vi prøve et andet tidspunkt?");
        offered.forEach((s, i) => option(turn, (i + 1) + ". " + formatDate.format(new Date(s.start)), next => chooseSlot(i, next)));
        if (slots.length > offset + 3) option(turn, say("Flere tider", "More times"), next => {
          search.offset = offset + 3;
          offered = [];
          return findTimes(next, services);
        });
      }
    }
    chatFeed.scrollTop = chatFeed.scrollHeight;
  }

  bindForm("chat-form", async () => {
    const text = ui("chat-question").value.trim();
    if (!text) return;
    const find = [...chatFeed.querySelectorAll("button:enabled")].find(b => ["Find en ledig tid","Find an appointment"].includes(b.textContent));
    if (find && /^(ja|ja tak|gerne|ja gerne|yes|yes please)[.!]?$/i.test(text)) {
      chatLine(text, true);
      ui("chat-question").value = "";
      find.click();
      return;
    }
    if (chatFeed.querySelector("button:not(:disabled)") && /^(ja|book den|bekræft|ja,? book den bare)[.!]?$/i.test(text)) {
      chatLine(text, true);
      ui("chat-question").value = "";
      chatLine("Brug knapperne ved dit valg. En besked kan ikke bekræfte en booking.");
      return;
    }
    const turn = beginTurn();
    chatLine(text, true);
    ui("chat-question").value = "";
    const ordinal = text.toLowerCase().match(/^(?:the )?(first|second|third)(?: one)?[.!]?$/);
    if (ordinal) return chooseSlot(["first","second","third"].indexOf(ordinal[1]), turn);
    const pick = text.toLowerCase().match(/^(?:jeg (?:tager|vælger) )?(?:den |nr\.? )?(første|anden|tredje|[123])(?: tid)?(?: passer mig bedst| tak)?[.!]?$/);
    if (pick) return chooseSlot(({første:1, anden:2, tredje:3}[pick[1]] || Number(pick[1])) - 1, turn);
    offered = [];
    const waiting = appendText(chatFeed, "p", "…", "chat-message");
    chatFeed.scrollTop = chatFeed.scrollHeight;
    try {
      const context = {history: historyTurns, topic: search.topic || null, searching: Boolean(search.active), oil: Boolean(search.oil)};
      const body = {question: text, context};
      const mode = ui("chat-thinking").value;
      if (mode !== "auto") body.thinking = mode === "on";
      const result = await requestApi("/chat", {body, timeoutForRequest: 62500});
      waiting.remove();
      if (turn !== chatTurn) return;
      if (result.english !== undefined) english = result.english;
      else if (result.fact || result.search) english = false;
      if (result.turn) historyTurns = [...historyTurns, result.turn].slice(-4);
      if (result.oil && !result.search) search = {oil:true};
      if (result.search || result.fact) {
        const {services} = await requestApi("/catalog");
        if (turn !== chatTurn) return;
        if (result.search) {
          if (result.topic) search.oil = false;
          if (result.topic !== search.topic) search.service = null;
          if (Object.keys(result.bounds).length) {
            delete search.exact;
            delete search.exclusive;
            delete search.after;
            delete search.until;
          }
          if (result.day) search.both = Boolean(result.both);
          Object.assign(search, result.bounds, {active:true, topic:result.topic, day:result.day || search.day,
            offset:result.more ? (search.offset || 0) + 3 : 0});
          await findTimes(turn, services);
          return;
        }
        const {title, detail, source, version, topic} = result.fact;
        if (topic !== "aabent" && topic !== "vilkaar") search = {topic};
        const prices = services.filter(s => s.topic === topic).map(s =>
          s.workshop + " · " + money.format(s.price_ore / 100) + " · " + s.duration + " min.");
        const first = services.find(s => s.topic === topic);
        let intro = result.intro || detail;
        if (first && prices.length === 1) {
          if (result.focus === "price") intro = "Det koster " + money.format(first.price_ore / 100) + " hos " + first.workshop + ".";
          if (result.focus === "duration") intro = "Sæt " + first.duration + " minutter af til " + title.toLowerCase() + ".";
          if (["price", "duration"].includes(result.focus)) prices.length = 0;
        }
        chatLine(result.english ? [intro, ...prices].join("\n") :
          [title, intro, ...prices, "Kilde: " + source + " · version " + version].join("\n"));
        if (first) option(turn, result.english ? "Find an appointment" : "Find en ledig tid", next => {
          search.active = true;
          return findTimes(next, services);
        });
      }
      if (result.message) chatLine(result.message);
      chatFeed.scrollTop = chatFeed.scrollHeight;
    } catch (error) {
      waiting.remove();
      if (turn === chatTurn) chatLine(error.status === 422 ? "Vælg en dato inden for de næste 14 dage." : errorText(error));
    }
  });

  ui("chat").addEventListener("close", clearChat);
  ui("chat").addEventListener("panelopen", () => {
    display("chat-form", !localPreview);
    if (localPreview) chatLine(localMessage);
  });

  function proposalText(value) {
    return [
      value.title + " · " + value.vehicle + " · " + value.workshop,
      formatDate.format(new Date(value.start)) + " til " + formatDate.format(new Date(value.end)),
      money.format(value.price_ore / 100) + ". " + value.terms,
      "Frist for accept: " + formatDate.format(new Date(value.expires)),
    ].join("\n");
  }

  function resetProposal() {
    proposal = null;
    display("slot-form", false);
    display("accept-form", false);
    display("booking-cases", false);
    ui("accept-form").reset();
    label("proposal-terms", "");
  }

  async function loadBooking() {
    const selected = chatProposal;
    chatProposal = null;
    const visit = ++bookingVisit;
    resetProposal();
    display("booking-form", false);
    display("booking-login", false);
    label("booking-status", localPreview ? localMessage : "");
    if (localPreview) return;
    try {
      await readSession();
      if (visit !== bookingVisit) return;
      if (role !== "customer") {
        display("booking-login", true);
        label("booking-status", role === "foreman" ? "Log ud som værkfører for at booke som kunde." : "En booking kræver et kundelogin.");
        return;
      }
      if (selected && Date.parse(selected.expires) > Date.now()) {
        proposal = selected;
        label("proposal-terms", proposalText(selected));
        display("accept-form", true);
        return;
      }
      const [catalog, cars] = await Promise.all([requestApi("/catalog"), sessionRequest("/customer/vehicles")]);
      if (visit !== bookingVisit) return;
      selectOptions("service-type", catalog.services.map((item) => [item.id, item.title + " · " + item.workshop]), "Vælg en ydelse");
      selectOptions("booking-vehicle", cars.vehicles.map((car) => [car.id, car.label]), "Vælg en bil");
      const today = new Date();
      const last = new Date(today.getTime() + 14 * 86400000);
      ui("preferred-date").min = calendar.format(today);
      ui("preferred-date").max = calendar.format(last);
      display("booking-form", true);
    } catch (error) {
      if (visit !== bookingVisit) return;
      label("booking-status", errorText(error));
      display("booking-login", error.status === 401);
    }
  }

  booking.addEventListener("panelopen", loadBooking);
  booking.addEventListener("close", () => {
    bookingVisit += 1;
    resetProposal();
  });
  ui("booking-form").addEventListener("input", resetProposal);

  function bookingFailure(error) {
    if (error.status === 401) {
      resetProposal();
      display("booking-form", false);
      display("booking-login", true);
    }
    label("booking-status", errorText(error));
  }

  bindForm("booking-form", async () => {
    const visit = bookingVisit;
    resetProposal();
    label("booking-status", "Finder ledige tider …");
    const params = new URLSearchParams({service: ui("service-type").value, date: ui("preferred-date").value});
    try {
      const result = await sessionRequest("/customer/slots?" + params);
      if (visit !== bookingVisit) return;
      selectOptions("booking-slot", result.slots.map((slot) => [slot.start, formatDate.format(new Date(slot.start))]), "Vælg en tid");
      label("booking-status", result.slots.length ? "" : "Der er ingen egnede tider den dag. Vælg en anden dato.");
      display("slot-form", result.slots.length > 0);
    } catch (error) {
      if (visit === bookingVisit) bookingFailure(error);
    }
  });

  bindForm("slot-form", async () => {
    const visit = bookingVisit;
    display("accept-form", false);
    ui("accept-form").reset();
    proposal = null;
    try {
      const result = await sessionRequest("/customer/proposals", {
        vehicle: ui("booking-vehicle").value, service: ui("service-type").value, start: ui("booking-slot").value,
      });
      if (visit !== bookingVisit) return;
      proposal = result;
      label("proposal-terms", proposalText(result));
      label("booking-status", "");
      display("accept-form", true);
    } catch (error) {
      if (visit === bookingVisit) bookingFailure(error);
    }
  });

  bindForm("accept-form", async () => {
    if (!proposal || !ui("confirm-check").checked) return;
    const visit = bookingVisit;
    try {
      const result = await sessionRequest("/customer/bookings", {proposal: proposal.id, version: proposal.version, accept: true});
      if (visit !== bookingVisit) return;
      resetProposal();
      label("booking-status", "Booking bekræftet. Reference: " + result.reference);
      display("booking-cases", true);
    } catch (error) {
      if (visit !== bookingVisit) return;
      if (error.status === 409) await loadBooking();
      if (error.status >= 500 || !error.status) {
        label("booking-status", "Udfaldet er ukendt. Prøv samme accept igen, eller se dine bookinger.");
        display("booking-cases", true);
      } else {
        bookingFailure(error);
      }
    }
  });

  function showAccountControls() {
    label("account-title", role === "foreman" ? "Værkførerens bookinger" : role === "customer" ? "Mine bookinger" : "Log ind");
    display("login-form", !role && !localPreview && Boolean(csrf));
    display("logout", Boolean(role));
    display("account-book", role === "customer");
  }

  async function loadCases(message = "") {
    ui("account-cases").replaceChildren();
    showAccountControls();
    label("account-status", message);
    if (!role) return;
    const type = role;
    const value = await sessionRequest("/" + type + "/bookings");
    if (!account.open || role !== type) return;
    if (!value.bookings.length && !message) label("account-status", "Der er ingen bookinger at vise.");
    for (const item of value.bookings) {
      const panel = appendText(ui("account-cases"), "article", "", "case-card");
      appendText(panel, "h3", item.title + " · " + item.vehicle);
      const state = {confirmed: "Bekræftet", cancelled: "Annulleret", completed: "Afsluttet"}[item.status];
      appendText(panel, "p", [
        state + " · " + formatDate.format(new Date(item.start)), item.workshop,
        "Reference: " + item.reference, item.work_order ? "Prøveordre: " + item.work_order : "",
      ].filter(Boolean).join("\n"), "case-detail");
      if (type === "customer" && item.can_cancel) {
        const button = caseAction(panel, "Annullér booking", async () => {
          if (button.dataset.confirm !== "true") {
            button.dataset.confirm = "true";
            button.textContent = "Bekræft annullering";
            return;
          }
          await sessionRequest("/customer/bookings/" + item.reference + "/cancel", {});
          await loadCases("Booking annulleret.");
        });
      }
      if (type === "foreman" && item.can_create_order) {
        caseAction(panel, "Opret prøveordre", async () => {
          await sessionRequest("/foreman/bookings/" + item.reference + "/work-order", {});
          await loadCases("Prøveordren er oprettet.");
        });
      }
    }
  }

  function caseAction(panel, name, onClick) {
    const button = appendText(panel, "button", name, "button button-outline");
    button.type = "button";
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await onClick();
      } catch (error) {
        label("account-status", errorText(error));
        showAccountControls();
        if (!role) ui("account-cases").replaceChildren();
      } finally {
        button.disabled = false;
      }
    });
    return button;
  }

  account.addEventListener("panelopen", async () => {
    if (localPreview) {
      label("account-status", localMessage);
      return;
    }
    try {
      await readSession();
      if (account.open) await loadCases();
    } catch (error) {
      label("account-status", errorText(error));
      showAccountControls();
    }
  });

  account.addEventListener("close", () => {
    ui("login-form").reset();
    ui("account-cases").replaceChildren();
  });

  bindForm("login-form", async () => {
    try {
      if (!csrf) await readSession();
      const value = await sessionRequest("/auth/login", {username: ui("login-name").value, password: ui("login-password").value});
      csrf = value.csrf;
      role = value.role;
      sessionExpires = value.expires_at;
      scheduleSessionExpiry();
      if (account.open) await loadCases("Du er logget ind.");
    } catch (error) {
      label("account-status", error.status === 401 ? "Brugernavn eller adgangskode kunne ikke godkendes." : errorText(error));
      if (error.status === 403) csrf = null;
    } finally {
      ui("login-password").value = "";
    }
  });

  ui("logout").addEventListener("click", async () => {
    try {
      await sessionRequest("/auth/logout", {});
      forgetSession();
      resetProposal();
      await readSession();
      await loadCases("Du er logget ud.");
    } catch (error) {
      label("account-status", errorText(error));
    }
  });
})();
