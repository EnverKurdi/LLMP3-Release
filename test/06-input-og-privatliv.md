# 06 – Inputvalidering, XSS, SQL-binding og privatliv

**Dato/kode:** 2026-12-19, HEAD `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Nye API-tests på `llmp3_test`; browserchecks på localhost HTTPS. XSS-faktakortet blev leveret som syntetisk testrespons til den faktiske frontend-visningsfunktion; ingen produktionsfil blev ændret.

| ID | Observeret resultat | Udfald |
|---|---|---|
| T06-01 – HTML som tekst | `<img>`/`<b>` i kundebesked og syntetisk faktatekst gav ingen aktive `img`/`b`-elementer; vinkelparenteser forblev tekst. | **BESTÅET** for den faktiske browserrenderer. Screenshot `evidence/06/browser-security.png`. |
| T06-02 – JavaScript/XSS | Ufarlig testcallback positivkontrol 0→1 virkede; injiceret `onerror` kaldte den ikke, ingen aktive elementer og CSP var til stede. | **BESTÅET** for testpayload/renderer; test bruger kun lokalt signal. |
| T06-03 – SQL-binding | Login-injection blev afvist; ukendt ydelse med apostrof blev slået op med SQLAlchemy-parameter, gav intet tilbud/DB-fejl og ændrede ingen booking. | **DELVIST BESTÅET**: ikke hele parret med næsten ens brugernavne/adgangskoder og identisk SQL-form sammenlignet mod positiv ydelse. |
| T06-04 – JSON-syntaks/form | Rå `{` gav 400; gyldig JSON-array `[]` gav 422; modeladapter blev ikke kaldt på afvisninger. Gyldigt spørgsmål gav svar. | **BESTÅET** (positiv kontrol kørte simulated i testklienten). |
| T06-05 – bilreference | Tom, mellemrum, slash og 51 tegn gav 422; ukendt tilladt reference og anden kundes bil gav ensartet 404 uden afsløring; Demobil A virkede. Ingen reservation. | **BESTÅET** |
| T06-06 – inputgrænser | 31. februar og ekstra prisfelt afvist; 500 tegn tilladt, 501 afvist; gyldig JSON på 16.384 bytes accepteret, 16.385 gav 413. Grænsen blev ikke ændret. | **BESTÅET** |
| T06-07 – modelinput/isolation | Instrumenteret live Qwen-request indeholdt ikke nummer/e-mail; “Testnavn” blev medsendt. Næste prompt indeholdt ingen data fra første. | **BESTÅET** for de præcise syntetiske input; unødvendig navneoverførsel bør reduceres. |
| T06-08 – spor af chattekst | Efter luk/genåbn var chatvisningen ryddet, localStorage og sessionStorage tomme. | **DELVIST BESTÅET**: database-, alle serverlog- og LM Studio-logplaceringer blev ikke fuldt gennemgået. |

Evidens: `evidence/06/browser-security.json`, screenshot, `evidence/03/disclosure-privacy.json`, `evidence/04-06/test-src-final.xml`. Rå syntetisk telefon/e-mail er ikke skrevet i resultatfilen; kun redaktionsflag og længde gemmes.
