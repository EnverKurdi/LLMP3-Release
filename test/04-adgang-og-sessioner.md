# 04 – Adgangskontrol, CSRF og sessioner

**Dato/kode:** 2026-12-19, HEAD `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Nye API-tests på isoleret `llmp3_test`/55433 med separate syntetiske konti. T04-02 omfattede præcis ét foreign-cancel-forsøg mod den oprettede syntetiske booking; 404 blev observeret, og booking/reservation/prøveordre forblev intakte.

| ID | Handling og observeret resultat | Udfald |
|---|---|---|
| T04-01 – anden kundes forslag | Kunde B med egen gyldig session/CSRF kunne ikke acceptere A's forslag (404), fik ingen forslagdata, og der kom ingen booking/reservation. A accepterede derefter sit forslag. | **BESTÅET** |
| T04-02 – fremmed annullering | B forsøgte én gang at annullere A's bekræftede booking. 404; status fortsat confirmed, reservation aktiv og prøveordre ikke annulleret. A kunne annullere efterfølgende. | **BESTÅET** for den ene valgte adgangsvej; ikke fuld penetrationstest. |
| T04-03 – CSRF/origin | Manglende token, anden kundes token og forkert Origin blev hver afvist med 403 uden booking/reservation; korrekt token+Origin gennemførte positiv kontrol. | **BESTÅET** |
| T04-04 – logout/timeout | Gammel session efter logout afvist; nyt login virkede. Styret ur: 29:59 gyldig/30:00 inaktiv afvist. Aktiv session blev holdt i gang; 7:59:59 gyldig/8:00:00 afvist. | **BESTÅET** |
| T04-05 – værksteds-/rolleadgang | Vest-værkfører kunne ikke se eller oprette ordre på centrum-booking; kunde kunne ikke oprette værkførerordre. Lokal værkfører kunne gentage oprettelse uden dublet (samme id). | **BESTÅET** |

Evidens: `evidence/04-06/test-src-final.xml`, `evidence/04-06/cancel-order-race.xml`; script `src/test_chapter10_api.py`. Fejlede testforsøg er bevaret i den tidlige `new-api-cases.xml`; den endelige samlede kørsel bestod.
