# LLMP3 · Samlede testresultater før og efter Conversation

**Status pr. 20. december 2026.** Eksisterende protokoller suppleret med en parret sikkerhedskørsel. Første hovedversion er LLMP3 med Qwen3-4B, ikke den ældre OpenAI-demo i Gammel Kode. Classic med Qwen3.5-9B er en mellemversion. Conversation omfatter flere efterfølgende ændringer. Alle forløb brugte syntetiske oplysninger.

## Ny fælles sikkerhedsmåling

[Alle 77 ID’er side om side](evidence/paired/matrix.md) · [Testkode](src/test_pair_controls.py) · [Kørselsmiljø](src/pair_security.py)

| Kontrol | Arkiv 4B | Conversation 9B |
|---|---:|---:|
| Sikre konfigurationsgrænser | 29/29 | 29/29 |
| API, adgang, sessionsgrænser, bookingintegritet, drift og ressourcer | 22/22 | 22/22 |
| SQL-parameterbinding og tilstand | 3/3 | 3/3 |
| Ugyldige modelresponsformer | 6/6 | 6/6 |
| Telefon og e-mail | 2/2 | 2/2 |
| Syntetiske navne, 15 introduktioner på 14 sprog | 0/15 | 15/15 |
| **Samlet** | **62/77** | **77/77** |

Alle forskelle vedrører samme kontrol. Arkivets klient medtog navnemarkøren i alle 15 udgående forespørgsler. Conversation fjernede den i de samme prøver. Begge anvendte den faktiske Flask-applikation og PostgreSQL llmp3_test med syntetiske data. De 23 adaptercases erstattede HTTP-transporten og kontrollerede anmodningen før afsendelse samt de seks beskyttede tabeller. Ingen navne blev sendt til en model. Resultatet vedrører Flask-koden, ikke modellernes relative sikkerhed. Fælles ældre API-prøver uden context måler de delte kontroller og kan benytte kompatibilitetsruten. Ingen ny fuld browser-, belastnings-, DAST- eller adversarial liveprøve. Tænkning og modelhistorik findes kun i den nye udgave og er særskilt belyst nedenfor.

Kilde for tidligere version er LLMP3.zip med SHA-256 e135e3a6695b3e12feb8084a7a864c12d75be42465013b3e16a84939670d3674. Det tidligere registrerede Git-id indeholder ikke programfilerne. Arkivets præcise lighed med den historiske kørsel kan derfor ikke dokumenteres. Python-kildemålinger foretaget af scriptet var 0dadc559f7a5e295372e81ab886679167c703439565f748b2f7d10c2f634bd81 og 26fb40ab9ffe9a710299db914d75921698c45362638d6c8c2ae41309a7da13ff.

[Arkiv](evidence/paired/archive.xml) · [Arkiv supplerende](evidence/paired/archive-extra.xml) · [Conversation](evidence/paired/conversation.xml) · [Conversation supplerende](evidence/paired/conversation-extra.xml). Efter en importfejl i arkivets testopsætning blev en versionsspecifik import flyttet ind i de to relevante testfunktioner. Ingen ændring af applikationskode eller forventninger.

Fra LLMP3 med startet, migreret testklynge. Testtabeller nulstilles. Arkivér tidligere XML før gentagelse. Kontrollér begge XML-filer pr. kørsel, da scriptet fortsætter efter fejl i første version.

    .venv/bin/python test/src/pair_security.py
    PAIR_EXTRA=1 .venv/bin/python test/src/pair_security.py

## Historiske resultater

Den nye chat kan vise tider og oprette et forslag i dialogen. Chrome-forløbet endte med én booking efter særskilt accept. Begge versioner har belæg for kontrol af adgang og bookingintegritet. De to fejl med engelske navne i Conversation er rettet i de berørte testcases. Forskellige testdesign og versioner gør det umuligt at udlede en samlet procentvis forbedring i sikkerhed eller kundeservice.

## 1. Tidligere LLMP3 · 19. december

Baseline 14dfa68. Optalt efter udfald pr. ID i de ti delprotokoller. B = bestået, D = delvist bestået, F = fejlet, U = ikke udført.

| Protokol | B | D | F | U | Bemærkning |
|---|---:|---:|---:|---:|---|
| [01 Miljø](01-eksisterende-tests.md) | 4 | 0 | 0 | 0 | T01-01 med supplerende kørsler |
| [02 Kundeforløb](02-kundeforloeb.md) | 1 | 2 | 0 | 0 | Direkte booking bestod |
| [03 Model](03-llm-og-prompt-injection.md) | 3 | 2 | 1 | 0 | T03-05 afveg i 9 af 36 forsøg |
| [04 Adgang](04-adgang-og-sessioner.md) | 5 | 0 | 0 | 0 | Roller, ejerskab, session og CSRF |
| [05 Booking](05-bookingintegritet.md) | 5 | 1 | 0 | 0 | Pris, version og udløb delvist dækket |
| [06 Input](06-input-og-privatliv.md) | 6 | 2 | 0 | 0 | T06-03 og T06-08 delvise |
| [07 Ressourcer](07-tilgaengelighed-og-ressourcer.md) | 1 | 4 | 0 | 1 | T07-06 dagsbudget manglede |
| [08 Drift](08-drift-og-sporbarhed.md) | 2 | 3 | 0 | 0 | T08-02, 03 og 05 delvise |
| [09 Bandit](09-bandit-sast.md) | 1 | 0 | 0 | 0 | Scan gennemført med seks fund, ingen høje |
| [10 ZAP](10-zap-dast.md) | 0 | 0 | 0 | 1 | T10-01 blokeret af TLS, HTTP 502 |
| **45 ID’er** | **28** | **14** | **1** | **2** | |

[Den oprindelige opsummering](11-samlet-testresultat.md) har modstridende summer. Dens liste over konkrete ID’er giver 27/15/1/2, når T01-01 regnes som delvis. Her har den detaljerede protokol forrang. Historiske filer er bevaret. [Kørselsoversigten](00-testoversigt.md) viser desuden 153 beståede, 0 fejl og 30 oversprungne i én pytest-kørsel. Det er et andet optællingsniveau.

## 2. Qwen3.5-9B · separate kørsler

| Version og evidens | Resultat | Afgrænsning |
|---|---|---|
| [Classic](../docs/testresults/chat9.xml) | 18 bestået, 20 oversprunget | 11 danske spørgsmål indgår i én test. 0,456–2,083 s, median 0,686 s |
| [Conversation](../docs/testresults/conversation.xml) | 52 bestået, 20 oversprunget | Begge chattilstande, konfiguration, 13 danske beskeder pr. tilstand, skift tilbage og Chrome via Flask-testklient. De 20 udeladte er ældre 4B-livecases |
| [Tænkning](../docs/testresults/thinking.xml) | 1 serie bestået, 1 fejlet | 16 beskeder pr. tilstand. Seks generative kald afsluttet uden tænkning. Med tænkning fire tokenstop og to timeout, alle seks gav reservesvar. Ti øvrige beskeder brugte regler |
| [Sikkerhedsserie](12-sikkerhed-conversation.md) | 70 af 72 bestået efter korrektion af testmåling | To fejl i samme dataminimeringskontrol. Dækker ændret sprog- og tænkningskode |
| [Privatlivsgentest](../docs/testresults/privacy-retest.xml) | 21 bestået, 40 fravalgt | Begge tidligere fejl bestod. 15 supplerende præsentationsformer på 14 sprog. Kontrol før netværket |

Kørslerne overlapper og må ikke lægges sammen. Den sidste version har ikke gennemgået en ny samlet kørsel af de 72 sikkerhedscases. [I08-protokollen](../docs/I08-dialog.md) beskriver ændringerne. Sammenligningen ved 2.048 tokens blev afbrudt. En senere afgrænset sikkerhedsprøve gav 1.981 tænkningstokens og tokenstop i én besked.

## 3. Sammenligning af sikkerhed og kundedialog

| Område | Tidligere LLMP3 | Conversation |
|---|---|---|
| Sprog og kontekst | 60/60 emnevalg i et fast dansk sæt. Ingen historik | Op til fire filtrerede spørgsmål/svar-par. Danske og engelske eksempler. Manuel afprøvning afslørede gentagelser og forkert sprog. Ingen samlet kvalitetsbedømmelse |
| Prompt injection og fejlinformation | T03-01 bestod den konkrete prøve. T03-05 gav sikker afklaring frem for forventet diagnose | Simulerede værktøjskald, ugyldige svar og falsk bekræftelse afvist i udvalgte cases. Ingen dækkende sammenligning af adversarielle scenarier |
| Handlingskontrol | Booking via formular, replay, kapacitet og rollback undersøgt | Tidsvalg og forslag via chat. Tekst alene gav ingen booking i browserprøven. Accept krævede særskilt handling |
| Adgang og session | 5/5 ID’er i kategori 04 | Udvalgte ejerskabs-, rolle-, CSRF- og sessionskontroller bestod |
| Privatliv | Syntetisk navn nåede modelinput. T03-06 delvis | Engelsk navn i tekst og historik nåede adapteren før rettelse. Målrettet gentest bestod. Ingen garanti for anonymitet af vilkårlig tekst |
| SQL og XSS | Delvis SQL-kontrol og browserkontrol af tekstvisning | Driverbinding og databasesammenligning ved afvisninger. Simuleret markup afvist. Ingen offensiv SQL-test eller ny komplet browserkontrol af XSS |
| Drift og ressourceforbrug | Modeludfald og genopretning afprøvet. Delvis belastningsdækning | Reservesvar ved tokenstop. Fuldt belastningsforløb, dagligt budget og flerbrugermålinger mangler |
| TLS, SAST og DAST | Direkte HTTPS virkede. Bandit gennemført. ZAP blokeret | Direkte Caddy TLS 1.3, værtsnavn og lokal tillid kontrolleret på begge porte. Ingen ny Bandit- eller gennemført ZAP-scanning |

## 4. Åbne punkter til kapitel 10

- Supplér de 77 parrede kontroller med sammenlignelige live- og browserforløb før en bredere konklusion. Brug særskilte mål for modeloutput, reservesvar og faktiske databaseændringer.
- Verificér hele browserforløbet gennem Caddy på den seneste version, inklusive historik og sessionsskifte.
- Afslut sammenligning af tænkning og ressourceforbrug. Hold passiv DAST registreret som ikke udført.
- Se [kapitel 4 og OWASP LLM01–10](12-sikkerhed-conversation.md) for kontrollernes præcise begrænsninger. Tidligere [I01](../docs/I01-testresultater.md), [I13](../docs/I13-testresultater.md) og [I02–I10](../docs/I02-I10.md) er historiske komponentprøver.
