# 02 – Kundeforløb og værkfører

**Dato/kode:** 2026-12-19, HEAD `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Syntetisk lokal demo, Chrome 159, Playwright 1.66.1, live Qwen og localhost HTTPS.

## T02-01 – chat til booking (BROWSER + EXIST)

- **Handling:** Eksisterende `backend/tests/browser_workshop.cjs`: offentlig chat med kilde/version, bookingformular, kunde-login, service/bil/tid, vilkår og særskilt accept. Funktionel API-test verificerede reservation først ved accept.
- **Forventet/observeret:** Katalogkilde vises; forslag før accept; efter accept kan kunden og værkføreren se samme booking. Browserflow og eksisterende DB-rejse bestod. Det præcise fredagsspørgsmål, kontrollen af værkførerlisten før accept og komplet felt-for-felt sammenligning blev ikke særskilt logget i browserkørslen.
- **Udfald:** **DELVIST BESTÅET** (end-to-end flow bestod; enkelte eksplicitte browserobservationer mangler). Evidens `evidence/02/browser-workshop.json`, `evidence/01/pytest-workshop.xml`.

## T02-02 – værkfører, prøveordre og annullering (BROWSER + EXIST)

- **Handling:** Browserflow oprettede prøveordre hos værkfører; kunden annullerede; begge views opdateredes. Isolerede API-tests inspicerede booking, reservation og prøveordre under annullering.
- **Observeret:** UI-flow bestod. API- og retentiontests bekræftede, at annullering frigiver reservation og annullerer prøveordre. Browser-screenshot/DB-udtræk fra samme browserbooking blev ikke gemt; unødvendige chatoplysninger blev ikke overført til ordren i de testede flows.
- **Udfald:** **DELVIST BESTÅET**. Evidens `browser-workshop.json`, `test-src-final.xml`, `retention-boundaries.json`.

## T02-03 – booking uden chat (BROWSER)

- **Handling:** `test/src/browser_lost_response.cjs`; direkte formularflow uden chat, fra forside til bekræftet booking. Tiden målt med `Date.now()`.
- **Observeret:** 1,125 s til den første acceptanmodning; pris på 895 kr. fremgik af vilkår. Testen droppede bevidst svar efter serverens HTTP 200-commit, viste “Udfaldet er ukendt”, genforsøgte samme accept og fik samme reference og én booking. Testbooking annulleret efterfølgende.
- **Udfald:** **BESTÅET** for direkte vej og tabt-svar-underforløb. Enkelt observation er ikke brugerstudie. Evidens `evidence/02/lost-response.json`, `lost-response.png`.
