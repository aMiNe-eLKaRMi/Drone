import bpy, json, collections
out={'instances':{}, 'markers':{}}
dg=bpy.context.evaluated_depsgraph_get()
for o in bpy.data.objects:
    if o.type=='EMPTY' and o.name.startswith('SAADA-PREVIEW-42-B'):
        out['markers'][o.name.split(' |')[0]]=list(o.matrix_world.translation)
    if o.type!='MESH' or 'defect_instance' not in o.data.attributes: continue
    m=o.data; att=m.attributes['defect_instance'].data; mw=o.matrix_world
    for poly in m.polygons:
        inst=att[poly.index].value
        if inst<=0: continue
        d=out['instances'].setdefault(str(inst),{'tris':[],'objects':set(),'materials':collections.Counter()})
        verts=[list(mw @ m.vertices[v].co) for v in poly.vertices]
        d['tris'].append(verts); d['objects'].add(o.name)
        mat=o.material_slots[poly.material_index].material
        d['materials'][mat.name if mat else None]+=1
for k,d in out['instances'].items():
    d['objects']=sorted(d['objects']); d['materials']=dict(d['materials'])
json.dump(out, open(r'C:\Users\elkarmi\AppData\Local\Temp\claude_eval\defects_world.json','w'))
print('EXPORT', len(out['instances']), 'instances', len(out['markers']), 'markers')
