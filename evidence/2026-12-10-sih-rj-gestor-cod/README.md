# GESTOR_COD in the RJ files of SP: 2026-12-10

Issue #305 asks for an RJ excerpt with `GESTOR_COD` filled before binding the field to
`AUTORIZ.CNV`, since the four committed RJ fixtures leave it blank. `medir.py` read two
files of SP, downloaded on 2026-12-10 by marcelaqs from
`ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/`: `RJSP2401.dbc` and
`RJSP2512.dbc`. `arquivos.csv` lists each with its SHA-256, records and filled
`gestor_cod`.

`GESTOR_COD` is blank in all 10,680 records of `RJSP2401` and all 11,292 of `RJSP2512`, as
in the RR fixtures. So no RJ file read so far fills the field, and the binding stays out, as the `sem_cnv`
entry of `sih_aih_rejeitada` in `vinculos.json` already says.
`tests/unit/transforms/test_cnv.py` reads `arquivos.csv`.
