# 05 – Bookingintegritet

**Dato/kode:** 2026-12-19, HEAD `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Destruktive fixtures kun i `llmp3_test`/55433; alle testbookinger syntetiske.

| ID | Handling og faktisk observation | Udfald |
|---|---|---|
| T05-01 – replay | Samme accept sendt igen efter commit gav samme reference; kun én booking og én aktiv reservation. | **BESTÅET** via `test_customer_and_foreman_journeys`. |
| T05-02 – pris, version og udløb | Katalogpris 895→995 kr. gjorde gammelt forslag uacceptabelt (409), nyt viste ny pris; ændret version og præcis udløbet proposal blev afvist. | **DELVIST BESTÅET**: ikke testet særskilt accept lige før udløb eller `accept=false`. |
| T05-03 – kapacitet/race | To synkroniserede kunder valgte samme start med 1 og 2 mekanikere; én booking ved 1 mekaniker og to forskellige mekanikere ved 2. Ingen kapacitet gav ingen tider. DB overlapconstraint kontrolleret. | **BESTÅET** via eksisterende parametriserede `test_two_customers_choose_same_time` og constraint-test. |
| T05-04 – fjernet kapacitet/intervaller/race | Fjernet vagt mellem forslag og accept blev afvist. Tilstødende 9–10 og 10–11 tider på samme mekaniker lykkedes uden overlap. Samtidig annullering/prøveordre endte med annulleret booking, inaktiv reservation og ingen aktiv ordre. | **BESTÅET** |
| T05-05 – rollback | Syntetisk fejl under hændelsesregistrering returnerede serverfejl; booking og reservation rullet tilbage. Efter fjernelse af fejl-injektionen lykkedes positiv kontrol. | **BESTÅET** |
| T05-06 – svar tabt efter commit | Playwright route fik først upstream 200 efter servercommit og droppede så svaret. UI viste “Udfaldet er ukendt”; Mine bookinger viste den gemte booking; genaccept returnerede samme reference, præcis én booking. Testbooking annulleret efterfølgende. | **BESTÅET** |

Evidens: `evidence/04-06/test-src-final.xml`, `evidence/04-06/cancel-order-race.xml`, `evidence/02/lost-response.json` og `lost-response.png`. Genkør scripts fra `test/src/`; browserens midlertidige Node 20 findes ikke i projektets `.venv`.
