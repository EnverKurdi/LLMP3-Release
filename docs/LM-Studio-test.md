# Lokal Qwen i værkstedschatten

Flask kan bruge `APP_LLM_MODE=lmstudio` til at vælge emnet for et enkelt spørgsmål. LM Studio lytter på `127.0.0.1:1234`. Forbindelsen bruger det faste model-id `qwen3-4b-instruct-2507` og et JSON-schema med fem offentlige emner og mulighed for afklaring. Flask validerer svaret og henter det viste faktakort fra PostgreSQL. Browseren taler stadig med Flask.

Flask sender spørgsmålet uden samtalehistorik og fjerner ord med tal eller `@`, før modellen kaldes. Prøven brugte kun syntetiske spørgsmål. Modellen får op til 3,4 sekunder inden for en samlet frist på fire sekunder. Ved utilgængelig model, modeltimeout eller ugyldigt svar bruges I08's ordliste, hvis der er tid inden for fristen. Når modellen vælger afklaring som et gyldigt svar, får kunden en fast vej videre.

## Resultater

Qwen3-4B-Instruct-2507 var indlæst i LM Studio på brugerens M1 Max med 32 GB hukommelse. LM Studio rapporterede GGUF, `Q4_K_M`, en filstørrelse på 2.497.280.448 bytes og en kontekstlængde på 2.048 tokens. Kaldet gik gennem Flask-ruten `/api/v1/chat` og brugte det faktiske demokatalog. Modellens valg og Flask-svaret blev registreret hver for sig, så et rigtigt svar fra ordlisten ikke kunne tælle som et rigtigt svar fra Qwen.

| Kontrol | Resultat |
|---|---|
| Valg af emne eller afklaring | 20/20 korrekte i den endelige kørsel. 14 spørgsmål havde et katalogemne, og 6 krævede afklaring. |
| Modeltid med indlæst model | 0,138–0,696 sekunder. Median 0,188 sekunder. |
| Tid for hele Flask-ruten via Flask-testklienten | 0,140–0,705 sekunder. Median 0,191 sekunder. Alle svar kom inden for fire sekunder. |
| Komponenttests og opstartsregressioner | 5/5 nye komponenttests og 31/31 eksisterende konfigurationscases bestod. Komponenttestene simulerede bl.a. manglende forbindelse, timeout og ugyldigt svar. |
| Normal Waitress-opstart | Ét HTTP-kald til den lokalt startede server brugte den gemte `.env`. Spørgsmålet om sommerhjul gav dækemnet med katalogkilde. |

Tidlige kørsler viste, at Qwen nogle gange gættede på et offentligt emne ved et spørgsmål uden for kataloget. Jeg gav afklaring sin egen værdi i JSON-schemaet og præciserede forskellen mellem åbningstid, en eksisterende aftale og en tidligere faktura. Den endelige kørsel dækkede både de oprindelige og nye formuleringer.

Målingerne gælder en indlæst model og ét spørgsmål ad gangen. Den observerede indlæsning tog ca. 9,5 sekunder og indgår ikke i svartiderne. Temperatur og svartider under samtidig brug blev ikke målt.

[Målinger pr. spørgsmål](testresults/lmstudio-times.json) · [JUnit-resultater](testresults/lmstudio-results.xml)
