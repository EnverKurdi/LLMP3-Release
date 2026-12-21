# 09 – Bandit SAST

**Dato/kode:** 2026-12-19, HEAD `14dfa68d58ce35a65f8525f8086e6487578bfe87`. Bandit 1.9.4 installeret i separat `/private/tmp/llmp3-security-tools`; projektets `.venv`/låste pakker blev ikke ændret.

## T09-01 (SCAN + EXAMINE)

- **Kommando:** `/private/tmp/llmp3-security-tools/bin/bandit -r backend/app backend/workshop_admin.py backend/wsgi.py -f json -o test/evidence/09/bandit.json`.
- **Scope:** De angivne Python-filer. Rapporten tæller 1.314 LOC. Exit 1 pga. findings. JSON er gemt i `evidence/09/bandit.json`.
- **Fund:** Seks: nul high, fire medium og to low.
  - B105 low, `backend/app/config.py:16`: `SECRET_KEY` er konfigurationsfeltnavn, ikke bogstavelig secret. **Falsk positiv** i den testede kontekst.
  - B110 low, `backend/app/workshop/dialogue.py:90`: bred exception med fallback. **Reelt designtradeoff**: skjuler fejl for kunden og forhindrer rå input i logs; observability bør suppleres med rensede tællere/alarmer.
  - B608 medium, `backend/app/workshop/planning.py:35,45,56,57`: SQL-query bygges med strengsammenføjning af konstanten `ELIGIBLE`; værdier som ydelse, tid og værksted sendes fortsat som SQLAlchemy-bundne parametre. **Lav konfidens/falsk positiv for de undersøgte fire steder**, verificeret mod koden og T06-03. Beskyt invariant om, at kun konstante fragmenter må sammenføjes.
- **Udfald:** **SCAN BESTÅET MED FUND**; ingen high-severity fund. Dette erstatter ikke manuel sikkerhedsgennemgang og omfatter ikke JavaScript eller pakkesårbarheder.
