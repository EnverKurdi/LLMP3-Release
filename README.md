# LLMP3 – Lokal opstart

Pak ZIP-filen ud i en lokal mappe. Åbn installationsfilen for dit system, og vælg **Classic** eller **Conversation**. Begge chattilstande bruger samme installation og syntetiske demodatabase. Kør installationsfilen igen for at skifte tilstand.

| System | Installationsfil | Model |
| --- | --- | --- |
| macOS med Apple Silicon | Åbn `Installer.command`. | Scriptet klargør **LM Studio** og Qwen. Du kan også vælge simuleret kørsel fra Terminal med `./Installer.command --simulated`. |
| Windows x64 | Dobbeltklik på `Installer-Windows.cmd`. | Tryk **Enter** for Qwen via **LM Studio**, eller vælg **S** for simuleret kørsel. |
| Windows 11 ARM64 | Dobbeltklik på `Installer-Windows.cmd`. | Tryk **Enter** for simuleret kørsel, eller vælg **Q** for at prøve lokal Qwen via **llama.cpp**. Python og PostgreSQL bruger Windows’ x64-emulering. |

Installationsfilen klargør afhængighederne og demodatabasen og åbner appen på `https://localhost:8443`. Operativsystemet kan bede om godkendelse af det lokale HTTPS-certifikat. Installationen viser, hvor den har gemt demo-login. Brug kun de syntetiske brugere. Hold terminalvinduet åbent, mens appen kører. Stop med **Ctrl+C** på macOS eller **Enter**, når Windows-installeren beder om det.

**Qwen-modellen** er `lmstudio-community/Qwen3.5-9B-GGUF`, kvantisering `Q4_K_M`, med server-id `qwen3.5-9b`. Første modeldownload er ca. 5,6 GB. Simuleret kørsel bruger appens lokale regler og kræver ingen modeldownload. På Windows 11 ARM64 er opstart af begge chattilstande verificeret med simuleret kørsel i UTM. Qwen via llama.cpp er endnu ikke verificeret fra start til slut.

## Manuel opstart på macOS

| Del | Adresse | Proces |
| --- | --- | --- |
| Værkstedshjemmeside | `https://localhost:8443` | Caddy leverer lokale filer fra `frontend/`. |
| Flask-API | `https://localhost:9443/api/v1/health` | Caddy sender API-kald videre til Waitress. |
| Intern backend | `http://127.0.0.1:8000` | Waitress, kun på loopback. |

De to HTTPS-adresser er de godkendte I13-adresser. Brug `localhost` i browseren. I01-resultaternes tidligere værtsnavne og porte beskriver det daværende testmiljø.

## Installation og miljø

Kør kommandoerne fra den projektmappe, der indeholder `backend`, `frontend` og `infrastructure`. Genbrug projektets `.venv` med Python 3.14.11. Caddy 2.11.9 er brugt til den tekniske kontrol. Frontend kræver ingen installations- eller byggetrin.

```sh
.venv/bin/python --version
.venv/bin/python -m pip install --require-hashes -r backend/requirements.txt
caddy version
```

Hvis Caddy mangler, kan det installeres med `brew install caddy`. Opret kun `.venv` med `python3.14 -m venv .venv`, hvis mappen mangler.

Den lokale `.env` skal bruge origins fra `.env.example`. Bevar en eksisterende `APP_SECRET_KEY` og filrettighederne `0600`. På en ny installation opretter dette en privat miljøfil med en genereret nøgle. Kommandoen overskriver ikke en eksisterende fil.

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
import os
import secrets

template = Path('.env.example').read_text(encoding='utf-8')
file = os.open('.env', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(file, 'w', encoding='utf-8') as env_file:
    env_file.write(template.replace('APP_SECRET_KEY=\n', f'APP_SECRET_KEY={secrets.token_hex(32)}\n'))
PY
```

## Lokal database og demobrugere

Projektet bruger PostgreSQL 18.7. Kør fra denne mappe. Databasen ligger i en privat mappe i projektet, er udelukket fra Git og lytter kun på `127.0.0.1:55432`. Brug projektets startkommando til databasen.

```sh
brew install postgresql@18
scripts/local-db start demo
.venv/bin/python -m backend.workshop_admin migrate demo
.venv/bin/python -m backend.workshop_admin seed demo
```

Seed kan køres igen for at lægge syntetiske arbejdsdage ind for de næste 15 kalenderdage. Kommandoen ændrer ikke brugernes eksisterende adgangskoder og nulstiller ingen bookinger. Find demobrugerne `kunde-a`, `kunde-b`, `vaerkfoerer` og `vaerkfoerer-vest` samt deres genererede adgangskoder i `.local-db/demo/demo-login.env`. Brug kun de syntetiske oplysninger.

## Start i to terminaler

Start Flask i den ene terminal. Indlæs projektets begrænsede databaserolle fra den private miljøfil.

```sh
set -a
. ./.local-db/demo/runtime.env
set +a
.venv/bin/python backend/wsgi.py
```

Start Caddy i den anden terminal. Brug en fast datamappe uden for Git-arbejdstræet til den lokale CA.

```sh
export XDG_DATA_HOME="$HOME/Library/Application Support/LLMP3"
caddy validate --config infrastructure/Caddyfile --adapter caddyfile
caddy run --config infrastructure/Caddyfile --adapter caddyfile
```

Caddy kan levere hjemmesiden, mens Flask er stoppet. Siden viser da, at API’et ikke kan nås. Flask kan også startes, mens Caddy er stoppet. Med databasekonfiguration kræver opstart en migreret database. Basisopstart uden database udstiller fortsat I01’s statusrute. HTTPS-forbindelsen mellem browser og API kræver begge processer.

Hvis du åbner `frontend/index.html` direkte fra Finder, kan du se layoutet og åbne panelerne. Brug `https://localhost:8443` til at afprøve funktionerne.

## Certifikattillid

Caddy udsteder et lokalt certifikat til `localhost`. Konfigurationen springer automatisk installation i macOS’ certifikatlager over. En kommandolinjeklient kan bruge den lokale CA direkte og stadig kontrollere certifikat og værtsnavn. [Caddys dokumentation om lokal HTTPS](https://caddyserver.com/docs/automatic-https#local-https) · [Caddys datamapper](https://caddyserver.com/docs/conventions#data-directory)

```sh
LLMP3_CA_CERT="$HOME/Library/Application Support/LLMP3/caddy/pki/authorities/local/root.crt"
curl --cacert "$LLMP3_CA_CERT" https://localhost:8443/
curl --cacert "$LLMP3_CA_CERT" https://localhost:9443/api/v1/health
```

Til almindelig browserbrug kan du tilføje projektets `root.crt` til din login-nøglering og godkende den til SSL. macOS kan bede om bekræftelse. Kør kommandoen efter Caddys første opstart.

```sh
LLMP3_CA_CERT="$HOME/Library/Application Support/LLMP3/caddy/pki/authorities/local/root.crt"
security add-trusted-cert -r trustRoot -p ssl -k "$HOME/Library/Keychains/login.keychain-db" "$LLMP3_CA_CERT"
```

Åbn derefter `https://localhost:8443`. Hold CA'ens private nøgle i den lokale datamappe. Brug kun `root.crt` til at konfigurere klientens tillid. [Apple om certifikattillid i Nøglering](https://support.apple.com/guide/keychain-access/change-the-trust-settings-of-a-certificate-kyca11871/mac)

## I13 før sessionsintegrationen

- Caddy lytter kun på IPv4- og IPv6-loopback. Waitress lytter kun på `127.0.0.1:8000`. Caddy leverer statiske filer med `GET` og `HEAD`. Flask bevarer I01’s afvisning af ukendte routes og metoder.
- Flask tillader præcis `https://localhost:8443` som CORS-origin med `GET`, `OPTIONS` og `Content-Type` for preflight. Den afviser eksplicit angivet fremmed Origin på registrerede API-routes. Det offentlige statusendpoint kan fortsat læses uden en Origin-header, fx af `curl`.
- Sidens CSP begrænser scripts, CSS og billeder til egne lokale filer. `connect-src` peger på API-origin. Formularens `dialog`-tilstand lukker den lokalt, og CSP blokerer formularafsendelse. API-status vises med `textContent` og faste brugerbeskeder. Bookingfelter nulstilles ved lukning. Chatpanelet samler ingen beskeder ind.
- Cookies er knyttet til værtsnavnet på tværs af porte. Fetch udelader credentials, Flask-CORS giver ingen credential-tilladelse, og Caddy filtrerer cookies fra browsertrafikken til API’et. I03 skal tage stilling til sessionens cookie-scope, Origin- og CSRF-kontroller samt en kontrolleret åbning af credentials, før login tilføjes. [RFC 6265 om cookie-isolation](https://www.rfc-editor.org/rfc/rfc6265.html#section-8.5)

## I13-kodegrundlag og sporbarhed

| Kilde | Faktisk anvendelse |
| --- | --- |
| Eksisterende I01 | Videreført app factory, konfigurationsvalidering, Flask-CORS, health-endpoint, adgangskontrol, fejlformat og Waitress. Tilpasset origin, værtsnavn og proxy. |
| `Gammel Kode/kode/frontend/{index.html,app.css,app.js}` og `Gammel Kode/kode/backend/security.py` | Gennemgået for paneler, tekstvisning, timeout og origin-kontrol. Den nye frontend og origin-kontrollen er skrevet til I13 uden kopierede kodeblokke fra prototypen. |
| [CodingNepal, 2023](https://www.codingnepalweb.com/create-chatbot-html-css-javascript/) | Inspiration til en chatboks, der åbnes og lukkes. HTML, CSS, JavaScript og ikoner er udviklet til projektet. |
| [Caddys filserver](https://caddyserver.com/docs/caddyfile/directives/file_server), [TLS](https://caddyserver.com/docs/caddyfile/directives/tls) og [reverse proxy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) | Direktiverne er anvendt i projektets Caddyfile. Caddy er licenseret under [Apache 2.0](https://github.com/caddyserver/caddy/blob/master/LICENSE). |
| [Flask-CORS](https://github.com/corydolphin/flask-cors) | Eksisterende afhængighed, version 6.0.5. [MIT-licens](https://github.com/corydolphin/flask-cors/blob/main/LICENSE). |
| `frontend/assets/workshop.jpg` | Lokalt gemt og leveret af Caddy. |

I13 leverer indgangen til chat og booking under FR01 og FR08–10. De efterfølgende komponenter leverer ydelsessvar, bookingvilkår og bekræftelse. De lokale assets, præcis origin-kontrol, dataminimering og TLS understøtter SR-03 og SR-11–13, PR-01–03 samt I13-delene af QAS-01–04 og QAS-07–08.

Trin 5 omfattede syntaks, Caddy-konfiguration, lokal HTTPS med verificeret CA og værtsnavn, health, godkendt og afvist origin, preflight og loopback-binding. Ved trin 6 bestod de 12 Chrome-cases for paneler, HTTPS, CORS, CSP, cookies og API-fejl. [Testresultater og afgrænsning for I13](docs/I13-testresultater.md)

## Brug prototypen

1. Åbn `https://localhost:8443`. Spørg chatten om åbningstider, hjulskifte eller service. Svaret viser kilden og versionen i det syntetiske katalog.
2. Vælg **Åbn booking** og log ind som `kunde-a`. Vælg ydelse, bil og en kommende hverdag. Vælg en tid, læs forslaget og bekræft særskilt. Find bekræftelsen og eventuel annullering under **Mine bookinger**.
3. Log ud, og log ind som `vaerkfoerer` for at se bookinger i Løft Autoværksted og oprette en prøveordre. Brug en separat browserprofil, hvis du vil se begge roller samtidigt.

I03 tillader kun cookies via Caddy for sessionsruter og den godkendte hjemmeside-origin. Flask validerer Origin og det sessionsbundne CSRF-token ved ændringer. Den korte cookie-sti er `/api/v1`. Begge porte deler værtsnavn, og en cookie-sti giver ikke værtsspecifik isolation. Den statiske server fjerner Cookie fra sine anmodninger. Chat, katalog og status fra I01 bruger ikke sessionscookies.

## Manuel modelopsætning på macOS

Ved manuel opstart med Qwen indstilles `APP_LLM_MODE=lmstudio` i den lokale `.env`. Vælg `APP_CHAT_MODE=classic` eller `APP_CHAT_MODE=conversation`, og genstart Flask efter ændringen. Brug den lokale LM Studio-server på `127.0.0.1:1234` med netværksdeling slået fra.

Indlæs Qwen3.5-9B i LM Studio, eller brug kommandolinjen.

```sh
lms get 'lmstudio-community/Qwen3.5-9B-GGUF@q4_k_m' --gguf --yes
lms load lmstudio-community/Qwen3.5-9B-GGUF --identifier qwen3.5-9b --context-length 4096 --yes
lms server start --port 1234 --bind 127.0.0.1
```

Sæt `APP_LLM_MODE=simulated` for at køre med appens lokale regler. Den manuelle LM Studio-opsætning gælder macOS. Brug Windows-installationsfilen til Windows x64 og ARM64.

[Dialogtest med Qwen3.5-9B](docs/I08-dialog.md) · [Historiske testresultater med Qwen3-4B](docs/LM-Studio-test.md)

## Daglig oprydning

Den manuelle kørsel bruger den begrænsede sletterolle fra `.local-db/demo/cleanup.env` og kræver en startet projektbase.

```sh
.venv/bin/python -m backend.workshop_admin retention demo
```

Kør samme kommando dagligt, fx med en brugerbaseret macOS LaunchAgent. Brug den absolutte sti til `.venv/bin/python` og argumenterne `-m`, `backend.workshop_admin`, `retention`, `demo` i `ProgramArguments`. Sæt `WorkingDirectory` til denne projektmappe. Sæt `StartCalendarInterval` til `Hour=3` og `Minute=15`. Databasen skal køre ved det valgte tidspunkt. Genkør manuelt, hvis maskinen eller databasen var stoppet. Jobbet kan køres flere gange uden nye sletninger for samme tidspunkt. Der installeres ingen LaunchAgent under almindelig opstart.

Frigivelsesloggen er klargjort og afventer en faktisk registrering. Når en afgørelse er truffet, registreres den eksplicit med `workshop_admin release demo --approver … --before … --after … --outcome approved|rejected`. Brug den faktiske godkender og de faktiske versioner.

## Almindelige funktionstests

```sh
.venv/bin/python -m pip install --require-hashes -r backend/requirements-dev.txt
scripts/local-db start test
.venv/bin/python -m backend.workshop_admin migrate test
LLMP3_FUNCTIONAL=1 .venv/bin/python -m pytest -q backend/tests/test_workshop.py
scripts/local-db stop test
```

Testene nulstiller syntetiske tabeller i `llmp3_test` på port 55433. Demobasen berøres ikke. Browserforløbet kan afvikles med lokalt installeret `playwright-core`, Chrome og en kørende demo over de to HTTPS-origins. Efterlad en ledig tid på næste hverdag. Eksempel med `PLAYWRIGHT_MODULE` sat til den installerede pakke:

```sh
node backend/tests/browser_workshop.cjs
```

Browserforløbet opretter og annullerer én syntetisk booking. [Implementering og funktionel verifikation for I02–I10](docs/I02-I10.md)
