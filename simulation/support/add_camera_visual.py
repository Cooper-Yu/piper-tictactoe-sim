from pathlib import Path
import xml.etree.ElementTree as ET
root=Path('/opt/piper-platform')
p=root/'simulation/generated/drawing_lab.sdf';tree=ET.parse(p);world=tree.getroot().find('world')
link=world.find("model[@name='rgb_camera']/link[@name='camera_link']")
assert link is not None
sensor_before=ET.tostring(link.find('sensor'))
pose_before=link.findtext('pose')
def visual(parent,name,pose,size,color):
    v=ET.SubElement(parent,'visual',name=name);ET.SubElement(v,'pose').text=pose
    g=ET.SubElement(v,'geometry');ET.SubElement(ET.SubElement(g,'box'),'size').text=size
    mat=ET.SubElement(v,'material')
    for tag in ['ambient','diffuse']:ET.SubElement(mat,tag).text=color
# Body is behind the sensor's +X optical axis. Geometry is illustrative only.
visual(link,'camera_housing','-.024 0 0 0 0 0','.045 .070 .028','.12 .14 .16 1')
visual(link,'camera_front_panel','-.0015 0 0 0 0 0','.002 .064 .023','.04 .05 .06 1')
visual(link,'lens_glass','-.0003 0 0 0 0 0','.0004 .014 .014','.10 .48 .65 1')
model=ET.SubElement(world,'model',name='original_camera_mount');ET.SubElement(model,'static').text='true'
stand=ET.SubElement(model,'link',name='stand')
scene=__import__('json').loads((root/'simulation/generated/scene.json').read_text());cx,cy,cz=scene['camera']['position']
back_y=cy+.075
visual(stand,'foot',f'{cx} {back_y} .007 0 0 0','.10 .07 .014','.16 .19 .21 1')
visual(stand,'post',f'{cx} {back_y} {cz/2} 0 0 0','.012 .012 '+str(cz),'.24 .28 .30 1')
visual(stand,'boom',f'{cx} {(back_y+cy)/2} {cz+.025} 0 0 0','.012 '+str(back_y-cy+.02)+' .012','.24 .28 .30 1')
assert ET.tostring(link.find('sensor'))==sensor_before
assert link.findtext('pose')==pose_before
ET.indent(tree);tree.write(p,encoding='unicode')
print('Added camera visual-only housing and support; sensor XML and pose unchanged.')
