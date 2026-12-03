"""Install the independently built static obstacles into MoveIt's collision scene."""
import json
import math
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import rclpy
from moveit_msgs.msg import CollisionObject, PlanningSceneComponents, AllowedCollisionEntry
from moveit_msgs.srv import ApplyPlanningScene, GetPlanningScene
from shape_msgs.msg import SolidPrimitive
from geometry_msgs.msg import Pose

root=Path(__file__).resolve().parents[1]
world=ET.parse(root/'simulation/generated/drawing_lab.sdf').getroot().find('world')
rclpy.init()
node=rclpy.create_node('original_scene_obstacles')
apply=node.create_client(ApplyPlanningScene,'/apply_planning_scene')
if not apply.wait_for_service(timeout_sec=30):
    raise RuntimeError('MoveIt planning scene service unavailable')
request=ApplyPlanningScene.Request()
request.scene.is_diff=True
get_scene=node.create_client(GetPlanningScene,'/get_planning_scene')
assert get_scene.wait_for_service(timeout_sec=10)
get_request=GetPlanningScene.Request()
get_request.components.components=PlanningSceneComponents.ALLOWED_COLLISION_MATRIX
future=get_scene.call_async(get_request)
rclpy.spin_until_future_complete(node,future,timeout_sec=10)
matrix=future.result().scene.allowed_collision_matrix
# Permit only intentional nib contact with the LCD surface and Reset button.
# The holder, shaft, robot links, bezel and support retain collision checking.
for name in ['pen_tip','original_tablet_writing_surface','original_tablet_reset_button']:
    if name not in matrix.entry_names:
        for entry in matrix.entry_values:
            entry.enabled.append(False)
        matrix.entry_names.append(name)
        matrix.entry_values.append(AllowedCollisionEntry(enabled=[False]*len(matrix.entry_names)))
for other in ['original_tablet_writing_surface','original_tablet_reset_button']:
    i,j=matrix.entry_names.index('pen_tip'),matrix.entry_names.index(other)
    matrix.entry_values[i].enabled[j]=True
    matrix.entry_values[j].enabled[i]=True
request.scene.allowed_collision_matrix=matrix
for model_name in ['original_table','original_tablet']:
    model=world.find(f"model[@name='{model_name}']")
    for link in model.findall('link'):
        collision=link.find('collision')
        if collision is None:
            continue
        xyzrpy=list(map(float,link.findtext('pose','0 0 0 0 0 0').split()))
        geometry=collision.find('geometry')
        box=geometry.find('box')
        cylinder=geometry.find('cylinder')
        primitive=SolidPrimitive()
        if box is not None:
            primitive.type=SolidPrimitive.BOX
            primitive.dimensions=list(map(float,box.findtext('size').split()))
        elif cylinder is not None:
            primitive.type=SolidPrimitive.CYLINDER
            primitive.dimensions=[float(cylinder.findtext('length')),float(cylinder.findtext('radius'))]
        else:
            continue
        pose=Pose()
        pose.position.x,pose.position.y,pose.position.z=xyzrpy[:3]
        pose.orientation.w=1.
        item=CollisionObject()
        item.header.frame_id='base_link'
        item.id=model_name+'_'+link.get('name')
        item.primitives=[primitive]
        item.primitive_poses=[pose]
        item.operation=CollisionObject.ADD
        request.scene.world.collision_objects.append(item)
future=apply.call_async(request)
rclpy.spin_until_future_complete(node,future,timeout_sec=20)
if not future.done() or not future.result().success:
    raise RuntimeError('Planning scene update failed')
print(json.dumps({'collision_objects':[o.id for o in request.scene.world.collision_objects],
                  'applied':True}),flush=True)
node.destroy_node()
rclpy.shutdown()
