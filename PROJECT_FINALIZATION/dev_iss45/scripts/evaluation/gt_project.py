import bpy, json, math, random
from mathutils import Vector, Quaternion
base=r'C:\Users\elkarmi\AppData\Local\Temp\claude_eval'
P=json.load(open(base+r'\photos.json')); D=json.load(open(base+r'\defects_world.json'))
fx,fy,cx,cy,W,H=P['fx'],P['fy'],P['cx'],P['cy'],P['width'],P['height']
dg=bpy.context.evaluated_depsgraph_get(); scene=bpy.context.scene
random.seed(42)
inst=[]
for k,d in D['instances'].items():
    tris=[[Vector(v) for v in t] for t in d['tris']]
    cents=[(t[0]+t[1]+t[2])/3 if len(t)==3 else sum(t,Vector())/len(t) for t in tris]
    samples=cents if len(cents)<=48 else random.sample(cents,48)
    verts=[v for t in tris for v in t]
    c=sum(verts,Vector())/len(verts)
    r=max((v-c).length for v in verts)
    inst.append((int(k),samples,verts,c,r))
out=[]
for ph in P['photos']:
    cam=Vector(ph['cam_world']); x,y,z,w=ph['q']; R=Quaternion((w,x,y,z)).to_matrix(); Rt=R.transposed()
    def proj(p):
        q=Rt@(p-cam)
        if q.z<=0.05: return None
        return (fx*q.x/q.z+cx, fy*q.y/q.z+cy, q.z)
    gts=[]
    for iid,samples,verts,c,r in inst:
        if (c-cam).length>25: continue
        pc=proj(c)
        # quick frustum reject using bounding sphere
        if pc is None and (Rt@(c-cam)).z< -r: continue
        vis=0; inimg=0; vis_pts=[]
        for s in samples:
            pp=proj(s)
            if pp is None or not (0<=pp[0]<W and 0<=pp[1]<H): continue
            inimg+=1
            d=s-cam; dist=d.length
            hit,loc,nrm,idx,obj,mat=scene.ray_cast(dg,cam,d.normalized(),distance=dist+0.05)
            if hit and (loc-s).length<0.06: vis+=1; vis_pts.append(pp)
        if inimg==0: continue
        frac=vis/len(samples)
        pv=[proj(v) for v in verts]; pv=[p for p in pv if p]
        if not pv: continue
        x0=max(0,min(p[0] for p in pv)); x1=min(W-1,max(p[0] for p in pv)); y0=max(0,min(p[1] for p in pv)); y1=min(H-1,max(p[1] for p in pv))
        if x1-x0<6 or y1-y0<6: continue
        gts.append(dict(instance=iid,visible_fraction=round(frac,3),in_image=inimg,samples=len(samples),bbox=[round(x0,1),round(y0,1),round(x1,1),round(y1,1)],distance=round((c-cam).length,2)))
    out.append(dict(photo=ph['photo'],gt=gts))
json.dump(out,open(base+r'\gt_boxes.json','w'))
n=sum(1 for o in out for g in o['gt'] if g['visible_fraction']>=0.5)
print('GT photos',len(out),'boxes>=0.5',n,'ambiguous',sum(1 for o in out for g in o['gt'] if 0.15<=g['visible_fraction']<0.5))
