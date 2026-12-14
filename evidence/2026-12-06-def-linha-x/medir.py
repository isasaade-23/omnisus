"""The initial of every DEF line, the line of every field link, and the X-line links' values.

    uv run --locked python evidence/2026-12-06-def-linha-x/medir.py

Reads only committed files: the DEF members of `sources/cnv/` (each checked against the
SHA-256 `sources/cnv/vinculos.json` records for it), the dictionaries, the DBC fixtures
of `tests/fixtures/dbc/` and `evidence/2026-11-18-sim-valores-do/valores.csv`. Writes,
next to itself:

- `linhas.csv`: per DEF, how many lines start with each character (`""` is an empty line);
- `vinculos.csv`: per field link of `vinculos.json`, the DEF that gives it and the
  character its line starts with, found as `gerar_decode_cnv.py` finds the line;
- `fixtures.csv`: per fixture and field linked on an `X` or `x` line, the records with a
  value, the blank ones, and the non-blank ones whose value is not a key of the field's
  `x-decode` (found with `decode_coverage`);
- `sim_valores_do.csv`: the same count for the `sim_obitos` fields linked on an `X` or
  `x` line, on the counts of `evidence/2026-11-18-sim-valores-do/valores.csv`.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path

import duckdb

from omnisus.sources.datasus_ftp.parse import dbc_bytes_to_lazyframe
from omnisus.transforms.dictionaries import decode_coverage, load_dicionario

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CNV = ROOT / "sources/cnv"
DBC = ROOT / "tests/fixtures/dbc"
SIM_VALORES = ROOT / "evidence/2026-11-18-sim-valores-do/valores.csv"
X = ("X", "x")
# The DBC fixtures whose gaps `tests/unit/transforms/test_decode_coverage.py` pins in
# `REMAINING`, by dataset, and the ER one it reads for `co_erro`.
# DOEXT, DOINF and DOMAT have no entry in vinculos.json: gerar_subconjuntos_sim.py gives
# their fields the sim_obitos definition, CNV map included, so they take its links.
FIXTURES = {
    "cnes_dados_complementares": ["cnes_dc_rr_2024_01_mini"],
    "cnes_equipamentos": ["cnes_eq_rr_2024_01_mini"],
    "cnes_equipes": ["cnes_ep_rr_2024_01_mini"],
    "cnes_estabelecimentos": ["cnes_rr_2024_01_mini"],
    "cnes_estabelecimentos_ensino": ["cnes_ee_rr_2019_12_mini"],
    "cnes_estabelecimentos_filantropicos": ["cnes_ef_ap_2024_01_mini"],
    "cnes_gestao_metas": ["cnes_gm_rr_2024_01_mini"],
    "cnes_habilitacoes": ["cnes_hb_rr_2024_01_mini"],
    "cnes_incentivos": ["cnes_in_rr_2024_01_mini"],
    "cnes_leitos": ["cnes_lt_rr_2024_01_mini"],
    "cnes_regras_contratuais": ["cnes_rc_rr_2024_01_mini"],
    "cnes_servicos_especializados": ["cnes_sr_rr_2024_01_mini"],
    "sia_apac_acompanhamento_bariatrica": ["sia_ab_se_2025_07_mini"],
    "sia_apac_cirurgia_bariatrica": ["sia_abo_sp_2024_01_mini"],
    "sia_apac_fistula_arteriovenosa": ["sia_acf_rr_2024_01_mini"],
    "sia_apac_laudos_diversos": ["sia_ad_rr_2024_01_mini"],
    "sia_apac_medicamentos": ["sia_am_rr_2024_01_mini"],
    "sia_apac_nefrologia": ["sia_an_pa_2014_10_mini", "sia_an_rr_2014_01_mini"],
    "sia_apac_quimioterapia": ["sia_aq_rr_2024_01_mini"],
    "sia_apac_radioterapia": ["sia_ar_ac_2024_01_mini"],
    "sia_apac_tratamento_dialitico": ["sia_atd_rr_2024_01_mini"],
    "sia_atencao_domiciliar": ["sia_sad_ma_2018_10_mini"],
    "sia_producao_ambulatorial": ["sia_pa_rr_2024_01_mini"],
    "sia_psicossocial": ["sia_ps_rr_2024_01_mini"],
    "sih_aih_reduzida": [
        "sih_rr_2024_01_mini",
        "sih_rd_rr_2025_01_excerpt",
        "sih_rd_rr_2025_03_excerpt",
    ],
    "sih_aih_reduzida_1992_1997": ["sih_rd_rr_1994_12_mini", "sih_rd_rr_1997_09_mini"],
    "sih_aih_reduzida_1998_2007": ["sih_rd_rr_2004_07_excerpt", "sih_rd_rr_2007_12_mini"],
    "sih_aih_rejeitada": ["sih_rj_rr_2024_01_mini"],
    "sih_aih_rejeitada_erro": ["sih_er_rr_2024_01_mini"],
    "sih_servicos_profissionais": ["sih_sp_rr_2024_01_mini"],
    "sim_obitos": ["sim_rr_2022_mini", "sim_rr_2023_mini"],
    "sim_obitos_cid9": ["sim_cid9_rr_1995_mini"],
    "sim_obitos_externos": ["sim_doext_br_2023_excerpt"],
    "sim_obitos_fetais": ["sim_dofet_br_2023_excerpt"],
    "sim_obitos_infantis": ["sim_doinf_br_2023_excerpt"],
    "sim_obitos_maternos": ["sim_domat_br_2023_mini"],
    "sinan_chagas": ["sinan_chagas_br_2023"],
    "sinan_dengue": ["sinan_dengue_br_2017_excerpt"],
    "sinan_hanseniase": ["sinan_hanseniase_br_2026"],
    "sinan_tuberculose": ["sinan_tuberculose_br_2020_excerpt"],
    "sinasc_nascidos_vivos": ["sinasc_rr_2022_mini"],
}
SIM_SUBSETS = ("sim_obitos_externos", "sim_obitos_infantis", "sim_obitos_maternos")


def _generator():
    script = ROOT / "scripts/metadados/gerar_decode_cnv.py"
    spec = importlib.util.spec_from_file_location("gerar_decode_cnv", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(name: str, header: list[str], rows: list[list[object]]) -> None:
    with (HERE / name).open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def initials(vinculos: dict) -> list[list[object]]:
    """DEF, SHA-256, initial, lines: every DEF member, its bytes checked against vinculos.json."""
    rows = []
    for path in sorted(CNV.rglob("*"), key=lambda p: p.as_posix().lower()):
        if path.suffix.lower() != ".def":
            continue
        member = path.relative_to(CNV).as_posix()
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != vinculos["membros"][member]["sha256"]:
            raise ValueError(f"{member}: bytes differ from vinculos.json")
        # Split as parse_def splits; read_member refuses C1 bytes, so latin-1 adds no break.
        counts = Counter(line[:1] for line in raw.decode("latin-1").splitlines())
        rows += [[member, digest, c, n] for c, n in sorted(counts.items())]
    return rows


def links(vinculos: dict, gerar) -> list[list[object]]:
    """Dataset, field, table, DEF, initial: the line gerar_decode_cnv.py cites for each link."""
    rows = []
    for dataset, spec in vinculos["datasets"].items():
        for field, value in spec["campos"].items():
            defs = gerar.defs_for(spec, field, vinculos)
            for member in gerar.members_of(value):
                # One evidence entry per DEF whose package has the member, in order.
                cited = gerar.cited_defs(defs, member, vinculos)
                evidence = gerar.evidence_for(defs, field, member, vinculos)
                for def_path, entry in zip(cited, evidence, strict=True):
                    line = entry["locator"].split(": ", 1)[1]
                    rows.append([dataset, field, member, def_path, line[0]])
    return rows


def _x_fields(link_rows: list[list[object]]) -> dict[str, dict[str, str]]:
    """Dataset -> field -> initial, for the fields linked on an X or x line."""
    found: dict[str, dict[str, str]] = {}
    for dataset, field, _, _, initial in link_rows:
        if initial in X:
            found.setdefault(dataset, {})[field] = initial
    for subset in SIM_SUBSETS:
        found[subset] = found.get("sim_obitos", {})
    return found


def fixtures(x_fields: dict[str, dict[str, str]]) -> list[list[object]]:
    rows = []
    for dataset, names in sorted(FIXTURES.items()):
        fields = x_fields.get(dataset, {})
        for name in names if fields else []:
            raw = (DBC / f"{name}.dbc").read_bytes()
            frame = dbc_bytes_to_lazyframe(raw, dataset=dataset).collect()
            with duckdb.connect() as con:
                uncovered = decode_coverage(dataset, con.from_arrow(frame.to_arrow()))
            for field, initial in sorted(fields.items()):
                if field not in frame.columns:
                    continue
                values = [str(v) for v in frame[field].to_list() if v is not None]
                blank = sum(1 for v in values if not v.strip())
                outside = {
                    u.value: u.rows for u in uncovered if u.field == field and u.value.strip()
                }
                rows.append(
                    [
                        dataset,
                        name,
                        hashlib.sha256(raw).hexdigest(),
                        field,
                        initial,
                        len(values) - blank,
                        blank,
                        sum(outside.values()),
                        " ".join(f"{v}:{n}" for v, n in sorted(outside.items())),
                    ]
                )
    return rows


def sim_values(x_fields: dict[str, dict[str, str]]) -> list[list[object]]:
    keys = {
        f["name"]: {str(k) for k in f["x-decode"]}
        for f in load_dicionario("sim_obitos").fields
        if f.get("x-decode")
    }
    counts: dict[str, Counter[str]] = {}
    with SIM_VALORES.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["kind"] == "value":
                counts.setdefault(row["field"], Counter())[row["value"]] += int(row["records"])
    rows = []
    for field, initial in sorted(x_fields["sim_obitos"].items()):
        held = counts.get(field, Counter())
        filled = {v: n for v, n in held.items() if v.strip()}
        outside = {v: n for v, n in filled.items() if v not in keys[field]}
        rows.append(
            [
                field,
                initial,
                sum(filled.values()),
                sum(n for v, n in held.items() if not v.strip()),
                sum(outside.values()),
                " ".join(f"{v}:{n}" for v, n in sorted(outside.items())),
            ]
        )
    return rows


def main() -> int:
    vinculos = json.loads((CNV / "vinculos.json").read_text(encoding="utf-8"))
    link_rows = links(vinculos, _generator())
    x_fields = _x_fields(link_rows)
    _write("linhas.csv", ["def", "sha256", "inicial", "linhas"], initials(vinculos))
    _write("vinculos.csv", ["dataset", "campo", "tabela", "def", "inicial"], link_rows)
    _write(
        "fixtures.csv",
        [
            "dataset",
            "fixture",
            "sha256",
            "campo",
            "inicial",
            "preenchidos",
            "brancos",
            "fora_do_mapa",
            "valores_fora",
        ],
        fixtures(x_fields),
    )
    _write(
        "sim_valores_do.csv",
        ["campo", "inicial", "preenchidos", "brancos", "fora_do_mapa", "valores_fora"],
        sim_values(x_fields),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
