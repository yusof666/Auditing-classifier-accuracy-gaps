"""Regenerate the tables from archived aggregates. Standard library only."""
from pathlib import Path
import csv, json, hashlib, math, sys
from statistics import mean,geometric_mean as gm,median

def write_csv(dest,rows):
    with dest.open("w",encoding="utf8",newline="") as f:
        wr=csv.DictWriter(f,list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)

def summarize(source,dest):
    blob=(source/'results.json').read_bytes()
    run=json.loads(blob)
    dest.mkdir(exist_ok=True,parents=True)
    rows=run['items']
    ids=list(dict.fromkeys(a['desc']['id'] for a in rows))
    assert not any(a.get('degenerate') for a in rows), 'Separate degenerate strata first'
    states=['clean','tree','shift']
    base=rows[0]['records'][0]
    exact=list(base['methods'])
    def main(r):return r['frac']==.10 and r['scale']==1.10
    R=[(a['desc']['id'],a['desc']['seed'],r) for a in rows for r in a['records']]
    MC=next(r['mc'] for _,_,r in R if main(r))
    all_m=exact+[k for k in MC if k not in exact]
    def get(r,k):
        if k in exact:return r['methods'][k]['pair_mse']
        return r['mc'][k]['pair_mse']
    grouped=[];pool=[];bounds=[];detail=[];main_rows=[]
    for a in rows:
        d=a['desc']
        pool.append(dict(id=d['id'],seed=d['seed'],pool=d['test'],disagreements=d['n'],
                         B=next(r['B'] for r in a['records'] if main(r)),classes=d['classes'],
                         seconds=a['seconds'],fit=d['fit_seconds']))
        for r in a['records']:
            g=r['methods']['guarded']
            main_rows.append(dict(id=d['id'],seed=d['seed'],state=r['state'],frac=r['frac'],scale=r['scale'],
                                  B=r['B'],L=r['L'],W=g['W'],P=g['P'],W_L=g['W']/r['L'],feasible=r['feasible'],
                                  support=len(r['strategy']),calls=r['calls'],gap=r['gap'],setup=r['setup'],
                                  selection_seconds=r['selection_seconds'],
                                  **{k:r['methods'][k]['pair_mse'] for k in exact}))
            if not main(r):continue
            for k,v in r['methods'].items():
                if 'bounds' not in v:continue
                b=v['bounds'];L=r['L']
                bounds.append(dict(id=d['id'],seed=d['seed'],state=r['state'],method=k,L=L,W_L=v['W']/L,
                                   lower=b['lower']/L,upper=b['upper']/L,width=(b['upper']-b['lower'])/L,
                                   exceeds_L_cap=int(b['lower']>1.1*L+1.e-7*L),
                                   exceeds_minimax_factor=int(b['lower']>1.1000001*r['methods']['worst']['W'])))
            for k,m in r['mc'].items():
                detail.append(dict(id=d['id'],seed=d['seed'],state=r['state'],method=k,**m,
                                   pair_se=m['MSE_se']*2/(4*d['test']**2),reps=r['mc_reps']))
    for st in states:
        for dataset in ids:
            selected=[r for i,seed,r in R if i==dataset and main(r) and r['state']==st]
            for k in all_m:
                mse=mean(get(r,k) for r in selected)
                guard=mean(get(r,'guarded') for r in selected)
                vals=[r['mc'][k] for r in selected] if k in MC else []
                ratio=guard/mse if mse else None
                grouped.append(dict(state=st,id=dataset,method=k,analytic=int(k in exact),mse=mse,
                                   guarded_over_method=ratio,regret=mean(v['regret'] for v in vals) if vals else None,
                                   hit=mean(v['hit'] for v in vals) if vals else None))
    comp=[]
    for st in states:
        for k in all_m:
            x=[a for a in grouped if a['state']==st and a['method']==k]
            rr=[a['guarded_over_method'] for a in x if a['guarded_over_method'] is not None]
            v=[a for a in detail if a['method']==k and a['state']==st]
            def se(key):
                return math.sqrt(sum(a[key]**2 for a in v))/len(v) if v else None
            comp.append(dict(state=st,method=k,analytic=x[0]['analytic'],datasets=len(rr),
                avg_mse=mean(a['mse'] for a in x),gm=gm(rr) if min(rr)>0 else 0.,lo=min(rr),hi=max(rr),
                wins=sum(y<1 for y in rr),ties=sum(y==1 for y in rr),
                regret=mean(a['regret'] for a in v) if v else None,regret_se=se('regret_se'),
                hit=mean(a['hit'] for a in v) if v else None,hit_se=se('hit_se'),
                pair_se=se('pair_se') if k not in exact else 0.))
    tests=[]
    if run['mode']=='test':
        for st,k in [('clean','difference'),('shift','proxy')]:
            a=next(c for c in comp if c['state']==st and c['method']==k)
            w=a['wins']; n=a['datasets']-a['ties']
            p=sum(math.comb(n,j) for j in range(w,n+1))/2**n
            tests.append(dict(state=st,method=k,wins=w,n=n,gm=a['gm'],p=p))
        largest=0.
        for j,t in enumerate(sorted(tests,key=lambda x:x['p'])):
            largest=min(1.,max(largest,t['p']*(2-j)))
            t.update(holm=largest,supported=bool(largest<.05 and t['gm']<1))
    sens=[]
    for st,frac,rho in dict.fromkeys((r['state'],r['frac'],r['scale']) for _,_,r in R):
        S=[(i,r) for i,_,r in R if (r['state'],r['frac'],r['scale'])==(st,frac,rho)]
        def aggregate(k):
            return [mean(get(r,k) for j,r in S if j==i) for i in ids]
        def ratio(k):
            return gm(a/b for a,b in zip(aggregate('guarded'),aggregate(k)) if b)
        sens.append(dict(state=st,frac=frac,scale=rho,feasible=sum(r['feasible'] for i,r in S),
                         support2=sum(len(r['strategy'])==2 for i,r in S),cases=len(S),
                         mean_pair=mean(aggregate('guarded')),**{k:ratio(k) for k in exact}))
    primary=[r for i,s,r in R if main(r)]
    out=dict(mode=run['mode'],sha256=hashlib.sha256(blob).hexdigest(),datasets=len(ids),splits=len(rows),
             inherited=run.get('inherited',{}).get('splits',0),records=len(R),primary=len(primary),
             feasible=sum(r['feasible'] for r in primary),
             max_W_L=max(r['methods']['guarded']['W']/r['L'] for r in primary),
             all_feasible=sum(r['feasible'] for i,s,r in R),
             max_gap=max(abs(r['gap'] or 0.) for i,s,r in R),
             mixture=sum(len(r['strategy'])>1 for r in primary),
             P_gain_over_safer=mean(1-r['methods']['guarded']['P']/r['methods']['safer_end']['P'] for r in primary),
             trials_per_method=run['reps'],time_seconds=sum(a['seconds'] for a in rows),
             selection_median=median(r['selection_seconds'] for r in primary),
             main_total_median=median(r['setup']+r['selection_seconds'] for r in primary),
             main_total_max=max(r['setup']+r['selection_seconds'] for r in primary),
             tests=tests)
    for filename,values in [('performance',comp),('by_dataset',grouped),('sensitivity',sens),
           ('risk',main_rows),('mc',detail),('pools',pool),('bounds',bounds)]:
        write_csv(dest/(filename+'.csv'),values)
    (dest/'summary.json').write_text(json.dumps(out,indent=2,allow_nan=False),encoding='utf8')
    print(json.dumps(out,indent=2))

if __name__=='__main__':summarize(Path(sys.argv[1]),Path(sys.argv[2]))
