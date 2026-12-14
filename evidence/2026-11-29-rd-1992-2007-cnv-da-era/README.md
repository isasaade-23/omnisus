# RD 1992-2007: the era CNVs of decision 5 in the three packages (#12)

Decision 5 of issue #12 asks that the era's own CNVs (`MARCAUTI`, `CARINT`, `CARINT1D`,
`ESPECIAL`, `ESPECIAL1D`, `COBRANCA`, `COBRDET`/`COBRDETS`, `AUTORIZ`, `IDADEBAS`) be
packaged with their SHA-256 checked in the three zips before any of them is cited.

The three packages were downloaded on 2026-11-29 from the DATASUS server, with the bytes
the registry records:

| Package | URL | Bytes | SHA-256 |
| --- | --- | ---: | --- |
| `TAB_SIH_199201-199712.zip` | `ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/199201_200712/Auxiliar/` | 2,926,349 | `b433310785e08b5d2d0c5a438f495ac6b2af9a10d86d8741a3252bc268b1ff88` (`sih-tab-b433310785e0`) |
| `TAB_SIH_199801-200307.zip` | `ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/` | 2,928,165 | `171271844c06ec66e2ed0c0abd2ef18f0d67c652e8d9b58d7f0f10d9bf269656` (`sih-tab-171271844c06`) |
| `TAB_SIH_200308-200712.zip` | `ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/` | 3,113,570 | `80582969071fdd2b9008e9121e3052e1705d8a0e9c456d153b13655c787966cd` (`sih-tab-80582969071f`) |

`members.csv` has one row per package and member: its size and SHA-256. `members.py`
wrote it, and stops if a zip has another SHA-256:

    python -I evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.py \
        TAB_SIH_199201-199712.zip TAB_SIH_199801-200307.zip TAB_SIH_200308-200712.zip \
        > evidence/2026-11-29-rd-1992-2007-cnv-da-era/members.csv

What it shows:

- Each of the ten members has the same SHA-256 in every package that has it.
- `COBRDETS.CNV` is not in `TAB_SIH_200308-200712.zip`, although that package's `RD.DEF`
  binds `COBRANCA` to it (lines 247 and 248); the other two packages have it.
- No member has the DOS end-of-file byte `0x1A` that the issue's first comment
  suspected in other CNVs.

**What is packaged.** First `MARCAUTI.CNV`, as
`sources/cnv/sih_199201_199712/MARCAUTI.CNV`, with
`mesmo_que` entries for the two other packages in `vinculos.json`: it is the one member
of the list whose field can take its map now. `MARCA_UTI` is C2 in every file of the
census from 1998-01 to 2007-12 (`evidence/2026-10-01-rd-1992-2007-layouts/census.csv`),
the CNV compares 2 characters, and every value of the two RR fixtures of the era (`00`,
`01`, `06`, `07`) has a line. `tests/unit/transforms/test_sih_rd_eras_marca_uti.py`
reads this file, the packaged member and the fixtures.

`ESPECIAL1D.CNV` followed (#306), as
`sources/cnv/sih_199201_199712/ESPECIAL1D.CNV`, also with
`mesmo_que` entries: `ESPEC` is C1 in every file of 1992-01 to 1997-12, so the map of
`sih_aih_reduzida_1992_1997.espec` has one width, and every value of the four RR fixtures
of that era (`1`, `2`, `3`, `6`, `7`) has a line.
`tests/unit/transforms/test_sih_rd_eras_espec.py` reads this file, the packaged member and
the fixtures.

`AUTORIZ.CNV` followed (#306), in the same way, for `sih_aih_reduzida_1998_2007.gestor_cod`:
it has only two-character codes, so the three-character codes of 2006-04 to 2007-12 stay
unlabeled (`tests/unit/transforms/test_sih_rd_eras_gestor_cod.py`).

`ESPECIAL.CNV`, `CARINT.CNV`, `CARINT1D.CNV` and `COBRDETS.CNV` followed (#306), in the
same way: `espec` and `car_int` of 1998-2007 unite the one- and two-character tables, and
`cobranca` of both eras takes `COBRDETS.CNV`, which `TAB_SIH_200308-200712.zip` does not
publish (`fora_do_pacote` in `vinculos.json`;
`tests/unit/transforms/test_sih_rd_eras_cobranca_larguras.py`).

The others stay out: `COBRANCA.CNV` compares 1 character and the field is C2, and
`COBRDET.CNV` is hierarchical (its codes are labelled under a group); `IDADEBAS.CNV`
compares three characters from `COD_IDADE`, which has one. The reasons of the fields still
without a map are in `sem_cnv`.
