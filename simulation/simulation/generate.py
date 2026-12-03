"""Build an original Fortress scene using only separately fetched MIT Piper geometry."""
import json
import math
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from kinematics import Arm, ROOT, URDF
from model_geometry import taper_stl


def node(parent, tag, text=None, **attributes):
    child = ET.SubElement(parent, tag, attributes)
    if text is not None:
        child.text = str(text)
    return child


def box(parent, name, pose, size, color, collision=True):
    link = node(parent, 'link', name=name)
    node(link, 'pose', pose)
    visual = node(link, 'visual', name='surface')
    node(node(node(visual, 'geometry'), 'box'), 'size', size)
    material = node(visual, 'material')
    node(material, 'ambient', color)
    node(material, 'diffuse', color)
    if collision:
        shape = node(link, 'collision', name='solid')
        node(node(node(shape, 'geometry'), 'box'), 'size', size)
    return link


def plugin(parent, filename, name):
    return node(parent, 'plugin', filename=filename, name=name)


def main():
    out = ROOT / 'simulation/generated'
    out.mkdir(exist_ok=True)
    arm = Arm()
    config = json.loads((ROOT / 'config/scene.json').read_text())
    board = dict(config['board'])
    board['tip_offset'] = config['tool']['tip_offset_m']
    x, y, z = board['center_x'], board['center_y'], board['surface_z']
    body_y, body_z = y-board['screen_offset_y'], z-board['screen_offset_z']
    reset = [x, body_y+board['reset_offset_y'], body_z+board['reset_offset_z']]
    board['reset_xyz'] = reset
    # A separate independently generated scene, not a copy of the course world.
    robot = ET.parse(URDF).getroot()
    robot.set('name', 'piper')
    for name,upper in config['robot'].get('joint_upper_limits', {}).items():
        robot.find(f"joint[@name='{name}']/limit").set('upper',str(upper))
    for mesh in robot.findall('.//mesh'):
        original = mesh.get('filename')
        mesh.set('filename', original.replace('package://piper_description/',
                 'file://'+str(ROOT / 'vendor/piper_ros/src/piper_description')+'/'))
    for link in robot.findall('link'):
        gazebo = node(robot, 'gazebo', reference=link.get('name'))
        node(gazebo, 'gravity', 'false')
    raw_urdf = out / 'piper.urdf'
    ET.ElementTree(robot).write(raw_urdf, encoding='unicode')
    converted = subprocess.check_output(['ign', 'sdf', '-p', str(raw_urdf)], text=True)
    sdf = ET.fromstring(converted)
    model = sdf.find('model')
    base_joint = node(model, 'joint', name='base_anchor', type='fixed')
    node(base_joint, 'parent', 'world')
    node(base_joint, 'child', 'base_link')
    tip_parent = model.find("link[@name='link6']")
    for section in config['tool']['sections']:
        name = section['name']
        mesh_file = out / (name+'.stl')
        taper_stl(section, mesh_file)
        visual = node(tip_parent, 'visual', name=name)
        mesh = node(node(visual, 'geometry'), 'mesh')
        node(mesh, 'uri', 'file://'+str(mesh_file))
        mat = node(visual, 'material')
        node(mat, 'ambient', section['rgba'])
        node(mat, 'diffuse', section['rgba'])
        collision = node(tip_parent, 'collision', name=name)
        mid = (section['z0']+section['z1'])/2
        node(collision, 'pose', f'0 0 {mid} 0 0 0')
        box_shape = node(node(collision, 'geometry'), 'box')
        node(box_shape, 'size', f"{2*max(section['a0'],section['a1'])} "
             f"{2*max(section['b0'],section['b1'])} {section['z1']-section['z0']}")
        if name == 'pen_nib':
            # Ideal position-servo contact: unmeasured Coulomb friction must not
            # lock the pen laterally. Keep normal collision and geometric ink.
            friction = node(node(node(collision, 'surface'), 'friction'), 'ode')
            node(friction, 'mu', config['tool']['nib_friction'])
            node(friction, 'mu2', config['tool']['nib_friction'])
        planning_link=robot.find("link[@name='link6']")
        urdf_visual=node(planning_link,'visual',name=name)
        node(node(urdf_visual,'geometry'),'mesh',filename='file://'+str(mesh_file))
        urdf_material=node(urdf_visual,'material',name=name)
        node(urdf_material,'color',rgba=section['rgba'])
        if name!='pen_nib':
            urdf_collision=node(planning_link,'collision',name=name)
            node(urdf_collision,'origin',xyz=f'0 0 {mid}',rpy='0 0 0')
            node(node(urdf_collision,'geometry'),'box',size=f"{2*max(section['a0'],section['a1'])} "
                 f"{2*max(section['b0'],section['b1'])} {section['z1']-section['z0']}")
    tip_link=node(robot,'link',name='pen_tip')
    tip_collision=node(tip_link,'collision',name='nib_contact')
    node(tip_collision,'origin',xyz=f"0 0 {-board['tip_offset']}",rpy='0 0 0')
    node(node(tip_collision,'geometry'),'mesh',filename='file://'+str(out/'pen_nib.stl'))
    tip_joint=node(robot,'joint',name='pen_tip_fixed',type='fixed')
    node(tip_joint,'parent',link='link6')
    node(tip_joint,'child',link='pen_tip')
    node(tip_joint,'origin',xyz=f"0 0 {board['tip_offset']}",rpy='0 0 0')
    ET.ElementTree(robot).write(out/'piper-tool.urdf',encoding='unicode')
    clear = arm.ik([x, y, board['hover_link6_z']])
    initial = config['robot']['startup_joint_positions']
    controller = plugin(model, 'libPiperDrawing.so', 'piper_sim::Drawing')
    node(controller, 'initial_joints', ' '.join(map(str, initial)))
    node(controller, 'board_x', board['center_x'])
    node(controller, 'board_y', board['center_y'])
    node(controller, 'board_z', board['surface_z'])
    node(controller, 'tip_offset', board['tip_offset'])
    node(controller, 'board_width', board['width'])
    node(controller, 'board_height', board['height'])
    node(controller, 'reset_xyz', ' '.join(map(str, reset)))
    node(controller, 'reset_radius', board['reset_radius'])
    joints = plugin(model, 'ignition-gazebo-joint-state-publisher-system',
                    'ignition::gazebo::systems::JointStatePublisher')
    node(joints, 'topic', '/piper_sim/joint_states')
    for number in range(1,7):
        node(joints,'joint_name',f'joint{number}')
    world_sdf = ET.Element('sdf', version='1.8')
    world = node(world_sdf, 'world', name='drawing_lab')
    physics = node(world, 'physics', name='fixed_step', type='ignored')
    node(physics, 'max_step_size', .001)
    node(physics, 'real_time_factor', 1)
    plugin(world, 'ignition-gazebo-physics-system', 'ignition::gazebo::systems::Physics')
    plugin(world, 'ignition-gazebo-user-commands-system', 'ignition::gazebo::systems::UserCommands')
    plugin(world, 'ignition-gazebo-scene-broadcaster-system', 'ignition::gazebo::systems::SceneBroadcaster')
    sensor_system = plugin(world, 'ignition-gazebo-sensors-system', 'ignition::gazebo::systems::Sensors')
    node(sensor_system, 'render_engine', 'ogre2')
    scene = node(world, 'scene')
    node(scene, 'ambient', '.65 .65 .65 1')
    node(scene, 'background', '.22 .27 .32 1')
    node(scene, 'shadows', 'false')
    light = node(world, 'light', name='sun', type='directional')
    node(light, 'pose', '0 0 3 0 0 0')
    node(light, 'diffuse', '.8 .8 .8 1')
    node(light, 'direction', '-.2 .1 -1')
    table = node(world, 'model', name='original_table')
    node(table, 'static', 'true')
    box(table, 'tabletop', '.23 0 -.025 0 0 0', '1.1 .75 .05', '.22 .28 .30 1')
    tablet = node(world, 'model', name='original_tablet')
    node(tablet, 'static', 'true')
    # Independently constructed bezel bars/back/screen; no course COLLADA or STL.
    box(tablet, 'back', f'{x} {body_y} {body_z+.0015} 0 0 0', '.174 .241 .003', '.10 .45 .60 1')
    for name, bx, by, sx, sy in [
            ('left_bezel',x-.082,body_y,.010,.241),
            ('right_bezel',x+.082,body_y,.010,.241),
            ('top_bezel',x,body_y+.1155,.154,.010),
            ('button_bezel',x,body_y-.1065,.154,.028)]:
        box(tablet, name, f'{bx} {by} {body_z+.005} 0 0 0',
            f'{sx} {sy} .010', '.10 .53 .68 1')
    box(tablet, 'writing_surface', f'{x} {y} {z-.001} 0 0 0', '.154 .203 .002', '.04 .09 .10 1')
    box(tablet, 'support', f'{x} {body_y} {(body_z)/2} 0 0 0',
        f'.16 .22 {body_z}', '.24 .27 .28 1')
    button = node(tablet, 'link', name='reset_button')
    node(button, 'pose', f'{reset[0]} {reset[1]} {reset[2]} 0 0 0')
    for kind in ['visual', 'collision']:
        element = node(button, kind, name='reset')
        shape = node(node(element, 'geometry'), 'cylinder')
        node(shape, 'radius', board['reset_radius'])
        node(shape, 'length', .001)
        if kind == 'visual':
            material = node(element, 'material')
            node(material, 'ambient', '.82 .86 .87 1')
            node(material, 'diffuse', '.82 .86 .87 1')
    camera_model = node(world, 'model', name='rgb_camera')
    node(camera_model, 'static', 'true')
    camera_link = node(camera_model, 'link', name='camera_link')
    # Camera looks down along its local +X; there is intentionally no ROS TF to base.
    camera_config = dict(config['camera'])
    camera_config['position'] = [anchor+offset for anchor,offset in zip(
        [x,body_y,body_z],camera_config['offset_from_board_anchor'])]
    node(camera_link, 'pose', ' '.join(map(str,camera_config['position']+camera_config['rpy'])))
    sensor = node(camera_link, 'sensor', name='rgb', type='camera')
    node(sensor, 'topic', '/piper_sim/camera/image')
    node(sensor, 'always_on', 'true')
    node(sensor, 'update_rate', camera_config['fps'])
    camera = node(sensor, 'camera')
    node(camera, 'horizontal_fov', camera_config['horizontal_fov'])
    image = node(camera, 'image')
    node(image, 'width', camera_config['width'])
    node(image, 'height', camera_config['height'])
    node(image, 'format', 'R8G8B8')
    clip = node(camera, 'clip')
    node(clip, 'near', .01)
    node(clip, 'far', 3)
    overview = node(world, 'model', name='debug_overview_camera')
    node(overview, 'static', 'true')
    view_link = node(overview, 'link', name='view_link')
    direction = [-.65, .8, -.47]
    pitch = math.atan2(-direction[2], math.hypot(*direction[:2]))
    yaw = math.atan2(direction[1], direction[0])
    node(view_link, 'pose', f'.8 -.8 .65 0 {pitch} {yaw}')
    import copy
    overview_sensor = copy.deepcopy(sensor)
    overview_sensor.set('name', 'overview')
    overview_sensor.find('topic').text = '/piper_sim/debug/overview'
    overview_sensor.find('camera/horizontal_fov').text = '.85'
    view_link.append(overview_sensor)
    world.append(model)
    ET.indent(world_sdf)
    ET.ElementTree(world_sdf).write(out / 'drawing_lab.sdf', encoding='unicode')
    (out / 'scene.json').write_text(json.dumps(dict(board=board, tool=config['tool'],
        camera=camera_config, initial_joints=initial, clear_joints=clear.tolist()), indent=2))
    print(json.dumps({'world': str(out / 'drawing_lab.sdf'), 'initial_joints': initial}))


if __name__ == '__main__':
    main()
