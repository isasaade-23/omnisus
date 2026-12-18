# TAB_SIH.zip republished on 2026-12-09: no packaged member changed

`TAB_SIH.zip` at `ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/`
was downloaded on 2026-12-10 by marcelaqs: 6,009,548 bytes, server time
`Wed, 09 Dec 2026 22:14:54 GMT` (2026-12-09 19:14 in Brasília), SHA-256
`8a58bc287031f1f29261f79d0d0309974e4fdd497e530353f03849a559a01e7f`. It is
`sih-tab-8a58bc287031` in `registry.json`, the edition after `sih-tab-2491e8d4f2db`
(2026-11-24, `evidence/2026-11-28-tab-sih-republicado/`).

`members.csv` has one row per member (`census.py` wrote it: path, size, SHA-256, the date
stored in the zip) and, for each hash the repository already holds of that member, the
hash and its source: `evidence/2026-11-28-tab-sih-republicado/members.csv` for every member
of `sih-tab-2491e8d4f2db`, and `vinculos.json` for the members packaged from the earlier
editions. A member held under both has two rows.

- 885 members, the same paths as in `sih-tab-2491e8d4f2db` but one: `CNV/BR_regsaud.cnv`
  is now `CNV/br_regsaud.cnv`, and `census.py` compares the two.
- 882 of the 885 carry the date 2026-12-09 inside the zip; two are dated 2026-06-16 and
  one 2026-02-19, as in the previous edition.
- **918 recorded hashes compared, 857 equal.** Against `sih-tab-2491e8d4f2db`, 824 of the
  885 members are equal and 61 differ: `CNV/BR_macsaud.cnv`, `CNV/BR_micibge.cnv`,
  `CNV/br_regsaud.cnv`, `DBF/CBO.dbf`, `DBF/TB_SIGTAW.dbf`, the 28 `TCH??.dbf` and the 28
  `TCNES??.dbf`. Three of the 61 changed size.
- **None of the 61 is packaged.** The 33 members `vinculos.json` lists for this URL are all
  byte-identical in the new zip.

**What this settles.** Nothing `vinculos.json` packages changed, so no decode map is
regenerated and no dictionary moves to the new edition. The new edition is registered so
`DBF/LIBGESTOR.dbf` and `CNV/AUTORIZ.CNV` (#305), which have the same SHA-256 as in
`sih-tab-2491e8d4f2db`, can be cited from the edition the server returns today.

**What it does not settle.** What changed inside the 61 members: the repository keeps no
copy of the earlier edition, only its member hashes and sizes.
