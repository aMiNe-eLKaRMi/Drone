#!/usr/bin/env python3
"""Fit and cross-check the rigid 3-D map p_px4 = R p_navigation + t."""
import argparse
import csv
import json
import numpy as np
from pathlib import Path


def fit(rows):
    x=np.array([[float(r[k]) for k in ('nav_x','nav_y','nav_z')] for r in rows])
    y=np.array([[float(r[k]) for k in ('px4_x','px4_y','px4_z')] for r in rows])
    xm=x.mean(axis=0);ym=y.mean(axis=0)
    u,s,vt=np.linalg.svd((x-xm).T@(y-ym))
    fix=np.eye(3);fix[-1,-1]=np.linalg.det(vt.T@u.T)
    rot=vt.T@fix@u.T;trans=ym-rot@xm
    predicted=(rot@x.T).T+trans
    residual=np.linalg.norm(y-predicted,axis=1)
    identity_t=(y-x).mean(axis=0);identity_res=np.linalg.norm(y-(x+identity_t),axis=1)
    return dict(samples=len(rows),rotation=rot.tolist(),translation_m=trans.tolist(),
        singular_values=s.tolist(),rmse_m=float(np.sqrt(np.mean(residual**2))),max_m=float(residual.max()),
        identity_translation_m=identity_t.tolist(),identity_rmse_m=float(np.sqrt(np.mean(identity_res**2))),
        identity_max_m=float(identity_res.max()),residual_m=residual)


def main():
    p=argparse.ArgumentParser();p.add_argument('csv',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();rows=list(csv.DictReader(a.csv.open()));armed=[r for r in rows if r['armed']=='True']
    result=fit(armed);result.pop('residual_m')
    result['windows_10s']=[]
    if armed:
        t0=float(armed[0]['publication_s']);t1=float(armed[-1]['publication_s']);t=t0
        while t<t1:
            win=[r for r in armed if t<=float(r['publication_s'])<t+10]
            if len(win)>=20:
                z=fit(win);z.pop('residual_m');z['start_s']=t;z['end_s']=min(t+10,t1)
                result['windows_10s'].append(z)
            t+=10
    result['model']='proper rigid 3-D Procrustes fit; input positions acquisition-aligned per diagnostic pair'
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='windows_10s'},indent=2))

if __name__=='__main__':main()
