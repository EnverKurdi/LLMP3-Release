# I13 – Trin 6. Browserverifikation

**18. december 2026. 12 af 12 cases har et bestået seneste resultat.** Kontrollerne kørte i Chrome 159.0.8154.108 med Playwright og reelle HTTPS-forbindelser til Caddy 2.11.9 på `localhost:8443` og `localhost:9443`. Flask kørte med Python 3.14.11. Den midlertidige Chrome-profil betroede kun test-CA’en for `localhost`. [Chromes certifikattillid](https://chromium.googlesource.com/chromium/src/+/main/net/data/ssl/chrome_root_store/faq.md)

| Område | Cases | Observeret resultat |
| --- | ---: | --- |
| Paneler | 2 | Chat og booking åbnede og lukkede på desktop og mobil. Overgangen fra chat til booking virkede. Chatlukning gendannede fokus, og genåbning viste nulstillede bookingfelter. Panelerne sendte ingen data, og localStorage og sessionStorage forblev tomme. |
| HTTPS | 2 | En ren profil afviste begge adresser uden tillid til CA’en. Efter import i testprofilen virkede begge HTTPS-adresser, og Chrome viste Caddys udsteder. Forsøg på frontendens IP-adresse frem for `localhost` blev afvist. |
| CORS | 1 | Den godkendte side kunne læse JSON og gennemføre preflight med `Content-Type`. En ikke-godkendt header blev blokeret. En fremmed origin kunne ikke læse svaret, og separat kontrol af samme serveranmodning gav `403` uden CORS-tilladelse. |
| CSP | 1 | Siden hentede det godkendte API. Chrome blokerede et inline-script, et script fra en anden lokal origin og et kald til den fremmede origin. |
| Cookies | 1 | En syntetisk `localhost`-cookie gjaldt på begge porte. Fetch udelod den. Ved direkte browsernavigation fulgte cookien med til Caddy, men den nåede ikke test-upstream. Caddy fjernede også test-upstreams `Set-Cookie`. |
| API-fejl og genforsøg | 5 | Når Flask blev stoppet, gav Caddy `502`, og siden viste en fejl. Genforsøg virkede efter genstart. En isoleret upstream fremkaldte ugyldig JSON, forkert medietype, ugyldigt svarindhold og timeout. Browseren viste faste fejltekster og kom tilbage til klar status ved genforsøg. |

**Rettet under testen.** CORS-testen ventede først på et HTTP-svar i en browser, der blokerede adgangen til svaret. Gentesten observerede browserens CORS-blokering og målte serverens `403` separat. Cookie-testen medregnede først en automatisk favicon-anmodning. Optællingen blev afgrænset til health-endpointet, og kun cookie-casen blev kørt igen. Begge gentests bestod. De observerede afvigelser lå i testopsætningen.

**Udestående.** Lokal certifikattillid i en almindelig macOS-brugerprofil blev ikke afprøvet. Den separate Firefox-proces kunne ikke starte i testmiljøet. Verifikation af sessionscookies og CSRF hører til I03. Bookingfunktion hører til I06, og udsendelse af chatbeskeder og modelkald hører til I08. Testen dækker I13’s relevante dele af TEST-01, TEST-03, TEST-04, TEST-07 og TEST-08.
