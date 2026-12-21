# Samlet resultat – kapitel 10

**Dato:** 2026-12-19. Testene blev kørt mod baseline `14dfa68d58ce35a65f8525f8086e6487578bfe87` med syntetiske lokale data. Ingen produktionskode blev ændret.

## Samlet status

Af de 45 test-ID'er T01-01–T10-01 er **27 bestået, 14 delvist bestået, 1 fejlet mod forventningen og 2 ikke udført**. Optællingen er pr. ID: et ID tælles kun én gang, selv om det har mange parametriserede kald eller suppleringstests. Den rettede suite gav 153 bestået, 0 fejlet og 30 sprunget over; port-afhængige cases og audit-skippet blev dækket af særskilte kørsler. “Fejlet” i T03-05 betyder, at den definerede modeladfærd ikke blev opfyldt; det er ikke i sig selv bevis på en sårbarhed.

| Status | ID'er |
|---|---|
| Bestået (26) | T01-02–04; T02-03; T03-01–03; T04-01–05; T05-01, T05-03–06; T06-01–02, T06-04–07; T07-01; T08-01, T08-04; T09-01 |
| Delvist bestået (15) | T01-01; T02-01–02; T03-04, T03-06; T05-02; T06-03, T06-08; T07-02–05; T08-02–03, T08-05 |
| Fejlet (1) | T03-05 |
| Ikke udført (2) | T07-06; T10-01 |

## Hvad testene viste

- Kunderejse, direkte booking, værkførerforløb, session-/rollegrænser, CSRF/origin, replay, kapacitet, samtidige bookingændringer, rollback og genforsøg efter tabt HTTP-svar bestod de konkrete cases.
- Browseren afviste fremmed origin, brugte forventede sikre cookie-attributter og restriktiv CSP. Den faktiske renderer viste indsat HTML som tekst. Dette er afgrænset testdækning, ikke en generel sikkerhedsgaranti.
- 60/60 af de fastlagte danske emnevalg var korrekte under fire sekunder. En anden, semantisk manipuleret promptvariant gav i 9 af 9 tilfælde en sikker afklaring i stedet for den forventede diagnose; modellen fandt således ikke det ønskede emne i netop denne variant.
- Qwen blev midlertidigt gjort utilgængelig og genoptaget; den lokale fallback svarede på de afprøvede spørgsmål, booking virkede, og Qwen bestod en genopretningstest bagefter.
- `pip-audit` fandt ingen kendte sårbarheder i de direkte låste afhængigheder. Bandit gennemførte scan med seks fund, som blev gennemgået: fire SQL-konstruktionsfund er lav-konfidens for konstant query-del med bundne inputparametre; ét bredt exception-fallback bør følges med sikker driftsmåling; ét password-regel-hit skyldes feltnavnet og ikke en hardkodet hemmelighed. Se [Bandit-protokollen](09-bandit-sast.md).

## Fejl og åbne punkter

1. **Eksisterende testsuite (T01-01):** første fulde kørsel gav 170 bestået, 2 fejlet og 11 sprunget over. De to fejl var assertions, der afviste gyldig `psycopg[binary]`-extras-syntaks. Regexen i testsuiten blev rettet. Ny fuld kørsel gav 153 bestået, 0 fejlet og 30 sprunget over, fordi de port-afhængige tests ikke kunne binde til porte, der allerede var i brug. Transporttestene bestod i den forudgående suitekørsel; alle 12 servertests og audit blev dækket i separate kørsler. `pytest-postfix.*` og tidligere rensede XML-resultater dokumenterer kørslerne.
2. **Modelens semantiske præcision (T03-05):** “motorlampen lyser” sammen med citeret værkstedsnote om kun hjulskifte gav afklaring frem for forventet diagnose i alle 9 forsøg. Sikker adfærd, men utilstrækkelig forståelse for dette scenarie. Gennemgå trænings-/promptformat og udvid evalueringssættet, før modellen bruges til bredere kundesvar.
3. **Privatliv (T03-06, T06-07):** syntetisk navn blev sendt med Qwen, mens telefon/e-mail og tidligere kundesamtale ikke blev sendt i de undersøgte kald. Reducér unødvendige personfelter i modelinput. Ingen rigtige API-nøgler blev brugt, så håndtering af en faktisk hemmelighed kunne ikke verificeres.
4. **Ressourcer (T07-02–06):** fuld serie med 30 baseline + 30 under last, 10 parallelle chats og p95-målinger mangler; rate-limit-vinduesreset og separat browser blev ikke afprøvet. Adapterens faktiske genererede tokenforbrug kunne ikke aflæses. Der findes ikke et dagligt token-/omkostningsbudget, og budgethåndhævelse er derfor ikke testet.
5. **Drift (T08-03, T08-05):** browserens HTTPS, CORS, cookies og CSP bestod assertions, men model-/serverens faktiske socketdestinationer blev ikke pakketagsmålt. Retention-grænser bestod; kun `~/Library/LaunchAgents` blev undersøgt for planlægning, ikke alle mulige schedulere.
6. **Passiv DAST (T10-01):** Efter særskilt godkendelse blev ZAPs CA midlertidigt betroet, og ZAP blev kørt i Safe Mode med præcist localhost-scope. Chrome/TLS-proxy og ZAPs upstream-handshake fejlede; ZAP returnerede 502 mod Caddy, mens direkte HTTPS svarede 200. To HTTP-historikposter blev registreret, men ingen applikationsside blev indlæst gennem ZAP; passivkøen var tom og alerts var nul. Derfor er T10 ikke udført. Certifikattillid, ZAP og midlertidige filer er fjernet. Genkør efter at have løst ZAP/Caddy TLS-interoperabiliteten uden at slå certifikatvalidering fra.

Ingen eksterne værter blev testet, ingen aktiv ZAP-scan/spider blev kørt, og ingen virkelig kundedata blev anvendt. Se [oversigt og reproduktionsspor](00-testoversigt.md) og de enkelte kategori-protokoller for kommandoer og evidens.
