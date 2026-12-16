"""Labels and exact-template checks for the prescription input page."""
import math

from .phospholipid_input import normalize_phospholipid_input


FIELD_LABELS = {
    'phos_count': '磷脂种类数', 'chol_ratio': '胆固醇比例（相对 Apo，摩尔比）',
    'neutral_lipid_count': '中性脂质种类数', 'helper_lipid_count': '辅助脂质种类数',
    'surface_ligand_type': '表面配体名称', 'surface_ligand_ratio': '表面配体比例（摩尔比）',
    'ligand_attachment_phase': '配体连接阶段', 'apo_type': 'Apo / 模拟肽名称',
    'apo_ratio': 'Apo 比例（有 Apo 时归一为 1）', 'cargo_count': '载荷种类数',
    'has_particulate_cargo': '是否含颗粒型载荷（1/0）',
    'has_detergent': '是否使用去污剂（1/0）', 'detergent_ratio': '去污剂比例（摩尔比）',
    'method_lipid_pre': '脂质预处理方法', 'solvent_primary_type': '主要有机溶剂',
    'solvent_primary_pct': '主要溶剂占有机溶剂总体积（v/v %）',
    'solvent_secondary_type': '第二有机溶剂',
    'solvent_secondary_pct': '第二溶剂占有机溶剂总体积（v/v %）',
    'solvent_count': '有机溶剂种类数',
    'temp_pre_primary_c': '主要预处理步骤温度（°C）',
    'temp_pre_dispersion_c': '形成液体分散体系的温度（°C）',
    'time_pre_h': '主要预处理持续时间（h）', 'method_assembly': '组装方法',
    'buffer_assembly_type': '组装缓冲液', 'ph_assembly': '组装 pH',
    'temp_assembly_high_c': '组装高温（°C）', 'temp_assembly_low_c': '组装低温（°C）',
    'num_thermal_cycles': '热循环次数', 'time_assembly_h': '组装时间（h）',
    'method_post': '后处理方法',
}
for kind, group in [('phos', '磷脂'), ('neutral_lipid', '中性脂质'),
                    ('helper_lipid', '辅助脂质'), ('cargo', '载荷')]:
    for slot, ordinal in [('primary', '第一'), ('secondary', '第二'), ('tertiary', '第三')]:
        stem = f'{kind}_{slot}'
        FIELD_LABELS[stem+'_type'] = ordinal+group+'名称'
        FIELD_LABELS[stem+'_ratio'] = ordinal+group+'比例（相对 Apo）'
        FIELD_LABELS[stem+'_ratio_basis'] = ordinal+group+'比例基准（molar / weight）'


def matches_template(sample, template):
    """Compare all submitted inputs; ignore IDs, outcomes and derived fields."""
    if not template:
        return False
    a, b = map(normalize_phospholipid_input, (sample, template))
    for key, value in a.items():
        expected = b.get(key)
        if value is None or expected is None:
            if value is not expected:
                return False
        elif isinstance(value, (int, float)) and isinstance(expected, (int, float)):
            if not math.isclose(value, expected, rel_tol=0, abs_tol=1e-9):
                return False
        elif value != expected:
            return False
    return True
