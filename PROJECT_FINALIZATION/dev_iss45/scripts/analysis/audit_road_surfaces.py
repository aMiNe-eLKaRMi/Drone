#!/usr/bin/env python3
"""Compare source/prepared road heights and front faces to the loaded run SDF."""
import argparse
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'navigation'))
from safety.obstacles import glb_boxes
from probe_glb_support import probe


def inspect(path,pose):
    boxes=glb_boxes(path,pose)
    terrain=next(b for b in boxes if b.name=='Terrain')
    names=['Rue_courbe_0','Rue_courbe_1','Rue_courbe_2','Voie_transversale','Voie_transversale.001']
    result=[]
    for name in names:
        box=next(b for b in boxes if b.name==name)
        xy=tuple((a+b)/2 for a,b in zip(box.low[:2],box.high[:2]))
        hits=probe(path,pose,*xy)
        surface=max((h for h in hits if h['node']==name),key=lambda h:h['z'])
        ground=max(h['z'] for h in hits if h['node']=='Terrain')
        result.append(dict(node=name,sample_xy=xy,surface_z=surface['z'],terrain_z=ground,
                           height_above_terrain=surface['z']-ground,normal_z_sign=surface['normal_z_sign']))
    return dict(terrain_bounds=dict(min=terrain.low,max=terrain.high),roads=result)


def diagram(path,before,after):
    a=before['roads'][0];b=after['roads'][0]
    road_y=170;ground_y=road_y+102  # 17 mm exaggerated to make the section legible.
    parts=['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="410" viewBox="0 0 960 410">',
           '<rect width="960" height="410" fill="#fafafa"/>',
           '<text x="30" y="32" font-family="sans-serif" font-size="21">Routes Saada : coupe du GLB, hauteurs identiques</text>',
           '<text x="30" y="58" font-family="sans-serif" font-size="13">Diagnostic geometrique ; echelle verticale exageree. Ceci n\'est pas une capture Gazebo.</text>']
    for offset,label,row in [(35,'Source / ancien cache',a),(505,'Cache v4 corrige',b)]:
        parts.extend([f'<text x="{offset}" y="106" font-family="sans-serif" font-size="18">{label}</text>',
            f'<rect x="{offset}" y="{ground_y}" width="410" height="83" fill="#a48c6e"/>',
            f'<line x1="{offset}" y1="{road_y}" x2="{offset+410}" y2="{road_y}" stroke="#3c444b" stroke-width="5"/>',
            f'<text x="{offset}" y="{road_y-20}" font-family="sans-serif" font-size="14">Route : z={row["surface_z"]:.3f} m</text>',
            f'<text x="{offset+12}" y="{ground_y+32}" font-family="sans-serif" font-size="14">Terrain : z={row["terrain_z"]:.3f} m</text>'])
        end=road_y-42 if row['normal_z_sign']>0 else road_y+42
        sign=-1 if row['normal_z_sign']>0 else 1
        x=offset+300
        parts.extend([f'<line x1="{x}" y1="{road_y}" x2="{x}" y2="{end}" stroke="#1565c0" stroke-width="3"/>',
            f'<path d="M {x-7} {end-sign*10} L {x} {end} L {x+7} {end-sign*10}" fill="none" stroke="#1565c0" stroke-width="3"/>',
            f'<text x="{offset+20}" y="236" font-family="sans-serif" font-size="14">17 mm au-dessus du terrain</text>'])
    parts.append('<text x="30" y="390" font-family="sans-serif" font-size="14">Positions et textures conservees ; seule l\'orientation des trois plans horizontaux change.</text></svg>')
    path.write_text('\n'.join(parts))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('run',type=Path);p.add_argument('--prepared',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();tree=ET.parse(a.run/'world.sdf')
    model=tree.find(".//model[@name='custom_houses_map']")
    pose=list(map(float,model.findtext('pose').split()))
    root=Path(__file__).resolve().parents[2]
    source=root/'gazebo_simulation/worlds/environments/residence_saada.glb'
    result=dict(run=a.run.name,loaded_visual_uri=model.findtext('.//visual/geometry/mesh/uri'),map_pose=pose,
                ground_plane_visual_count=len(tree.findall(".//model[@name='ground_plane']//visual")),
                source=inspect(source,pose),prepared=inspect(a.prepared,pose))
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    diagram(a.output.with_suffix('.svg'),result['source'],result['prepared'])
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
