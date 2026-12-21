# CNES EE: a second monthly file, of 2026-11

Read on 2026-12-21 from `ftp://ftp.datasus.gov.br/dissemin/publicos/CNES/200508_/Dados/EE/`.

The listing has 3,203 files, `EE<UF><AAMM>.dbc` from 2007-03 to 2026-11: the 3,202 read on
2026-11-20 (`evidence/2026-11-20-cnes-ee-2610/README.md`) and one new file, the only file of
its month:

| File | Server time | Bytes | SHA-256 | Records |
| --- | --- | ---: | --- | ---: |
| `EESP2611.dbc` | 2026-12-18 22:43 | 1,140 | `58873e377ceb84d8650b397692470b95aa4c0b1265ab605aa8b848fe7692f524` | 1 |

It has the 31 fields of the other EE files. Its record has `COMPETEN` 202611, `CODUFMUN`
355710, `PF_PJ` 3, `CMPT_INI` 202605 and `CMPT_FIM` 999999, the values of the record of
`EESP2610`; no other field was read.

So the registry row `cnes_estabelecimentos_ensino` ends its coverage at 2026-11
(`src/omnisus/sources/datasus_ftp/datasets.py`). The weekly probe
(`tests/integration/test_registry_probe.py`) had failed on 2026-12-21 against 2026-10, in
`test_coverage_end_is_not_a_stale_claim` and `test_every_name_with_this_prefix_is_understood`.
Two consecutive months of one São Paulo establishment do not show whether DATASUS resumed
the series for other UFs; a file listed later fails the same probe again.

The downloaded file is not committed.
