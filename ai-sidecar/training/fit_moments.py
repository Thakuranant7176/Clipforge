"""Offline training only. From ai-sidecar run PYTHONPATH=. python training/fit_moments.py.
The examples are authored editorial contrasts, never platform or customer ratings.
"""
import csv
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import numpy as np
from category_ranker import GUIDES, MODEL, Story, VERSION, features, margin

PATH=Path(__file__).with_name('moments.csv')

def story(text):
    return Story(**dict(zip(Story.model_fields,text.split(),strict=True)))

def train(path=PATH):
    with path.open(encoding='utf-8') as f:
        rows=list(csv.DictReader(f))
    fit,check=[],[]
    for row in rows:
        cat=row['category']
        if cat not in GUIDES or row['split'] not in ('train','test'):
            raise ValueError('Unexpected category or split')
        sample=(cat,row['reference'],story(row['preferred']),story(row['alternative']))
        (fit if row['split']=='train' else check).append(sample)
    train_ids={i for _,i,*_ in fit}
    test_ids={i for _,i,*_ in check}
    if not train_ids or not test_ids or train_ids & test_ids:
        raise ValueError('Separate reference sources required')
    names=sorted({k for cat,_,a,b in fit for tag in (a,b) for k in features(cat,tag)})
    def x(cat,tag):
        present=set(features(cat,tag))
        return np.array([float(k in present) for k in names])
    # Logistic loss for the difference between two alternatives, L2 regularized.
    # Reversing either presentation order produces the same gradient.
    diff=np.array([x(cat,a)-x(cat,b) for cat,_,a,b in fit])
    reg=1.
    weights=np.zeros(len(names))
    for _ in range(40):
        miss=1/(1+np.exp(diff@weights))
        gradient=reg*weights-diff.T@miss
        curvature=reg*np.eye(len(names))+(diff.T*(miss*(1-miss)))@diff
        step=np.linalg.solve(curvature,gradient)
        weights-=step
        if np.max(np.abs(step))<1e-9:break
    centers=defaultdict(list)
    for cat,_,a,b in fit:
        centers[cat].append((x(cat,a)+x(cat,b))@weights/2)
    data=dict(version=VERSION,weights={k:round(float(v),9) for k,v in zip(names,weights)},
              centers={k:round(float(np.mean(v)),9) for k,v in centers.items()},
              dataset_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
              train_sources=len(train_ids),test_sources=len(test_ids),train_pairs=len(fit),validation={})
    # Show the scan model the two highest-ranked distinct turning points
    # from preferred training examples. Held-out references stay unseen.
    data['examples']={}
    for cat in GUIDES:
        choices=sorted((a for c,_,a,_ in fit if c==cat),key=lambda a:-margin(data,cat,a))
        patterns={}
        for tag in choices:
            patterns.setdefault(tag.turn, [tag.opening,tag.turn,tag.ending])
        data['examples'][cat]=list(patterns.values())[:2]
        comparisons=[margin(data,c,a)>margin(data,c,b) for c,_,a,b in check if c==cat]
        hits=sum(comparisons)
        data['validation'][cat]=dict(pairs=len(comparisons),correct=hits,
            passed=len(comparisons)>=2 and hits>len(comparisons)/2)
    return data

if __name__=='__main__':
    data=train()
    if not all(v['passed'] for v in data['validation'].values()):
        raise SystemExit('Category comparison failed. Kept the prior file.')
    MODEL.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n',encoding='utf-8')
    print(data['validation'])
