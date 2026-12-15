# CID fields of every ABO and AMP file (#312)

On 2026-12-15 the listing of `ftp://ftp.datasus.gov.br/dissemin/publicos/SIASUS/200801_/Dados/`
(55,044 lines, SHA-256 `472848c9397f7300e741078813fb9fec6dc2fdab973d84c578ab723e3808d9e7`)
named 1,635 `ABO??????.dbc` files and 917 `AMP??????.dbc` files. All were downloaded that
day; each has the size the listing gives. `medir.py` read them whole:

| Family | Dataset | Files | Records | Months | UFs |
| --- | --- | ---: | ---: | --- | ---: |
| ABO | `sia_apac_cirurgia_bariatrica` | 1,635 | 557,210 | 2014-01 to 2026-09 | 18 |
| AMP | `sia_apac_acompanhamento_multiprofissional` | 917 | 211,313 | 2016-03 to 2026-09 | 14 |

    uv run --locked python evidence/2026-12-15-sia-abo-amp-cid/medir.py DIR LISTING \
        evidence/2026-12-15-sia-abo-amp-cid

The files are not committed. `files.csv` gives each one's listed date, bytes, SHA-256,
records and the CID fields of its DBF header with their widths; `cid.csv`, for each
dataset, field and year, the filled rows, those with a row in `aux_cid10.codigo` of the
packaged bootstrap, and every value without one; `comorbidades.csv`, the values of the six
comorbidity fields of ABO by `ap_sexo`.

## What it counts

- Every ABO file has the same nine CID fields, all C(4): `ap_cidcas`, `co_cidprim`,
  `co_cidsec`, `ap_cid_c1` to `ap_cid_c5` and `ap_cid_co`. Every AMP file has three, C(4):
  `ap_cidpri`, `ap_cidsec` and `ap_cidcas`.
- `co_cidprim` and `co_cidsec` of ABO, and `ap_cidpri` and `ap_cidsec` of AMP, are `0000`
  in every record of every file.
- `ap_cidcas` has a CID-10 code with a row in 52,543 of the 557,210 ABO records and in
  17,560 of the 211,313 AMP records; the others hold `0000`.
- `ap_cid_c1` to `ap_cid_c5` each hold one code or a blank, the code that the title of
  its line in `APAC_Pos_Cirurgia_Bariatica.def` names (lines 40 to 44): `I10` (40,903
  records), `O243` (17,999), `E780` (13,154), `M199` (13,622) and `G473` (13,723).
- `O243` in `ap_cid_c2` is in 2,424 records of men (`ap_sexo` `M`). In `aux_cid10` it is
  "Diabetes mellitus pre-existente NE", chapter XV (pregnancy, childbirth and the
  puerperium).
- `ap_cid_co`, which no DEF line binds, is filled in 4,969 ABO records with 166 different
  values, all with a row in `aux_cid10`.

## What it does not show

- What `co_cidprim` and `co_cidsec` would hold if filled. `APAC_Cirurgia_Bariatica.DEF`,
  whose mask `DADOS\AB*.DBC` covers the published `ABO*.dbc` names, relates them to
  `S_CID.DBF` as "CID Principal/Topografia" and "CID Secundário" (lines 90 and 92);
  `APAC_Pos_Cirurgia_Bariatica.def`, the DEF `vinculos.json` gives ABO, does not name them.
- That the four fields that are always `0000` stay so: the count covers the files on the
  server on 2026-12-15.
- An AMP DEF: the `TAB_SIA.zip` the server listed on 2026-12-14 (74,068,281 bytes, SHA-256
  `66918dc697a16f80c7a5e989290cf0d620110cae1a5da963619eaa0d60d818fc`) has the same 13
  DEF files, none of which names `AMP`, and its `APAC_Cirurgia_Bariatica.DEF`,
  `APAC_Pos_Cirurgia_Bariatica.def`, `APAC_Dados_Comuns.DEF` and `CNV/CID_COM.CNV` have the
  bytes of the packaged copies (`CID_COM.CNV`: the SHA-256
  `evidence/2026-11-28-tab-sia-republicado/members.csv` records).
