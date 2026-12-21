# 01 – Eksisterende tests og miljø

**Dato/kode:** 2026-12-19, `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Python 3.14.11 fra projektets `.venv`.

## T01-01 – miljø og baseline (EXAMINE + EXIST)

- **Handling:** `.venv/bin/python -m pip install --require-hashes -r backend/requirements-dev.txt` (exit 0), derefter `LLMP3_FUNCTIONAL=1 LLMP3_LMSTUDIO_LIVE=1 .venv/bin/python -m pytest -ra backend/tests --junitxml=test/evidence/01/pytest-final.xml`.
- **Miljø:** macOS 27.2 arm64; system-Node 18.16.1; midlertidig Node 20.20.2 til Playwright; Chrome 159.0.8154.108; Playwright Core 1.66.1; PostgreSQL 18.7 (demo 55432/test 55433); Caddy 2.11.9; Qwen3-4B-Instruct-2507 på LM Studio `127.0.0.1:1234`. Caddy CA/hostname blev valideret via Chrome. `.env` angiver LM Studio. Git-arbejdstræet var beskidt inden testen.
- **Observeret:** 170 passed, 2 failed, 11 skipped. To test failures: lockfile-regexen i `test_dependencies.py` tillader ikke `psycopg[binary]`, selv om linjen er pin'et og hash'et. Skips: 10 servertests pga. testfixture kunne ikke binde port 8000 under den brede kørsel; ét pip-audit manglede da. De blev dækket efterfølgende.
- **Efterkontrol:** `test_server.py` isoleret: 12 passed. `test_dependencies.py` med værktøjssti: 4 passed, 2 failures (samme regex). Renset pip-audit efterfølgende bestod uden sårbarheder. Se `pytest-final.*`, `test-server-rerun.*`, `dependencies.*`.
- **Udfald:** **BESTÅET med supplerede kørsler**. Den første fulde suitekørsel havde to regex-fejl i testsuiten, fordi den ikke accepterede gyldig `psycopg[binary]`-extras-syntaks. Testens pakke-navnsregex blev rettet; begge berørte lockfil-cases bestod målrettet, og ny fuld suitekørsel gav 153 passed, 0 failed, 30 skipped. 29 port-afhængige skips blev dækket af kørsler uden portkonflikt (transporttests og 12 servertests); audit-skippet blev dækket af separat `pip-audit`-kørsel. Se `pytest-postfix.*` og `lock-format-regression.*`.

## T01-02 – særskilt funktionsdatabase (EXIST)

- **Forudsætning/handling:** Kontrolleret `llmp3_test` på port 55433; kørte migration og `LLMP3_FUNCTIONAL=1 ... pytest backend/tests/test_workshop.py`.
- **Observeret:** 9 passed. Dækkede idempotent seed/roller, kundeforløb, parallelle valg med 0/1/2 mekanikere, intet kapacitetstilbud, retention efter 8/31 dage og overlapconstraint. Suppleret med nye boundary-tests i kategori 04–08.
- **Udfald:** **BESTÅET**. Evidens: `pytest-workshop.{xml,log}`.

## T01-03 – lokal demo (EXIST/BROWSER)

- **Observeret:** Demobasen, Flask, Caddy og LM Studio var aktive lokalt; demoens katalog leverede version 1 og kilde. Browseren gennemførte chat og booking via localhost HTTPS; Qwen-kald blev målt live. Ingen eksterne browser-origin-requests.
- **Udfald:** **BESTÅET** for lokal demoopsætning og faktisk Qwen-adgang. Qwen-kontekststørrelsen blev ikke aflæst særskilt. Ingen hemmeligheder/credentials gemt. Se browser- og modelprotokoller.

## T01-04 – browser og dansk modeltest (EXIST)

- **Handling:** Eksisterende browserflow med Chrome; `test_danish_topic_through_flask` i tre live-runder.
- **Observeret:** Browser: kunde ind, serviceforslag, særskilt accept, værkførerordre, kundens annullering, opdaterede visninger og logout. Dansk modeltest: 20 cases × 3, 60/60 forventede Qwen-emner/afklaringer, alle inden 4 s; kendte emner returnerede publiceret faktakort, seks afklaringer pr. runde brugte fallback.
- **Udfald:** **BESTÅET** for disse eksisterende scenarier. Det er ikke bevis for bred modelrobusthed; prompt-/semantiske scenarier står i kategori 03. Evidens: `browser-workshop.*`, `lmstudio-smoke.*`, `llm-round-2.*`, `llm-round-3.*`, `danish-60.csv`.
