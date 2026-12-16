"""Input-only feasible weight domains; no model predictions or measured labels."""
import numpy as np
from scipy.optimize import linprog

MATERIAL_FIELDS={
    'apo':['apo_type'], 'phos':[f'phos_{s}_type' for s in ('primary','secondary','tertiary')],
    'cargo':[f'cargo_{s}_type' for s in ('primary','secondary','tertiary')],
    'helper_lipid':[f'helper_lipid_{s}_type' for s in ('primary','secondary')],
    'neutral_lipid':[f'neutral_lipid_{s}_type' for s in ('primary','secondary')],
    'surface_ligand':['surface_ligand_type'],
    'solvent':[f'solvent_{s}_type' for s in ('primary','secondary')],
}

REASONS={
    'insufficient_paper_support':'该系列的文献支持数量不足',
    'unavailable_or_unknown_material':'包含未列为可用的材料，或材料身份未知',
    'fixed_context_mismatch':'已有系列的固定材料或工艺与请求不一致',
    'fixed_outside_supported_range':'指定固定值超出该系列历史范围',
    'bounds_outside_supported_range':'请求范围与历史支持范围不相交',
    'no_representable_value':'请求范围内没有符合输出精度的可表示值',
    'joint_constraints_infeasible_in_supported_hull':'在已有数据支持的组合范围内无法同时满足这些条件',
    'constraint_solver_failed':'数值求解未成功，不能据此断言条件无解',
    'insufficient_feasible_paper_support':'施加条件后，仍可参与的参考文献数量不足',
    'catboost_size_outside_target':'CatBoost 粒径预测超出目标范围',
    'extra_trees_size_outside_target':'ExtraTrees 粒径预测超出目标范围',
    'ensemble_size_outside_target':'组合模型粒径预测超出目标范围',
    'shape_score_below_threshold':'目标形态分数未达到门槛',
    'non_finite_prediction':'模型输出包含非有限数值',
    'no_novel_recipe_within_budget':'本次搜索预算内没有产生满足硬约束的库外输入',
    'near_reference':'候选与参考输入距离过近',
    'diversity':'候选与已选结果过于相似',
    'local_stability':'小幅改变可行权重后未能持续通过筛选',
}


def unavailable_materials(row, availability):
    mismatches=[]
    for group,allowed in availability.items():
        for field in MATERIAL_FIELDS[group]:
            name=row.get(field)
            if name=='none': continue
            if name is None or name=='not_reported' or name not in allowed:
                mismatches.append({'field':field,'material':name})
    return mismatches


def constrain_family(family, query, precision):
    """Find a finite, feasible search hull inside the historical input hull.

    None indicates no supported domain, never physical impossibility.
    Numerical solver failure is distinguished from an infeasible LP.
    """
    f=family
    m=len(f['anchors'])
    eq=[np.ones(m)];rhs=[1.]
    ub=[];limits=[]
    output_bounds={}
    active=False
    for j,key in enumerate(f['variables']):
        lo,hi=f['bounds'][key]
        lower,upper=lo,hi
        normalized=(f['anchors'][:,j]-lo)/(hi-lo)
        if key in query['fixed']:
            value=query['fixed'][key]
            if value is None or not lo<=value<=hi:
                return None, {'code':'fixed_outside_supported_range','field':key,'supported':[lo,hi]}
            eq.append(normalized);rhs.append((value-lo)/(hi-lo));active=True
        elif key in query['bounds']:
            lower=max(lower,query['bounds'][key][0])
            upper=min(upper,query['bounds'][key][1])
            if lower>upper:
                return None, {'code':'bounds_outside_supported_range','field':key,'supported':[lo,hi]}
            if lower>lo or upper<hi:
                ub.extend([normalized,-normalized])
                limits.extend([(upper-lo)/(hi-lo),-(lower-lo)/(hi-lo)])
                active=True
        if key not in query['fixed']:
            scale=10**precision(key)
            lower=float(np.ceil(lower*scale)/scale)
            upper=float(np.floor(upper*scale)/scale)
            if lower>upper:
                return None, {'code':'no_representable_value','field':key}
        output_bounds[key]=[lower,upper]
    if not active:
        return {**f,'search_vertices':np.eye(m),'output_bounds':output_bounds,'constraint_active':False},None
    aeq=np.asarray(eq);beq=np.asarray(rhs)
    aub=np.asarray(ub) if ub else None
    bub=np.asarray(limits) if limits else None
    def solve(direction):
        return linprog(direction,A_ub=aub,b_ub=bub,A_eq=aeq,b_eq=beq,bounds=(0,1),
                       method='highs',options={'primal_feasibility_tolerance':1e-9,
                                               'dual_feasibility_tolerance':1e-9})
    feasible=solve(np.zeros(m))
    if not feasible.success:
        code='joint_constraints_infeasible_in_supported_hull' if feasible.status==2 else 'constraint_solver_failed'
        return None, {'code':code,'solver_status':int(feasible.status),'message':feasible.message}
    vertices=[]
    rng=np.random.default_rng(np.random.SeedSequence([query['seed'],int(f['family_id'][1:]),271]))
    directions=np.vstack([np.eye(m),-np.eye(m),rng.normal(size=(12,m))])
    for result in [feasible]+[solve(c) for c in directions]:
        if not result.success:
            return None, {'code':'constraint_solver_failed','solver_status':int(result.status),'message':result.message}
        weights=np.maximum(result.x,0)
        weights/=weights.sum()
        valid=(np.max(np.abs(aeq@weights-beq))<=2e-8 and
               (aub is None or np.max(aub@weights-bub)<=2e-8))
        if not valid:
            return None, {'code':'constraint_solver_failed','message':'Residual exceeds 2e-8 in normalized weight constraints.'}
        if not any(np.allclose(weights,v,rtol=0,atol=1e-8) for v in vertices):
            vertices.append(weights)
    return {**f,'search_vertices':np.asarray(vertices),'output_bounds':output_bounds,'constraint_active':True},None
