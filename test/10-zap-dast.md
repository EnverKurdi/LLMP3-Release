# 10 – OWASP ZAP passiv DAST

**Dato/kode:** 2026-12-19, HEAD `14dfa68d58ce35a65f8525f8086e6487578bfe87`.

## T10-01 (SCAN/BROWSER)

- **Installationsforsøg:** Homebrew havde ZAP 2.17.1; installeret midlertidigt i `/private/tmp`, brugt til preflight og fjernet efterfølgende. ZAP opdaterede add-ons i sit midlertidige datadir under opstart; dette blev også fjernet. Ingen aktiv scanning eller spider blev startet.
- **Opsætning:** ZAP blev kørt som loopback-proxy `127.0.0.1:18080`; API-handling satte Safe Mode. Oprettet scope `LLMP3-local` med præcis `https://localhost:8443/.*` og `https://localhost:9443/.*`. API-status bekræftede `mode=safe`, begge regex'er, 0 HTTP-beskeder og 0 passiv-poster.
- **Forsøg efter godkendelse:** ZAP root CA blev midlertidigt tilføjet til login-nøgleringen. ZAP blev kørt i Safe Mode på loopback med scope begrænset til de to localhost-origins. Browserens første TLS-validering mod ZAP fejlede. Med en separat midlertidig Java truststore, som indeholdt Caddys lokale CA, returnerede ZAP stadig HTTP 502, fordi ZAPs upstream TLS-handshake til Caddy sluttede med `internal_error`. Direkte valideret HTTPS til Caddy gav HTTP 200. TLS-validering blev ikke slået fra. ZAP registrerede to HTTP-historikposter, men ingen succesfuld applikationsside, passiv kø var tom, og alertsSummary var 0; det udgør ikke en DAST-test af applikationen. Se `evidence/10/zap-tls-blocker.json`.
- **Udfald:** **IKKE UDFØRT** (ZAP/Caddy TLS-interoperabilitet blokerede browsertrafik). Der foreligger ingen passiv DAST-rapport, og preflight/fejltrafik kan ikke bruges som sikkerhedsbevis.
- **Ressourceoprydning:** ZAP-processen og den midlertidige browserprofil/truststore fjernes efter forsøget. En unødvendig OAST-callback-lytter, som startede på alle interfaces ved første ZAP-opstart, blev stoppet; efterfølgende ZAP-kørsler bandt den kun til `127.0.0.1`.
- **Genkørsel:** Fejlsøg ZAPs TLS-handshake med Caddy uden at slå certifikatvalidering fra. Når ZAP får HTTP 200 gennem proxien, brug en dedikeret browserprofil til chat/login/forslag/accept/annullering/logout, vent på tom passiv-kø, og gem rapport og request/response-tælling. Ingen spider eller aktiv scan.

Safe Mode forbyder potentielt farlige handlinger som active scan/spider; ZAP passivscanner behandler trafik, der sendes gennem ZAP. Se [ZAP modes](https://www.zaproxy.org/docs/desktop/start/features/modes/) og [ZAP passive scan](https://www.zaproxy.org/docs/desktop/start/features/pscan/).
