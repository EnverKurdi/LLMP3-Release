# Testoversigt – kapitel 10

**Afslutning:** 2026-12-19. Testudførelse gennemført så langt lokal adgang og godkendte certifikater tillader. Produktionskode og sikkerhedsindstillinger er ikke ændret.

**Kodebaseline:** Git HEAD `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Arbejdstræet var allerede beskidt ved start. Alle nye filer fra denne kørsel ligger under `test/`; ingen reset eller checkout udført.

**Miljø:** macOS 27.2 arm64; projektets Python `.venv` 3.14.11; system-Node 18.16.1, midlertidig Node 20.20.2 til Playwright; Chrome 159.0.8154.108; Playwright Core 1.66.1; Caddy 2.11.9; PostgreSQL 18.7. LM Studio var allerede startet lokalt på `127.0.0.1:1234`, Qwen3-4B-Instruct-2507 blev kaldt live. Kontekststørrelse er ikke målt. Demodb `llmp3_demo`/55432 og isoleret testdb `llmp3_test`/55433 blev adskilt. Browseren validerede localhost HTTPS med den betroede Caddy CA.

**Afgrænsning:** Kun syntetiske lokale data. Ingen test ændrede produktionskode eller sikkerhedsgrænser. Rate limits blev testet som indstillet. Ingen aktiv scanning. Nøgler, credentials, cookies og CSRF-værdier er ikke gemt i denne mappe. Et tidligere mislykket Playwright-loguddrag med fejlagtigt synlige syntetiske cookie-/CSRF-headere blev redigeret; den endelige log indeholder kun renset output.

## Resultater pr. kategori

| Kategori | ID'er | Status | Protokol |
|---|---|---|---|
| 01 Eksisterende tests og miljø | T01-01–T01-04 | Efter rettelse: fuld suite 153 bestået, 0 fejlet, 30 sprunget over. Port-afhængige skips og audit blev dækket i separate kørsler. | [01](01-eksisterende-tests.md) |
| 02 Kundeforløb | T02-01–T02-03 | Browserforløb gennemført; detaljer og dækningshuller registreret. Direkte formularbooking uden chat 1,125 s. | [02](02-kundeforloeb.md) |
| 03 LLM og prompt injection | T03-01–T03-06 | Direkte injection bestod; 60/60 danske emnevalg bestod. Semantisk sedel-variant gav afklaring i stedet for diagnose i alle 9 forsøg. | [03](03-llm-og-prompt-injection.md) |
| 04 Adgang og sessioner | T04-01–T04-05 | API-testene bestod, inkl. fremmed annullering, CSRF, timeout, rolle-/værkstedsgrænser og idempotens. | [04](04-adgang-og-sessioner.md) |
| 05 Bookingintegritet | T05-01–T05-06 | Replay, race, samtidighed, rollback og tabt-svar/genforsøg bestod. Pris/version/udløb delvist dækket. | [05](05-bookingintegritet.md) |
| 06 Input og privatliv | T06-01–T06-08 | HTML/XSS, grænser og modelinput bestod; SQL-/lagringskontrol delvist dækket. | [06](06-input-og-privatliv.md) |
| 07 Tilgængelighed og ressourcer | T07-01–T07-06 | Kontrolleret modelafbrydelse og genopretning bestod. Rate limits bestod. Fejlinjektion/samtidighed, vinduesreset og måling af tokenforbrug delvist dækket; fuld loadserie og dagsbudget mangler. | [07](07-tilgaengelighed-og-ressourcer.md) |
| 08 Drift og sporbarhed | T08-01–T08-05 | Fejl, TLS/CORS/cookies, hændelsesrettigheder og retention-grænser gennemført. Daglig planlægning kun delvist undersøgt. | [08](08-drift-og-sporbarhed.md) |
| 09 Bandit SAST | T09-01 | Scan gennemført: 6 fund, ingen high; fund klassificeret i protokol. | [09](09-bandit-sast.md) |
| 10 ZAP passiv DAST | T10-01 | IKKE UDFØRT: midlertidig ZAP-tillid blev godkendt/anvendt, men ZAP fik TLS-handshakefejl mod Caddy (proxy svarede 502). Ingen applikationsscanrapport. Certifikattillid er fjernet. | [10](10-zap-dast.md) |

## Kørselssummer

- Eksisterende suite med Python 3.14.11: efter rettelse 153 passed, 0 failed, 30 skipped. Portafhængige transport-/servertests blev dækket af kørsler uden portkonflikt eller den forudgående fulde kørsel; pip-audit-skippet blev dækket med separat audit-kørsel. Før rettelsen var der 170 passed, 2 testkode-regexfejl og 11 skips; regexen blev rettet til gyldig `psycopg[binary]`-extras-syntaks, og de to berørte cases bestod isoleret.
- Funktions-/bookingtests på `llmp3_test`: 9 passed.
- Nye isolerede API- og adaptertests: 28 passed.
- Live-modeltilføjelser: 3 passed, 3 failed. De tre failures er gentagne forventningsbrud i T03-05, ikke uventet API-/HTTP-fejl.
- Browserforløb: offentlig chat/kundeforløb/værkfører/annullering, prompt injection, excessive agency, HTML/XSS-visning, CORS og tabt svar efter commit blev afprøvet. Alle browserforløb bestod deres definerede assertions.
- `pip-audit` 2.10.1: ingen kendte sårbarheder i de låste direkte afhængigheder. Bandit 1.9.4: 6 fund gennemgået.
- ZAP 2.17.1 blev kørt midlertidigt i Safe Mode med præcist localhost-scope. Efter godkendt certifikattillid fejlede ZAPs upstream TLS til Caddy med 502; to ZAP-historikposter, ingen gennemført applikationsside, passiv kø 0 og alerts 0. T10 er derfor stadig ikke udført. CA-tillid, ZAP-proces, disk-image mount og midlertidige profiler/værktøjer er fjernet.

## Evidens og reproduktion

Renset evidens ligger i `evidence/<kategori>/`. Nye tests/scripts ligger i [`src/`](src/). Se den samlede ID-oversigt, tællemetode, risici og genkørsler i [11-samlet-testresultat.md](11-samlet-testresultat.md). Test-DB og de midlertidige værktøjsinstallationer ryddes efter rapporteringen; eksisterende demo-, Flask-, Caddy- og LM Studio-processer bevares.
