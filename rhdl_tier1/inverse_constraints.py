"""Input-only feasible weight domains; no model predictions or measured labels."""
import numpy as np
from scipy.optimize import linprog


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
        return {**f,'search_vertices':np.eye(m),'output_bounds':output_bounds},None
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
    return {**f,'search_vertices':np.asarray(vertices),'output_bounds':output_bounds},None
