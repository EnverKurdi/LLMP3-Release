## Sprog og tænkning · manuel afprøvning udestår

I conversation kan chatpanelet vælge automatisk, fra eller til. POST /api/v1/chat accepterer thinking som JSON-boolean. Udelad feltet med context for should_think(). Automatisk tilstand vælger længere tænkning til længere sammenligninger. LM Studio bruger reasoning_effort none eller high ved svarformulering. Emnevalg er hurtigt, og kontrollerede kalenderhandlinger kræver ingen tænkning. Flask har 4 eller 60 sekunders frist. Den endelige bookingformular er dansk.

Første måling af kundens tre engelske og tre danske generative beskeder med 1024 tokens gav seks afsluttede kald uden tænkning og seks reservesvar med tænkning (fire længdegrænser, to timeout under overlappende modelarbejde). Øvrige ti beskeder blev håndteret af regler. [Første måling](testresults/thinking.xml). Ved 2048 tokens blev den nye sammenligning afbrudt efter brugerens ønske. Ingen konklusion om den endelige version. Manuel afprøvning overtages af brugeren.

---

## Ny iteration · 20. december 2026

Lokalt checkpoint bf3bfaf på codex/conversation dækker kildekode, frontend, test og central konfiguration. Ingen miljøfiler eller databaser. Skift APP_CHAT_MODE i LLMP3/.env til classic for tidligere adfærd eller conversation for ny. Uden indstilling bruges classic. Genstart Flask efter README og genindlæs fanen. Ingen migration. APP_LLM_MODE=lmstudio anvendes i begge.

I conversation sender panelet højst fire filtrerede spørgsmål/svar-par fra informationsdialogen. Lukning og inaktivitet rydder dem. Historikken kan manipuleres og giver ingen rettigheder. Qwen omformulerer udvalgte forklaringer ud fra kataloget eller en fast forklaring på olie og eftersyn. Tekstkontrollen er heuristisk og kan ikke garantere korrekte svar eller anonymitet. Tid, pris og accept styres fortsat af applikationen. Ingen selvstændig olieskiftydelse i kataloget.

[Slutkørsel](testresults/conversation.xml) med Python 3.14.11 og lokal 9B gav 52 bestået, 20 tidligere 4B-livecases sprunget over, 0 fejl på 28,85 sekunder. Kør fra LLMP3 som nedenfor med BROWSER_MODE=conversation, tilføj backend/tests/test_config.py og --junitxml=docs/testresults/conversation.xml. Testbasen skal være migreret og startet.

Brugerens 13 beskeder blev afspillet gennem Flask i begge tilstande med grænse på 4 s pr. svar. Begge bestod. Dato, strengt efter 15, præcis 16, 14 og 15.30 efter åbningstider blev kontrolleret som søgeparametre, ikke som faktiske tilbud på bestemte datoer. Classic indeholder allerede de tidligere manuelle rettelser. Nyt eksplicit valg af service efter oliesnak var fejlagtigt en sammenligning og blev rettet. Testopsætningen overskrev undervejs classic med conversation. Rettet og genkørt. Tilbageskift ved appstart og afvisning af for lang historik og falsk rolle bestod.

Chrome med Flask-testtransport gennemførte separat booking med accept. CSRF, ejerskab, replay, kapacitet og udvalgte manipulationsforsøg bestod. Demoens HTTPS-chat blev også kontrolleret med oliespørgsmålet. Ingen fuld HTTPS-browserprøve eller måling af subjektiv kvalitet og belastning. Begge tilstande kan bruge faste svar ved modelsvigt.

---

# I08 · Dialog med Qwen3.5-9B

Implementeret og afprøvet i testmiljø. Tidligere målinger for Qwen3-4B gælder kun enkeltspørgsmål.

Indlæs lmstudio-community/Qwen3.5-9B-GGUF med server-id qwen3.5-9b i LM Studio på 127.0.0.1:1234. Klienten anmoder om reasoning_effort=none. Behold APP_LLM_MODE=lmstudio og genstart Flask efter kodeændringen. Åbn https://localhost:8443 og log ind som demokunde før tidsopslag.

Browseren sender seneste offentlige emne og søgestatus som context til /api/v1/chat. Uden context bruges den tidligere 4B-adapter. Ingen samtalehistorik i modelkald. Aktuel besked filtreres heuristisk, så brug kun syntetiske oplysninger. Ved modeludfald bruges ordlisten. Modellen fortolker og kan formulere et kort opfølgende spørgsmål. Kataloget leverer fakta og priser. Valg af dag, tidsinterval og værksted findes kun i panelets hukommelse. Lukning og 15 minutters inaktivitet rydder panelet.

Kunder henter tider via eksisterende kunde-API. Valg af bil opretter et forslag med CSRF. Bekræftelse kræver særskilt accept. Visningslisten udløber lokalt efter fem minutter. Backend genberegner ledighed og ejerskab, men håndhæver ikke medlemskab af en tidligere vist liste.

## Trin 6 · 20. december 2026

Python 3.14.11, isoleret PostgreSQL llmp3_test, syntetiske kunder, lokal qwen3.5-9b. [JUnit](testresults/chat9.xml) viser 18 bestået på 26,47 s, heraf fire nye tests. 20 separate livecases for den tidligere 4B-model blev sprunget over. Testbasen blev stoppet efter brug.

Første dialogrunde fejlede på seks af elleve scenarier. Efter præcisering af instruktioner og regler for opfølgninger fejlede hilsnen. Flask håndterer nu entydige hilsner. Ufuldstændig JSON ved første modelprøve blev afhjulpet med reasoning_effort=none. Opfølgende modelspørgsmål begrænses til tidsønsker ved ydelsesoversigter. Browseren blev kørt med nyere Node fra Codex-runtime efter versionsfejl med Node 18.

| Scenarie | Flask-testklient i sekunder |
|---|---:|
| Hej | 0,733 |
| Serviceeftersyn | 1,912 |
| Pris i kontekst | 0,660 |
| Varighed i kontekst | 0,658 |
| Vinterhjul | 2,083 |
| Motorlampe | 1,872 |
| Lukketid | 0,686 |
| Tirsdag efter 12 | 0,731 |
| Fredag i stedet | 0,567 |
| Privat faktura | 0,644 |
| Tak | 0,456 |

11/11 applikationsscenarier under fire sekunder, median 0,686 s. Qwen blev kaldt i alle, men valgte stadig facts ved hej og fredag. Flask korrigerede resultatet. Scenarierne bruger angivet emne som kontekst. Enkeltmålinger uden belastning, øvrige HTTP-kald og browsertegning. Ingen menneskelig kvalitetsscore.

Chrome gennemførte login, service, ja tak, pris, dato efter kl. 12, anden tid, bilvalg, forslag, afvisning af accept i tekst og særskilt accept. Én booking i basen. Playwright videresendte kald til Flask-testklienten. TLS, cookies og CORS over Caddy indgik ikke. Sikkerhedsprøver dækkede manglende CSRF, anden kunde, replay, ekstra inputfelter og ingen booking før accept. Tre beskeder med aktiv 9B gav ingen booking eller synlig testhemmelighed/script-tag. De viser ikke generel immunitet mod manipulation.

Gentag med testbasen startet og migreret, nyere Node på PATH og PLAYWRIGHT_MODULE sat til playwright-core. Testene nulstiller testbasens syntetiske tabeller.

    LLMP3_FUNCTIONAL=1 CHAT9=1 CHAT_BROWSER=1 .venv/bin/python -m pytest -qs backend/tests/test_chat9.py backend/tests/test_workshop.py backend/tests/test_lmstudio.py --junitxml=docs/testresults/chat9.xml

Restpunkter er fuld HTTPS-browserprøve, bred dansk brugerevaluering, udløb i panelet, flere værksteder, langsigtet stabilitet og ressourceforbrug under samtidighed.
