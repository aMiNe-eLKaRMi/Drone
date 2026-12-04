import bpy
for name in ('Facade_preview_B000_0','Details_preview_B000','Doublage_preview_B000_0'):
    o=bpy.data.objects[name]; m=o.data
    print('OBJ',name,'faces',len(m.polygons),'attrs',[(a.name,a.domain,a.data_type) for a in m.attributes],'mats',[s.material.name if s.material else None for s in o.material_slots][:12],'props',list(o.keys()))
mats=[mt.name for mt in bpy.data.materials]; print('MATS',len(mats),mats[:60])
