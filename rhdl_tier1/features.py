from collections import Counter
from pathlib import Path
import math

import numpy as np
import pandas as pd
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "rHDL_dataset_cleaned (1206)(1).xlsx"
DICTIONARY = ROOT / "处方特征 (1130)(1).xlsx"
OUTPUT = ROOT / "results"
SLOTS = ("primary", "secondary", "tertiary")
COMPONENTS = {"phos": 3, "neutral_lipid": 2, "helper_lipid": 2, "cargo": 3}
LABELS = ("core_shell_structure", "discoidal", "spherical")
TARGETS = ("Shape_Observed", "Size_Mean_nm", "PDI", "Zeta_mV", "EE_1_fraction",
           "DL_1_fraction", "EE_2_fraction", "DL_2_fraction")
LIPIDS = {"phos", "chol", "neutral_lipid", "helper_lipid"}
IDS = {"formulation_id", "ref_id", "ratio_metric"}
SPARSE = {"temp_pre_primary_c", "temp_pre_dispersion_c", "time_pre_h"}
PROCESS_START = "has_detergent"
ALIASES = {
    "cargo": {"rapamycin": "Rapamycin", "coumarin_6": "coumarin 6",
              "acetylated_NAPVSIPQ": "Acetylated_NAPVSIPQ"}
}
PROPERTIES = {
    "phos": ("headgroup", "total_carbon_length", "num_double_bonds", "mw_g_mol",
             "lipid_tm_c", "net_charge", "lipid_source"),
    "neutral_lipid": ("headgroup", "total_carbon_length", "num_double_bonds",
                      "mw_g_mol", "lipid_tm_c", "net_charge"),
    "helper_lipid": ("anchor_type", "mw_g_mol", "peg_mw_da", "net_charge",
                     "is_responsive", "is_imaging", "is_reactive"),
    "surface_ligand": ("ligand_class", "target_type", "is_targeting", "is_cationic",
                       "is_peptide_protein", "approx_mw_da"),
    "apo": ("structural_class", "approx_mw_da", "is_mimetic_peptide",
            "is_mutant_or_modified", "pi_theoretical", "net_charge_ph7_4",
            "gravy_index", "aliphatic_index", "instability_index"),
    "cargo": ("cargo_class", "mw_g_mol", "logp_approx", "cargo_size_nm", "cargo_zeta_mv",
              "is_particulate_template", "is_electrostatic_complex", "is_covalent_conjugate",
              "cargo_active_category"),
}
CATEGORICAL_PROPERTIES = {"headgroup", "lipid_source", "anchor_type", "ligand_class",
                          "target_type", "structural_class", "cargo_class", "cargo_active_category"}
APPROXIMATE = {"EPC", "SPC", "SHPC", "eSM"}


def present(value):
    return value is not None and str(value).strip() not in ("", "none", "not_reported")


def number(value):
    if value is None or isinstance(value, bool):
        return np.nan
    try:
        v = float(value)
        return v if math.isfinite(v) else np.nan
    except (ValueError, TypeError):
        return np.nan


def fraction(a, b):
    return a / b if np.isfinite(a) and np.isfinite(b) and b > 0 else np.nan


def read_rows(path=DATA):
    with Path(path).open("rb") as stream:
        book = load_workbook(stream, read_only=True, data_only=True)
        names, *rows = book.active.values
        book.close()
    return [{name: value for name, value in zip(names, row) if name}
            for row in rows if row[0] is not None]


def read_dictionary(path=DICTIONARY):
    book = load_workbook(path, read_only=True, data_only=True)
    headers = {"phos_name": "phos", "short_name": "neutral_lipid",
               "helper_name": "helper_lipid", "helper_lipids_name": "helper_lipid",
               "surface_ligand_type": "surface_ligand", "apo_type": "apo", "cargo_type": "cargo"}
    records = {kind: {} for kind in PROPERTIES}
    for sheet in book:
        if sheet.title == "cholesterol":
            continue
        kind, cols = None, ()
        for row in sheet.values:
            if row[0] in ("solvent_type", "buffer_assembly_type"):
                kind, cols = None, ()
            elif row[0] in headers:
                kind, cols = headers[row[0]], row
            elif row[0] is None:
                continue
            elif kind and (kind != "phos" or row[4] is not None):
                key = str(row[0]).strip()
                props = {p: v for p, v in zip(cols, row) if p in PROPERTIES[kind] and v is not None}
                records[kind].setdefault(key, {}).update(props)
    book.close()
    return records


class Features:
    def __init__(self, dictionary, header):
        self.dictionary = dictionary
        self.raw = [name for name in header if name not in TARGETS and name not in IDS]
        self.process = set(self.raw[self.raw.index(PROCESS_START):])
        self.tags = {}
        self.categorical = set()
        self.identities = {}

    def lookup(self, kind, value):
        if not present(value):
            return {}
        name = str(value).strip()
        return self.dictionary[kind].get(ALIASES.get(kind, {}).get(name, name), {})

    def transform(self, rows):
        return pd.DataFrame([self.row_features(row) for row in rows])

    def row_features(self, row):
        result = {}

        def add(key, value, *tags, categorical=False):
            self.tags[key] = set(tags)
            if categorical:
                self.categorical.add(key)
                result[key] = str(value).strip() if present(value) or value == "none" else "not_reported"
            else:
                result[key] = number(value)

        groups, descriptors = {}, {}
        for kind, count in COMPONENTS.items():
            groups[kind] = []
            for slot in SLOTS[:count]:
                key = f"{kind}_{slot}"
                name = row.get(key + "_type")
                amount = number(row.get(key + "_ratio"))
                basis = row.get(key + "_ratio_basis", "molar")
                if not present(name) and name == "none":
                    basis = "none"
                groups[kind].append((key, name, amount, basis))
        slots = {key: (kind, name, amount, basis)
                 for kind, group in groups.items() for key, name, amount, basis in group}
        for kind in ("apo", "surface_ligand"):
            key = kind
            slots[key] = (kind, row.get(key + "_type"), number(row.get(key + "_ratio")), "molar")

        def derived_amount(group, basis):
            entries = [(name, amount, unit) for _, name, amount, unit in group if name != "none"]
            if not entries:
                return 0.0
            if all(present(name) and np.isfinite(amount) and unit == basis
                   for name, amount, unit in entries):
                return sum(amount for _, amount, _ in entries)
            return np.nan

        amounts = {kind: derived_amount(groups[kind], "molar") for kind in LIPIDS - {"chol"}}
        amounts["chol"] = number(row.get("chol_ratio"))
        total = sum(amounts.values())
        corrected = {"total_phospholipid_molar_ratio": amounts["phos"], "total_lipid_molar_ratio": total}
        corrected.update({f"{kind}_molar_fraction_of_total_lipid": fraction(amount, total)
                          for kind, amount in amounts.items()})
        for key in self.raw:
            if key == "phos_molar_fraction_of_total_lipid":
                continue
            value = corrected.get(key, row.get(key))
            tags = {"raw"}
            if key.startswith("phos_") or key == "total_phospholipid_molar_ratio":
                tags.add("phos")
            for kind in ("chol", "neutral_lipid", "helper_lipid", "surface_ligand", "apo", "cargo"):
                if key.startswith(kind + "_"):
                    tags.add(kind)
            if key.startswith("ligand_"):
                tags.add("surface_ligand")
            if key == "has_particulate_cargo":
                tags.update(("cargo", "particulate"))
            if key == "total_lipid_molar_ratio" or "fraction_of_total_lipid" in key:
                tags.update(LIPIDS)
            if key in self.process:
                tags.add("process")
            if key in SPARSE:
                tags.add("sparse")
            categorical = (key.endswith(("_type", "_basis")) or key.startswith("method_")
                           or key == "ligand_attachment_phase")
            add(key, value, *tags, categorical=categorical)

        for key, (kind, name, amount, basis) in slots.items():
            prop = self.lookup(kind, name)
            descriptors[key] = prop
            match = int(bool(prop)) if present(name) else np.nan
            self.identities[key + "_type"] = key + "_descriptor_match_flag"
            add(key + "_descriptor_match_flag", match, kind, "descriptor")
            for descriptor in PROPERTIES[kind]:
                tags = {kind, "descriptor"}
                if descriptor in ("cargo_size_nm", "cargo_zeta_mv", "is_particulate_template"):
                    tags.add("particulate")
                add(key + "_desc_" + descriptor, prop.get(descriptor), *tags,
                    categorical=descriptor in CATEGORICAL_PROPERTIES)
            if kind in ("cargo", "helper_lipid"):
                for unit in ("molar", "weight"):
                    value = amount if basis == unit or name == "none" else np.nan
                    add(f"{key}_ratio_{unit}", value, kind, "unit")

        eligible = {}
        for kind, group in groups.items():
            active = [(key, amount, unit) for key, name, amount, unit in group if present(name)]
            eligible[kind] = active
            units = ("molar", "weight") if kind in ("cargo", "helper_lipid") else ("molar",)
            for unit in units:
                denom = derived_amount(group, unit)
                single = len(active) == 1 and len([name for _, name, _, _ in group if name != "none"]) == 1
                if kind == "cargo":
                    add("cargo_total_" + unit, denom, "cargo")
                properties = [k for k in PROPERTIES[kind] if k not in CATEGORICAL_PROPERTIES
                              and not k.startswith("is_") and k not in ("cargo_size_nm", "cargo_zeta_mv")]
                for prop in properties:
                    weighted = sum(amount * number(descriptors[key].get(prop)) for key, amount, _ in active)
                    value = fraction(weighted, denom)
                    if single and kind == "helper_lipid" and active[0][2] == unit:
                        value = descriptors[active[0][0]].get(prop)
                    add(f"{kind}_weighted_{prop}" + ("_weight" if unit == "weight" else ""),
                        value, kind, "descriptor")

        phos = eligible["phos"]

        def composition(entries, denom, property_name, predicate):
            values = [descriptors[key].get(property_name) for key, _, _ in entries]
            if any(value is None for value in values):
                return np.nan
            return fraction(sum(amount for (_, amount, _), value in zip(entries, values) if predicate(value)), denom)

        for head in ("PC", "PE", "PG", "PS"):
            add("phos_headgroup_" + head, composition(phos, amounts["phos"], "headgroup",
                                                       lambda value: value == head), "phos", "descriptor")
        for name, prop, pred in [("anionic", "net_charge", lambda v: number(v) < 0),
                                 ("saturated", "num_double_bonds", lambda v: number(v) == 0),
                                 ("unsaturated", "num_double_bonds", lambda v: number(v) > 0)]:
            add("phos_" + name, composition(phos, amounts["phos"], prop, pred), "phos", "descriptor")
        add("phos_has_approximate_material", int(any(name in APPROXIMATE for _, name, _, _ in groups["phos"])),
            "phos", "descriptor")

        for category in ("CE", "TG"):
            match = {"CE": "Sterol-Ester", "TG": "Glycerol-Ester"}[category]
            add("neutral_" + category, composition(eligible["neutral_lipid"], amounts["neutral_lipid"],
                                                    "headgroup", lambda value: value == match),
                "neutral_lipid", "descriptor")

        for key, numerator, denominator, tags in [
            ("apo_to_total_lipid", number(row.get("apo_ratio")), total, LIPIDS),
            ("chol_to_phos", amounts["chol"], amounts["phos"], {"chol", "phos"}),
            ("neutral_to_phos", amounts["neutral_lipid"], amounts["phos"], {"neutral_lipid", "phos"}),
            ("ligand_to_total_lipid", number(row.get("surface_ligand_ratio")), total, LIPIDS | {"surface_ligand"}),
            ("detergent_to_total_lipid", number(row.get("detergent_ratio")), total, LIPIDS | {"process"}),
            ("cargo_to_lipid_molar", derived_amount(groups["cargo"], "molar"), total, LIPIDS | {"cargo"}),
        ]:
            add(key, fraction(numerator, denominator), "ratio", *tags)
        add("delta_pH_pI", number(row.get("ph_assembly")) - number(descriptors["apo"].get("pi_theoretical")),
            "apo", "process", "descriptor")

        active_cargo = eligible["cargo"]
        cores = [number(descriptors[key].get("cargo_size_nm")) for key, _, _ in active_cargo
                 if descriptors[key].get("is_particulate_template") == 1]
        known_particulate = [descriptors[key].get("is_particulate_template") for key, _, _ in active_cargo]
        add("particulate_count", sum(known_particulate) if None not in known_particulate else np.nan,
            "cargo", "particulate", "descriptor")
        add("max_core_size_nm", max((v for v in cores if np.isfinite(v)), default=np.nan),
            "cargo", "particulate", "descriptor")

        high, low = number(row.get("temp_assembly_high_c")), number(row.get("temp_assembly_low_c"))
        tm = result["phos_weighted_lipid_tm_c"]
        add("temp_span", high - low, "process", "thermal")
        add("delta_T_high", high - tm, "process", "phos", "descriptor", "thermal")
        add("delta_T_low", low - tm, "process", "phos", "descriptor", "thermal")
        add("crosses_Tm", int(low <= tm <= high) if all(np.isfinite(v) for v in (high, low, tm)) else np.nan,
            "process", "phos", "descriptor", "thermal")
        cycles = number(row.get("num_thermal_cycles"))
        method = row.get("method_assembly")
        thermal = 1 if method in ("thermal_cycling", "freeze_thaw_cycling") else (
            int(cycles > 0) if np.isfinite(cycles) else np.nan)
        add("thermal_cycle_flag", thermal, "process")
        return result

    def match_report(self, rows):
        seen = Counter()
        matches = Counter()
        for row in rows:
            for kind in PROPERTIES:
                keys = [f"{kind}_{slot}_type" for slot in SLOTS[:COMPONENTS[kind]]] if kind in COMPONENTS else [kind + "_type"]
                for key in keys:
                    name = row.get(key)
                    if present(name):
                        seen[kind, name] += 1
                        matches[kind, name] += bool(self.lookup(kind, name))
        return [{"group": kind, "material": name, "slots": n, "matched_slots": matches[kind, name]}
                for (kind, name), n in sorted(seen.items())]


