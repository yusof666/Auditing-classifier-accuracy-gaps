"""Independently audit aggregate tables using archived results only."""
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys


def require(test, message):
    if not test: raise ValueError(message)


def close(a,b):
    return math.isclose(float(a),float(b),rel_tol=1e-9,abs_tol=1e-12)


def table(path):
    with path.open(encoding='utf8',newline='') as f: return list(csv.DictReader(f))


def main(run,folder):
    raw=(run/'results.json').read_bytes();data=json.loads(raw);summary=json.loads((folder/'summary.json').read_bytes())
    require(data['mode']=='test' and data['reps']==2048,'mode or repetitions')
    require(summary['sha256']==hashlib.sha256(raw).hexdigest(),'results digest')
    items=data['items'];require(len(items)==35 and data['inherited']['splits']==5,'split or inherited count')
    ids=(159,372,146,80,59,81,325); seeds=(11,29,47,71,97)
    require({(a['desc']['id'],a['desc']['seed']) for a in items}=={(i,s) for i in ids for s in seeds},'split coverage')
    records={};pools={};seconds=0.
    for item in items:
        d=item['desc'];key=(d['id'],d['seed']);require(key not in pools,'duplicate split');pools[key]=item
        seconds+=item['seconds'];require(len(item['records'])==19,'record count')
        for rec in item['records']:
            k=(*key,rec['state'],rec['frac'],rec['scale']);require(k not in records,'duplicate record');records[k]=rec
            require(rec['B']==min(d['n']-1,max(1,int(d['n']*rec['frac']))),'budget')
    require(close(summary['time_seconds'],seconds),'runtime sum')
    require(summary['datasets']==7 and summary['splits']==35 and summary['records']==665 and summary['primary']==105,'summary counts')
    risk=table(folder/'risk.csv');require(len(risk)==665,'risk rows')
    for row in risk:
        k=(int(row['id']),int(row['seed']),row['state'],float(row['frac']),float(row['scale']));r=records[k]
        require(int(row['B'])==r['B'] and close(row['W'],r['methods']['guarded']['W']) and close(row['L'],r['L']),'risk budget or bounds')
        for name,val in r['methods'].items():require(close(row[name],val['pair_mse']),'risk method '+name)
    mainrows={(i,s,state):records[(i,s,state,.1,1.1)] for i in ids for s in seeds for state in ('clean','shift','tree')}
    require(summary['feasible']==sum(x['feasible'] for x in mainrows.values()),'feasibility')
    require(close(summary['max_W_L'],max(x['methods']['guarded']['W']/x['L'] for x in mainrows.values())),'max W/L')
    require(close(summary['max_gap'],max(abs(x['gap']) for x in records.values())),'max dual gap')
    selection=[x['selection_seconds'] for x in mainrows.values()];total=[x['selection_seconds']+x['setup'] for x in mainrows.values()]
    require(close(summary['selection_median'],statistics.median(selection)) and close(summary['main_total_median'],statistics.median(total)) and close(summary['main_total_max'],max(total)),'selection timing')
    poolrows=table(folder/'pools.csv');require(len(poolrows)==35,'pool rows')
    for row in poolrows:
        item=pools[(int(row['id']),int(row['seed']))];d=item['desc']
        require(int(row['pool'])==d['test'] and int(row['disagreements'])==d['n'] and int(row['B'])==max(1,int(d['n']*.1)),'pool budget')
        require(close(row['seconds'],item['seconds']) and close(row['fit'],d['fit_seconds']),'pool time')
    by=table(folder/'by_dataset.csv'); lookup={(r['state'],int(r['id']),r['method']):r for r in by}
    require(len(lookup)==len(by),'duplicate dataset aggregate')
    comparisons={}
    for state in ('clean','shift','tree'):
        names=mainrows[(ids[0],seeds[0],state)]['methods']
        for name in names:
            for i in ids:
                value=statistics.mean(mainrows[(i,s,state)]['methods'][name]['pair_mse'] for s in seeds)
                guarded=statistics.mean(mainrows[(i,s,state)]['methods']['guarded']['pair_mse'] for s in seeds)
                row=lookup[(state,i,name)]
                require(row['analytic']=='1' and close(row['mse'],value) and close(row['guarded_over_method'],guarded/value),'dataset mean/ratio')
                comparisons[(state,i,name)]=guarded/value
        for name in ('ams','residual','ppat','ppat_half'):
            for i in ids:
                value=statistics.mean(mainrows[(i,s,state)]['mc'][name]['pair_mse'] for s in seeds)
                guarded=statistics.mean(mainrows[(i,s,state)]['methods']['guarded']['pair_mse'] for s in seeds)
                row=lookup[(state,i,name)]
                require(row['analytic']=='0' and close(row['mse'],value) and close(row['guarded_over_method'],guarded/value),'MC dataset mean/ratio')
                comparisons[(state,i,name)]=guarded/value
    perf=table(folder/'performance.csv')
    for row in perf:
        state,name=row['state'],row['method'];ratios=[comparisons[(state,i,name)] for i in ids]
        means=[float(lookup[(state,i,name)]['mse']) for i in ids]
        gm=math.exp(statistics.mean(math.log(v) for v in ratios))
        require(int(row['datasets'])==7 and close(row['avg_mse'],statistics.mean(means)) and close(row['gm'],gm)
                and close(row['lo'],min(ratios)) and close(row['hi'],max(ratios)),'performance aggregate')
        require(int(row['wins'])==sum(v<1 for v in ratios) and int(row['ties'])==sum(v==1 for v in ratios),'performance directions')
    tests=[]
    for state,name in (('clean','difference'),('shift','proxy')):
        ratios=[comparisons[(state,i,name)] for i in ids];wins=sum(v<1 for v in ratios);n=sum(v!=1 for v in ratios)
        p=sum(math.comb(n,j) for j in range(wins,n+1))/2**n
        tests.append({'state':state,'method':name,'wins':wins,'n':n,'ties':7-n,'p':p,'gm':math.exp(statistics.mean(map(math.log,ratios)))})
    order=sorted(range(2),key=lambda i:tests[i]['p']);previous=0.
    for rank,index in enumerate(order):
        previous=max(previous,min(1.,(2-rank)*tests[index]['p']));tests[index]['holm']=previous
    for actual,reported in zip(tests,summary['tests']):
        for key in ('state','method','wins','n'):require(actual[key]==reported[key],'test '+key)
        for key in ('gm','p','holm'):require(close(actual[key],reported[key]),'test '+key)
        require(reported['supported']==(actual['holm']<.05 and actual['gm']<1),'test support')
    bounds=table(folder/'bounds.csv');count=0;counts={}
    for row in bounds:
        key=(int(row['id']),int(row['seed']),row['state']);r=mainrows[key];v=r['methods'][row['method']]['bounds']
        require(close(row['lower'],v['lower']/r['L']) and close(row['upper'],v['upper']/r['L']),'bound table')
        flag=v['lower']>1.1*r['methods']['worst']['W'];count+=flag
        counts[row['method']]=counts.get(row['method'],0)+flag
        require(int(row['exceeds_minimax_factor'])==flag,'minimax flag')
    return {'datasets':7,'splits':35,'records':len(records),'primary':len(mainrows),'tests':tests,
            'bound_rows':len(bounds),'lower_exceeds_1_10_times_worst_W':count,
            'lower_exceeds_by_method':counts,
            'budget_min':min(x['B'] for x in mainrows.values()),'budget_max':max(x['B'] for x in mainrows.values()),
            'summed_seconds':seconds,'main_total_median':statistics.median(total),'main_total_max':max(total),
            'notes':['Numerical aggregate comparison does not independently re-evaluate labels or per-split risks.']}


if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Usage: python -B verify_tables.py RUN_DIRECTORY AGGREGATE_DIRECTORY')
    print(json.dumps(main(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
