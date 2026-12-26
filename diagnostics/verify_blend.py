"""Independently verify post-hoc simple blends from archived design risks."""
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
import statistics
import sys


def close(a,b):
    return math.isclose(float(a),float(b),rel_tol=1e-9,abs_tol=1e-11)


def require(condition, message):
    if not condition: raise ValueError(message)


def main(tabular,text,summary):
    data=json.loads((tabular/'results.json').read_bytes())
    transfer=json.loads((text/'transfer.json').read_bytes())
    groups=defaultdict(list)
    for item in data['items']:
        for rec in item['records']:
            if rec['frac']==.1 and rec['scale']==1.1:
                groups[rec['state']].append((str(item['desc']['id']),item['desc']['test'],rec))
    for rec in transfer:groups['ordinary'].append((rec['domain'],rec['test'],rec))
    require({k:len(v) for k,v in groups.items()}=={'clean':35,'tree':35,'shift':35,'ordinary':3},'setting coverage')
    aggregates={}
    for state,settings in groups.items():
        for foil in ('ppi_mix','proxy_mix','no_offset','safer_end'):
            by=defaultdict(list);weights=[];ratios=[]
            for dataset,N,rec in settings:
                methods=rec['methods'];guard=methods['guarded'];worst=methods['worst'];cap=rec['cap']
                require(worst['W']<=cap+1e-7*max(1.,cap),'minimum-envelope cap')
                if foil.endswith('_mix'):
                    other=methods[foil[:-4]]
                    if other['W']<=cap: weight=1.
                    else:
                        require(other['W']>worst['W'],'invalid blend denominator')
                        weight=max(0.,min(1.,(cap-worst['W'])/(other['W']-worst['W'])))
                    values={key:weight*other[key]+(1-weight)*worst[key] for key in ('P','W','MSE')}
                    weights.append(weight)
                else:
                    values=methods[foil]
                require(values['W']<=cap+1e-7*max(1.,cap),'foil cap: '+foil)
                require(guard['P']<=values['P']+1e-7*max(1.,cap),'proxy optimum: '+foil)
                factor=2/(4*N*N)
                by[dataset].append((guard['MSE']*factor,values['MSE']*factor,guard['P']*factor,values['P']*factor))
                ratios.append(values['W']/rec['L'])
            mse=[];proxy=[]
            for entries in by.values():
                vals=[statistics.mean(row[i] for row in entries) for i in range(4)]
                require(vals[1]>0 and vals[3]>0,'zero denominator')
                mse.append(vals[0]/vals[1]);proxy.append(vals[2]/vals[3])
            ties=sum(abs(x-1)<=1e-10 for x in mse)
            wins=sum(x<1-1e-10 for x in mse)
            losses=len(mse)-wins-ties
            aggregates[(state,foil)]={'settings':len(settings),'datasets':len(by),
                 'gm_mse':math.exp(statistics.mean(map(math.log,mse))),
                 'gm_proxy':math.exp(statistics.mean(map(math.log,proxy))),
                 'wins':wins,'ties':ties,'losses':losses,
                 'weight_mean':statistics.mean(weights) if weights else None,'max_w_ratio':max(ratios)}
    with (summary/'blends.csv').open(encoding='utf8',newline='') as f:rows=list(csv.DictReader(f))
    require(len(rows)==16,'aggregate count');seen=set()
    for row in rows:
        key=(row['group'],row['foil']);require(key not in seen and key in aggregates,'duplicate/unknown aggregate');seen.add(key)
        expected=aggregates[key]
        for field in ('settings','datasets','wins','ties','losses'):
            require(int(row[field])==expected[field],f'{key} {field}')
        for field in ('gm_mse','gm_proxy','max_w_ratio'):
            require(close(row[field],expected[field]),f'{key} {field}')
        if expected['weight_mean'] is None:require(row['weight_mean']=='',f'{key} weight_mean')
        else:require(close(row['weight_mean'],expected['weight_mean']),f'{key} weight_mean')
    require(seen==set(aggregates),'missing aggregate')
    print(json.dumps({'status':'pass','groups':len(groups),'aggregates':len(rows),'settings':sum(map(len,groups.values())),
                      'note':'Post-hoc risk comparison; no label access or independent new samples.'},indent=2))


if __name__=='__main__':
    if len(sys.argv)!=4:raise SystemExit('Usage: python -B verify_blend.py TABULAR_RUN TEXT_RUN SUMMARY_DIRECTORY')
    main(*(Path(x) for x in sys.argv[1:]))
