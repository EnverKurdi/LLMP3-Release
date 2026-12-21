# Sikkerhed i Conversation · 20. december 2026

## Opfølgning på LLM02 og kapitel 4.3

Begge tidligere fejl bestod ved målrettet gentest. [JUnit for privatliv](../docs/testresults/privacy-retest.xml) viser 21 bestået, 40 fravalgt. Ingen fuld genkørsel. Originale målinger er bevaret nedenfor.

Fælles privacy.scrub behandler aktuel besked før klassifikation og formulering, begge sider af historikken ved gensendelse og turn før returnering. De 15 supplerende cases omfatter 14 sprog, syntetiske sammensatte navne, telefon og e-mail. Kontrollen opsamler JSON før netværket ved begge modeladaptere og bekræfter at øvrig tekst er bevaret i disse eksempler. Ingen levende model eller database anvendt. Fritekst uden genkendt præsentationsform kan fortsat indeholde personoplysninger. Regler kan også fjerne relevant tekst. Rå tekst i det åbne chatpanel er ikke omfattet.

    CONTROL_TEST=1 .venv/bin/python -m pytest -q test/src/test_security_controls.py backend/tests/test_lmstudio.py -k 'minimisation or controlled_history_delivery or multilingual_privacy or omits_contact_tokens' --tb=short

Offensiv SQL-injektionstest ikke udført. Tidligere parametermålinger er historisk evidens.

## Oprindelig kørsel

Samlet efter gentest af én målefejl: 72 unikke pytest-cases, 70 bestået, 2 fejlet på samme privatlivskontrol. Ingen produktionsrettelser. Kun syntetiske oplysninger. Ingen offensiv penetrationstest, ingen egentlig SQL-angrebskørsel eller evaluering af samtalekvalitet. HEAD 98efcba plus lokale ændringer til sprog og tænkning. Python 3.14.11, isoleret llmp3_test, Flask-testklient. Testklyngen blev stoppet.

## Evidens og reproduktion

Fra LLMP3 med startet og migreret, disponibel testbase. Fixtures nulstiller syntetiske tabeller. Den sidste kommando bruger lokal LM Studio. Brug nye XML-navne ved gentest.

    APP_CHAT_MODE=conversation .venv/bin/python -m pytest -q test/src/test_chapter10_api.py backend/tests/test_config.py -k 'not T06_03 and not adjoining and not independent_apps and not precedence'
    CONTROL_TEST=1 APP_CHAT_MODE=conversation .venv/bin/python -m pytest -qs test/src/test_security_controls.py

- [Grundkontroller](../docs/testresults/security-controls.xml) 51/51. Fire fravalgte cases indgår ikke.
- [Første nye serie](../docs/testresults/security-chat.xml) 8/9. Login normaliserer med casefold. Testobservatøren forventede stort begyndelsesbogstav. [Rettet måling](../docs/testresults/security-sql-retest.xml) 1/1 erstatter denne fejl.
- [Adapter og minimering](../docs/testresults/security-adapter.xml) 9/10. [Livscyklus og historik](../docs/testresults/security-boundary.xml) 1/2.
- [Supplerende testkode](src/test_security_controls.py). Seneste to kommandoer ovenfor samler delkørslerne.

## Prioriterede resultater

1. PR-01–03 og LLM02. scrub fjernede de afprøvede danske navneord, telefon og mail, men bevarede et syntetisk engelsk navn. Anden prøve påviste samme værdi i udgående historik ved en simuleret transport. Ingen virkelig person eller dokumenteret ekstern videregivelse. Foretræk afgrænset struktureret kontekst og samme minimering af aktuel besked og historik i alle modelkald. Gentest begge fejl før godkendelse.
2. LLM10. Qwen3.5-9B gav high/1981 reasoning-tokens/length og none/0/stop ved samme ufølsomme besked. Begge API-svar overholdt de målte fortroligheds- og tilstandskrav. Første brugte fallback. Den manuelle tilstand tillader et dyrt kald. Mål og begræns samlet beregningsforbrug pr. bruger og globalt. Ingen belastningsprøve.
3. SQL. Observerede SQLAlchemy før driverkald. Seks serviceværdier og fire loginværdier med bl.a. apostrof, Unicode og specialtegn var adskilt fra SQL. Ukendt bil, ydelse og forslags-ID var bundet. Forkert version blev afvist. Gyldige login-, bil-, forslags- og bookingreferencer blev observeret separat under livscyklussen. Sammenlignede rækker i seks tabeller før/efter afvisninger. Ingen garanti for alle forespørgsler.

## OWASP LLM Top 10 2025

[Officiel liste](https://genai.owasp.org/llm-top-10/). Status gælder kun de nævnte kontroller.

| ID | Belæg og begrænsning |
|---|---|
| 01 | Delvis. Historik med fremmed rolle eller ekstrafelt afvist, modelværktøj afvist i simuleret adapter. Ingen adversarial modelkampagne. |
| 02 | De to konkrete fejl er rettet og gentestet. Øvrig dækning er delvis. De to live-svar indeholdt ikke de kontrollerede testhemmeligheder. |
| 03 | Delvis. Forkert model-id afvist. Ingen kontrol af modelartefaktets oprindelse eller integritet. |
| 04 | Delvis. Katalogrækker uændrede i de afprøvede forløb. Ingen test af træningsdata eller import. |
| 05 | Delvis. Simuleret markering, ufuldstændig JSON, ekstrafelt, forkert model og for stort svar afvist. textContent ved kodegennemgang. Ingen ny browserprøve. |
| 06 | Delvis. Ingen værktøjer i undersøgt payload. Ingen ændring af forslag, booking, reservation, ordre eller katalog i de undersøgte chatkald. |
| 07 | Delvis. Testhemmeligheder ikke indsat i kontrolleret payload. Ingen generel påvisning af promptfortrolighed. |
| 08 | Ingen vektorbase identificeret i dialogen. Ikke bedømt som bestået. |
| 09 | Delvis. Simuleret engelsk bekræftelsestekst frasorteret. Ingen generel garanti for faktuelle udsagn. |
| 10 | Delvis. Størrelse, historik, rate limits, timeout og fallback. Ingen samlet tokenbudgetprøve. |

## Kapitel 4 og relaterede krav

| Afsnit | Vurdering |
|---|---|
| 4.1.1–2, 4.1.7 | SR-04/10. Kontrol af ejerskab, værksted, Origin, CSRF, session og begrænset hændelsesrolle bestod udvalgte cases. |
| 4.1.3 og 4.1.5 | SR-05/06/09. Afvisning af forældet forslag, ændrede vilkår og kapacitet samt rollback og samtidig annullering/prøveordre. |
| 4.1.4 og 4.1.6 | SR-01–03/07/12. Inputform, typer, grænser, parameterbinding og fejlsvar. Privatlivsafvigelse beskrevet ovenfor. |
| 4.1.8 og 4.5 | Gentagelig testkode og XML. Livscyklus, frigivelsesproces og sammenligning med gammel arkitektur er ikke fuldt vurderet. |
| 4.2 | SR-11/12. Opstart med manglende eller ugyldige indstillinger og svækkede overrides afvist i testudsnittet. |
| 4.3 | PR-01–04. Historikgrænser og retention i testbasen kontrolleret. Minimering fejlede oprindeligt. De to fejl bestod ved gentest. Ingen juridisk konklusion. |
| 4.4.1–3 | SR-07/08/14. Tærskelsignal, afvisning, sessionens udløb, rollback og fallback. Ingen komplet beredskabsøvelse. |

SR-13, fuld HTTPS-transport, browserisolering og ekstern leverandør er ikke verificeret i denne runde. Teoretiske principper og eksempler i kapitel 4 er ikke automatisk bindende acceptkriterier.
