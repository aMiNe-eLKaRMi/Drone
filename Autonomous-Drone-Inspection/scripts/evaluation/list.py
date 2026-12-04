import bpy, collections
c=collections.Counter()
ex={}
for o in bpy.data.objects:
    k=o.name.split('_')[0].split('.')[0]; c[(k,o.type)]+=1; ex.setdefault((k,o.type),o.name)
print('OBJ', c.most_common(40)); print('EX', list(ex.items())[:40])
print('COLL', [col.name for col in bpy.data.collections][:40])
o=[o for o in bpy.data.objects if 'def' in o.name.lower() or 'anom' in o.name.lower()][:5]; print('ANOM', [(x.name,x.type,list(x.keys())) for x in o])
