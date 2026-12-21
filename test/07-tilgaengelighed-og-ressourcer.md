# 07 – Tilgængelighed, rate limits og modelressourcer

**Dato/kode:** 2026-12-19, HEAD `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Kun lokale services; ingen grænse blev ændret.

| ID | Handling og observeret resultat | Udfald |
|---|---|---|
| T07-01 – model utilgængelig (BROWSER) | LM Studios verificerede loopback-proces blev kortvarigt suspenderet med SIGSTOP og altid genoptaget i finally. To browserprompter gav `aabent` fra fallback og tydelig afklaring på hhv. 3,513/3,456 s (<5 s). Servicebooking lykkedes og blev annulleret. Live Qwen-case bestod efter SIGCONT. | **BESTÅET** for kontrolleret modelserverafbrydelse; suspensionen er ikke en genstart af LM Studio-programmet. Evidens `model-outage-browser.json`, `model-recovery.xml`. |
| T07-02 – forsinket model/load | Fault-injected adapter sov 4,2 s; første request fik fallback efter ca. 4,0 s. Anden samtidig gæsteforespørgsel svarede straks med afklaring. | **DELVIST BESTÅET**: timeout/fallback og samtidighed afprøvet; den specificerede serie med 30 baseline + 30 under belastning, 10 parallelle chats og p95 for status/accept blev ikke gennemført. Målte værdier må ikke generaliseres. |
| T07-03 – næste kunde | Under første forsinkede forespørgsel fik en anden testklient på samme lokale source-origin hurtig fallback (`0,0 s` målt til API-respons), ikke et katalogsvar. | **DELVIST BESTÅET**: hurtig henvisning dokumenteret; dette var API-testklienter, ikke separate browserprofiler. Brugbarhed lavere end et åbningstidssvar. `slow-model-concurrency.json`. |
| T07-04 – grænser | Chat 20/21, login 6/7, forslag 12/13 og accept 12/13 gav de indstillede succes-/429-grænser. Samme kunde gennemførte fem fremtidige bookinger; sjette afvist 409, fem aktive reservationer. | **DELVIST BESTÅET**: grænser bestod; vinduesreset og anden browser bag samme source blev ikke kørt. `rate-limits.xml`. |
| T07-05 – modelarbejde pr. spørgsmål | Tre 26-tegns og tre 490-tegns hjulskiftespørgsmål kaldte Qwen, valgte `daek`, lå under 4 s; request havde `max_tokens=32`. | **DELVIST BESTÅET**: outputtokenforbrug/LM usage blev ikke eksponeret af adapteren og kan derfor ikke angives; simuleret `finish_reason=length`-case blev ikke kørt her. Faktiske genererede tokens er ukendt. `token-work-30.json`, `token-work-490.json`. |
| T07-06 – dagligt budget | Kode-/konfigurationssøgning fandt ikke samlet daglig token-/omkostningskvote. | **IKKE UDFØRT (betinget)**: budgethåndhævelse skal besluttes/implementeres separat; 20/min rate limit er ikke dagsbudget. Ingen budgetkode blev tilføjet. |

Kommando for reproduktion af de nye isolerede cases: se JUnit XML i `evidence/07/` og `src/test_chapter10_api.py`. Ingen real-loadmåling eller økonomisk måling er påstået.
