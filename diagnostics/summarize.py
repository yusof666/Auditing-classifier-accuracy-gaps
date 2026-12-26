"""Generate retrospective summaries from recorded designs. No fitting or outcome access."""
from pathlib import Path
from statistics import geometric_mean,mean,median
import math,csv,sys,json

def save(folder,name,rows):
    with (folder/name).open('w',encoding='utf8',newline='') as f:
        out=csv.DictWriter(f,list(rows[0]))
        out.writeheader()
        out.writerows(rows)

def extract(tab,text):
    data=[]
    for a in json.loads((tab/'results.json').read_bytes())['items']:
        d=a['desc']
        data.extend((d['id'],d['seed'],d['test'],r) for r in a['records'] if r['frac']==.1 and r['scale']==1.1)
    for r in json.loads((text/'transfer.json').read_bytes()):
        data.append((r['domain'],11,r['test'],r))
    assert len(data)==108
    return data

def blends(data,folder):
    rows=[]
    summary=[]
    for ds,seed,N,r in data:
        m=r['methods']
        cap=1.1*r['L']
        w=m['worst']
        g=m['guarded']
        assert w['W']<=cap
        for key in ['ppi_mix','proxy_mix','no_offset','safer_end']:
            endpoint=m[key.removesuffix('_mix')]
            is_mix=key.endswith('_mix')
            t=(cap-w['W'])/(endpoint['W']-w['W']) if is_mix and endpoint['W']>cap else 1.
            assert 0<=t<=1
            a={k:t*endpoint[k]+(1-t)*w[k] for k in ['P','W','MSE']}
            assert a['W']<=cap+1.e-7*cap
            assert g['P']<=a['P']+1.e-7*max(1.,a['P'])
            scale=.5/(N*N)
            rows.append(dict(group=r['state'],dataset=ds,seed=seed,foil=key,weight=t if is_mix else '',
                        nominal=a['P']*scale,observed=a['MSE']*scale,w_ratio=a['W']/r['L'],
                        guarded_nominal=g['P']*scale,guarded_observed=g['MSE']*scale))
    for group,foil in dict.fromkeys((v['group'],v['foil']) for v in rows):
        entries=[v for v in rows if v['group']==group and v['foil']==foil]
        avg=[]
        for d in dict.fromkeys(v['dataset'] for v in entries):
            line=[v for v in entries if v['dataset']==d]
            avg.append([sum(v['guarded_'+k] for v in line)/sum(v[k] for v in line)
                        for k in ['observed','nominal']])
        wins=sum(x<1-1.e-10 for x,y in avg)
        losses=sum(x>1+1.e-10 for x,y in avg)
        summary.append(dict(group=group,foil=foil,settings=len(entries),datasets=len(avg),
            gm_mse=geometric_mean(x for x,y in avg),gm_proxy=geometric_mean(y for x,y in avg),
            wins=wins,ties=len(avg)-wins-losses,losses=losses,
            weight_mean=mean(v['weight'] for v in entries) if foil.endswith('_mix') else '',
            max_w_ratio=max(v['w_ratio'] for v in entries)))
    save(folder,'blends.csv',summary)
    save(folder,'blend_records.csv',rows)

def sensitivity(data,path,folder):
    base={(d,s,r['state']):r for d,s,N,r in data}
    rows=[]
    profile=json.loads((path/'profiles.json').read_bytes())
    assert len(profile['records'])==len(base)==108
    for e in profile['records']:
        r=base.pop((e['dataset'],e['seed'],e['state']))
        L=e['L']
        assert r['hash']==e['plan'] and r['L']==L and e['Wmin']==r['methods']['worst']['W']
        for key,series in e['profiles'].items():
            assert [z['percent'] for z in series]==[1,5,10,25,50,100]
            # Nesting preserves both certificates when extending the allowed radius.
            for j,v in enumerate(series):
                t=max(series[:j+1],key=lambda z:z['lower'])
                lower=t['lower']
                high=min(z['upper'] for z in series[j:])
                assert 0<=t['used']<=v['k'] and lower<=high+1.e-7*L
                assert r['methods'][key]['MSE']<=lower+1.e-7*L
                label=('breach' if lower>1.1*e['Wmin']+1.e-7*L else
                       'covered' if high<=1.1000001*L else 'open')
                rows.append(dict(group=e['state'],dataset=e['dataset'],seed=e['seed'],method=key,
                   percent=v['percent'],k=v['k'],used=t['used'],witness_at=t['percent'],
                   lower_L=lower/L,upper_L=high/L,width_L=(high-lower)/L,verdict=label,
                   guarded_same_L=t['same_guarded']/L,ratio_same=t['same_guarded']/lower,
                   observed_L=r['methods'][key]['MSE']/L,threshold_L=1.1*e['Wmin']/L))
    assert len(rows)==1944 and not base
    summary=[]
    for group,k,pct in dict.fromkeys((v['group'],v['method'],v['percent']) for v in rows):
        rec=[v for v in rows if (v['group'],v['method'],v['percent'])==(group,k,pct)]
        def med(key):return median(v[key] for v in rec)
        summary.append(dict(group=group,method=k,percent=pct,n=len(rec),
          **{label:sum(v['verdict']==label for v in rec) for label in ['covered','open','breach']},
          median_lower=med('lower_L'),median_upper=med('upper_L'),median_width=med('width_L'),
          max_width=max(x['width_L'] for x in rec),median_same_ratio=med('ratio_same')))
    save(folder,'local_records.csv',rows)
    save(folder,'local_summary.csv',summary)

if __name__=='__main__':
    tab,text,folder=map(Path,sys.argv[1:4])
    folder.mkdir(parents=True,exist_ok=True)
    study=extract(tab,text)
    blends(study,folder)
    if len(sys.argv)>4:sensitivity(study,Path(sys.argv[4]),folder)
