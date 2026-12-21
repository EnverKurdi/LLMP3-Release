# I01 – Testresultater for Flask-API og sikker opstart

De 49 supplerende pytest-cases har alle et bestået seneste resultat. Ved den sidste rettelse blev kun de to berørte chunked-cases kørt igen. Begge accepterede 16.383 og 16.384 bytes JSON og afviste 16.385 bytes med `413`, direkte gennem Waitress og gennem Caddy.

## Testmiljø og afvikling

- 18. december 2026 på macOS 27.2.1 (26B131), arm64. Python 3.14.11 og pytest 9.2.0 i projektets `.venv`.
- Flask 3.1.3, Flask-Cors 6.0.5, Waitress 3.0.2, Pydantic 2.14.4, python-dotenv 1.2.4, Werkzeug 3.1.9, pip 26.3 og pip-tools 7.7.0. Caddy 2.11.9 og pip-audit 2.10.1 i et midlertidigt værktøjsmiljø.
- Git-baseline `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Implementeringen, testene og denne dokumentation lå lokalt uden commit. Arbejdstræet indeholdt også en ændret `.DS_Store` samt den lokale rapport og implementeringsliste.
- Syntetiske testværdier, `APP_ENV=testing`, `APP_LLM_MODE=simulated` og midlertidige hemmeligheder. Isolerede Flask-instanser til test-routes og en midlertidig kopi af backend til POST-integration. Ingen test-route blev tilføjet den almindelige app.
- Enheds- og integrationstests med normaladfærd, afvisning, grænseværdier, ugyldigt input, en 64 KiB-anmodning og regressionstests. Flask test_client kontrollerede status, svar, headers og sideeffekter. Proces- og TLS-test brugte rigtige lokale forbindelser. Mock-kontrollen af modelkald observerede Python-socketkald og DNS-opslag ved factory og health. [Flasks testvejledning](https://flask.palletsprojects.com/en/stable/testing/) · [Pytest-parametrisering](https://docs.pytest.org/en/stable/how-to/parametrize.html)

| Afvikling | Cases | Bestået | Fejlet | Tekniske fejl | Oversprunget | XFAIL | Tid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Tidligere suite, genbrugt evidens | 100 | 98 | 0 | 0 | 1 | 1 | 0,83 s |
| Nye cases, første kørsel | 49 | 45 | 4 | 0 | 0 | 0 | 9,54 s |
| Gentest af testopsætning | 2 | 2 | 0 | 0 | 0 | 0 | 5,72 s |
| Gentest af chunked overførsel | 2 | 2 | 0 | 0 | 0 | 0 | 0,50 s |
| Seneste resultat pr. supplerende case på tværs af kørslerne | 49 | 49 | 0 | 0 | 0 | 0 | — |

Tekniske fejl i tabellen betyder JUnits `errors`. To af de fire første testfejl skyldtes testopsætningen. De to øvrige skyldtes optællingen af chunked nyttelast i Waitress. Begge målrettede gentests bestod. Se [fejl og forbedringer](I01-fejl-og-forbedringer.md).

83 kravbundne I01-test-ID'er og 49 supplerende pytest-cases måler forskellige ting. Parametrisering giver flere cases pr. ID, og enkelte cases dækker flere ID'er. De 100 tidligere cases blev fravalgt ved den supplerende kørsel. [JUnit XML](testresults/I01-results.xml) indeholder den supplerende kørsel og begge målrettede gentests med deres tidsangivelser. De tidligere 100 cases har den tidligere konsolafvikling som evidens. POST-integrationstestene blev flyttet til `test_i01_transport.py` mellem kørslerne for at isolere processernes fixture-levetider.

## Sporbarhed og observeret resultat

Sporbarheden bygger på afsnit 7.3–7.4 og 8.5–8.6 i projektrapporten. Adgangstesten dokumenterer I01's serverbaserede standardafvisning. Identitet, roller og ejerskab hører til I03. [Projektrapporten](../../Projekt_Rapport-kapitel-1-til-8.docx) · [Implementeringslisten](../../Implementeringsliste.md#i01--flask-api-projektstruktur-og-sikker-opstart)

| I01-ID | Rapportkrav | Testkode og resultat |
| --- | --- | --- |
| T01–T13 | SR-11–13, QAS-08, TEST-08 | `test_config.py`, `test_server.py`, `test_i01_delta.py`, `test_i01_transport.py`. Factory og processtart virkede. Den isolerede proces kunne starte med kun backend-filer. Ugyldig, manglende eller ukendt konfiguration blev afvist, og ugyldig konfiguration stoppede WSGI-entrypointet. 63 og 65 hex-tegn blev afvist og 64 accepteret. |
| T14–T19 | SR-10, PR-01, TEST-07 | `test_api.py`, `test_i01_delta.py`. Offentligt health gav `200` og kun `{"status":"ok"}` som JSON. Ukendt route og forkert metode gav `404` og `405`. Appens route-map og opslag af HTML, CSS og JavaScript stemte med API-afgrænsningen. |
| T20–T28 | SR-11–13, TEST-07–08 | `test_api.py`, `test_i01_delta.py`. Godkendt origin fik eksplicit CORS og credentials. Andre origins fik ingen læsetilladelse. Wildcard og HTTP blev afvist i konfigurationen. Preflight og CORS på fejl blev kontrolleret. Browserkontrollen afventer I13. |
| T29–T34 | SR-10, PR-01, TEST-07 | `test_api.py`, `test_i01_delta.py`. Offentlig route virkede, og beskyttet route gav `403` både direkte og med godkendt origin. Afvist POST kaldte ikke routefunktionen. `404` og `405` blev bevaret. |
| T35–T45 | SR-07–08, PR-01–03 | `test_validation.py`, `test_i01_delta.py`. Streng JSON-validering med typekontrol afviste primitive værdier og gav de forventede `400`, `415` og `422`. GET og OPTIONS fungerede uden JSON-body. |
| T46–T51 | SR-07–08, TEST-07–08 | `test_validation.py`, `test_server.py`, `test_i01_delta.py`, `test_i01_transport.py`. UTF-8-JSON med danske tegn og emoji bestod op til 16.384 bytes med `Content-Length`. 16.385 bytes og 64 KiB gav `413` på alle tre lag. Efter rettelsen accepterede Waitress og Caddy 16.383 og 16.384 bytes chunked JSON og afviste 16.385 bytes med `413`. Flask test_client observerer WSGI-input og validerer derfor body-størrelse uden HTTP-chunkindramning. |
| T52–T62 | SR-07–08, SR-11–13, PR-01–03, TEST-07 | `test_api.py`, `test_validation.py`, `test_server.py`, `test_i01_delta.py`. Flask gav de 12 forventede problemkoder, sikre svar og de forventede headers. Ugyldig Host blev afvist. Transportlaget afviste for store anmodninger før Flask med `text/plain` fra Waitress. Caddy gav `application/problem+json` til HTTPS-klienten. |
| T63–T68 | SR-13, PR-01–03, QAS-07–09, TEST-07–08 | `test_config.py`, `test_api.py`, `test_server.py`, `test_i01_delta.py`, `test_i01_transport.py`. Den syntetiske opstartssecret var fraværende i procesloggen. Markører for body, cookie, token, adgangskode og exception var fraværende i Flask-svar og log. Factory og health bestod med blokerede netværks- og SQLite-kald. |
| T69–T75 | SR-11–13, QAS-08–09, TEST-08 | `test_dependencies.py` og tidligere miljøkontrol. Begge låsefiler havde versions- og SHA-256-låste poster. Begge kunne installeres i hver sit friske virtuelle miljø med `--require-hashes`. `pip check`, versionskontrol, Git-udelukkelse og `0600` var bestået tidligere. Skabelonens secret-felt var tomt. pip-audit rapporterede ingen kendte fund for udviklingslåsen ved opslaget. |
| T76–T83 | SR-13, PR-01–03, TEST-07–08 | `test_server.py`, `test_i01_transport.py`. Caddyfile validerede tidligere. HTTPS-proxy på port 8443 virkede med Caddys midlertidige CA og verificeret API-værtsnavn. Ukendt CA og forkert værtsnavn blev afvist. Indsendte videresendte værdier ændrede ikke klientidentitet, protokol eller vært. `lsof` bekræftede, at processernes lyttere var på loopback. |

## Begrænsninger og næste integration

- HTTPS-standardport 443 er fortsat uverificeret. Den tidligere kørsel fik `Permission denied`. Den supplerende kørsel brugte 8443 med en midlertidig Caddy-konfiguration, et CA-certifikat i testmappen og direkte loopback-forbindelse. Projektets Caddyfile peger fortsat på standardporten.
- Gentesten af chunked overførsel omfattede de to tidligere fejlende POST-cases med grænseværdierne 16.383, 16.384 og 16.385 bytes. Den oprindelige suite på 100 cases forbliver historisk evidens.
- Browserbaseret CORS og frontend-integration afventer I13. Login, roller og ejerskab afventer I03. Testene af logning, dataminimering og modelkald gælder I01's opstart, health og de isolerede testroutes. De giver ingen evidens for senere behandling af dialog- eller persondata.

Nye cases kan vælges fra projektmappen med `.venv/bin/python -m pytest -m i01_delta -v -ra`. Netværkstestene bruger de lokale porte 8000 og 8443, og geninstallation samt audit kræver adgang til pakkekilden. `LLMP3_PIP_AUDIT` kan pege på pip-audit i et isoleret værktøjsmiljø.
