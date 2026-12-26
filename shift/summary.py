"""Family-level comparisons from the sealed plans. All ratios use the first method as numerator."""
from pathlib import Path
import json,math
root=Path(__file__).resolve().parent
def gm(v):
    assert min(v)>0
    return math.exp(sum(map(math.log,v))/len(v))
def summarize():
    results=root/'results'
    data=json.loads((results/'plans-scored.json').read_text())
    pools=data['pools']
    gas=['gas%d'%i for i in range(4,11)]
    assert set(pools)==set(gas+['har'])
    family={}
    for f,ids in [('Gas',gas),('HAR',['har'])]:
        records=[]
        for i in range(7):
            rows=[pools[k]['records'][i] for k in ids]
            plans=[json.loads((results/'plans'/(k+'.json')).read_text())[i] for k in ids]
            t,c=rows[0]['temp'],rows[0]['rho']
            assert all((r['temp'],r['rho'])==(t,c) for r in rows+plans)
            scores=[r['scores'] for r in rows]
            def ratio(x,y):
                if any(min(v[x]['mse'],v[y]['mse'])<=0 for v in scores): return None
                return gm([v[x]['mse']/v[y]['mse'] for v in scores])
            def avg(values):return sum(values)/len(values)
            records.append(dict(temp=t,cap=c,cal={k:avg([r['cal'][k] for r in rows]) for k in rows[0]['cal']},
                single_over={k:ratio('single',k) for k in scores[0]},full_fsr=ratio('full','fsr'),
                full_vs_difference=ratio('full','difference'),max_width=max((r['bounds']['single'][1]-r['bounds']['single'][0])/r['L'] for r in rows),
                max_single=max(r['scores']['single']['W']/r['L'] for r in rows),
                premium_bound=max(p['solver']['bound']/v['center_mix']['P'] for p,v in zip(plans,scores)),
                max_mc_rse=max([v['se']/v['R'] for s in scores for v in s.values() if 'se' in v and v['R']>0] or [0.]),
                fsr_violation=sum(r['bounds'].get('fsr',[0])[0]>c*r['scores']['safe']['W'] for r in rows) if c==1.1 else None))
        family[f]=records
    gates={k:all(x[i]['single_over'][k] is not None and x[i]['single_over'][k]<=cut for x in family.values()) for k,cut,i in [('full',1.05,0),('fsr',1.10,0)]}
    gates['stable']=all(x[i]['single_over']['full'] is not None and x[i]['single_over']['full']<=1.05 for x in family.values() for i in [0,5,6])
    return dict(seal=data['seal'],gates=gates,family=family)
if __name__=='__main__':
    obj=summarize()
    (root/'summary.json').write_text(json.dumps(obj,indent=1,allow_nan=False)+'\n',encoding='utf8')
    print(obj['gates'])
    for name,rows in obj['family'].items():
        for r in rows:
            if r['cap']==1.1:print(name,r['temp'],{k:round(v,4) if v is not None else None for k,v in r['single_over'].items()},r['cal'],r['fsr_violation'])
