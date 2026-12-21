# I01 – Fejl og forbedringer

## Rettet afvigelse i størrelsesgrænsen

**I01-T51.** En gyldig UTF-8-body på 16.383 bytes gav oprindeligt `413`, når den blev sendt som to HTTP-chunks, både direkte til Waitress og via Caddy. Den samme body med `Content-Length` gav `200`. Waitress 3.0.2 medregnede chunk-indramning i body-størrelsen. [Waitress 3.0.2-parseren](https://github.com/Pylons/waitress/blob/v3.0.2/src/waitress/parser.py)

Den lokale Waitress-opstart bruger nu den afkodede længde til at håndhæve grænsen på 16.384 bytes. Chunk-indramning begrænses separat af Waitress' eksisterende headerstørrelsesgrænse. Rettelsen bruger Waitress' egen chunk-afkodning. [WSGI-opstarten](../backend/wsgi.py)

Kun de to berørte pytest-cases blev kørt igen. Begge gav `200` med forventet JSON ved 16.383 og 16.384 bytes og `413` ved 16.385 bytes. Ventetids- og certifikatkontrollen for Caddy kørte som en del af integrationens fixture på port 8443. Waitress returnerede fortsat `text/plain` ved afvisning før Flask, og Caddy returnerede `application/problem+json`. [Oprindelige udfald og gentest i JUnit](testresults/I01-results.xml)

## Løste fejl i testopsætningen

| Tilfælde | Oprindeligt resultat og årsag | Rettelse og gentest |
| --- | --- | --- |
| I01-T46, HTTPS med 16.383 bytes og `Content-Length` | Første klientforsøg fik TLS internal error, fordi Caddy kunne lytte, før servercertifikatet var klar. | Fixture venter nu på en TLS-håndtrykning med korrekt CA og værtsnavn. Samme POST gav derefter `200` med forventet JSON. |
| Audit af udviklingslåsen | pip-audit stoppede, før opslaget blev udført, fordi standardcachen blev afvist af platformens rettighedskontrol. | Audit bruger en midlertidig cache. Gentesten bestod, og pip-audit rapporterede ingen kendte fund for de låste pakker ved opslaget. |

I den tidligere kørsel fandt testene også, at Flask accepterede en angivet body over 16 KiB på health `GET` og `OPTIONS`, fordi disse requests normalt ikke læser body. Kontrollen af den angivne længde blev flyttet til før routefunktionen. Begge konkrete regressionstests bestod derefter og indgår i det tidligere resultat.

## Uverificeret miljøopsætning

Tidligere binding til port 443 blev afvist af macOS. Port 8443 blev verificeret med en midlertidig CA og særskilt værtsnavnskontrol. Verifikation på port 443 samt browseradgang gennem lokal navneopløsning og certifikattillid er fortsat udestående.
