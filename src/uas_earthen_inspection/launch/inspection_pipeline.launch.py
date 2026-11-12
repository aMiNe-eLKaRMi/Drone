import os
from datetime import datetime
from launch.substitutions import PathJoinSubstitution
from launch_ros.parameter_descriptions import ParameterValue
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def environment_profile(context):
    path = LaunchConfiguration('navigation_config').perform(context)
    if not path:
        return {}
    import yaml
    with open(path) as stream:
        return yaml.safe_load(stream)

def generate_launch_description():
    pkg_dir = get_package_share_directory('uas_earthen_inspection')
    default_config = os.path.join(pkg_dir, 'config', 'inspection_params.yaml')

    # Launch arguments for 3x2 Matrix Evaluation
    detector_backend_arg = DeclareLaunchArgument(
        'detector_backend',
        default_value='rag_vlm',
        description='Detector backend model: raw_vlm | rag_vlm | yolo'
    )

    flight_strategy_arg = DeclareLaunchArgument(
        'flight_strategy',
        default_value='revisit',
        description='Flight execution strategy: single_pass | revisit'
    )

    config_file_arg = DeclareLaunchArgument(
        'config_file',
        default_value=default_config,
        description='Path to ROS2 YAML parameters configuration file'
    )

    detector_backend = LaunchConfiguration('detector_backend')
    flight_strategy = LaunchConfiguration('flight_strategy')
    config_file = LaunchConfiguration('config_file')

    managed = ParameterValue(LaunchConfiguration('explicit_capture_control'), value_type=bool)
    run_dir = LaunchConfiguration('run_dir')

    # 1. Waypoint Reached Trigger Adaptor Node
    waypoint_reached_node = Node(
        package='uas_earthen_inspection',
        executable='waypoint_reached_node.py',
        name='waypoint_reached_node',
        output='screen',
        parameters=[config_file, {'use_sim_time': True, 'explicit_capture_control': managed}]
    )

    # Use the same facade clearance in capture, inference and navigation.
    def make_perception(context):
        cfg = environment_profile(context)
        clearance = float(cfg.get('navigation', {}).get('min_wall_distance', 2.5))
        truth = cfg.get('navigation',{}).get('ground_truth_navigation',False)
        telemetry = dict(vehicle_pose_topic='/navigation/vehicle_pose' if truth else '/uas1/local_position/pose',
                         vehicle_velocity_topic='/navigation/vehicle_velocity' if truth else '/uas1/local_position/velocity_local')
        return [Node(
        package='uas_earthen_inspection',
        executable='per_waypoint_capture_node.py',
        name='per_waypoint_capture_node',
        output='screen',
        parameters=[config_file, {**telemetry, 'use_sim_time': True, 'min_wall_distance': clearance,
            'explicit_capture_control': managed, 'output_dir': PathJoinSubstitution([run_dir, 'inspection_frames'])}]
    ), Node(

        package='uas_earthen_inspection',
        executable='detection_node.py',
        name='detection_node',
        output='screen',
        parameters=[
            config_file,
            {**telemetry, 'detector_backend': detector_backend, 'use_sim_time': True, 'min_wall_distance': clearance,
             'yolo_confidence': float(cfg.get('yolo',{}).get('confidence_threshold',.5)),
             'yolo_iou': float(cfg.get('yolo',{}).get('iou_threshold',.45)),
             'yolo_image_size': int(cfg.get('rendering',{}).get('camera',{}).get('yolo_image_size',640)),
             'detections_topic': LaunchConfiguration('detector_output_topic')}
        ]
    )]

    navigation_config_arg = DeclareLaunchArgument('navigation_config', default_value='')

    # 4. Revisit Waypoint Generator Node
    def make_revisit(context):
        path = LaunchConfiguration('navigation_config').perform(context)
        extras = {}
        if path:
            cfg = environment_profile(context)
            g, n = cfg['geofence'], cfg['navigation']
            extras = {
                'min_revisit_altitude': float(g['min_z'] + g['safety_margin']),
                'max_revisit_altitude': float(g['max_z'] - g['safety_margin']),
                'max_revisit_coordinate': float(max(abs(g[k]) for k in ('min_x', 'max_x', 'min_y', 'max_y'))),
                'd_min': float(n['obstacle_clearance']),
                'd_base': float(n['inspection_distance']),
                'min_wall_distance': max(float(n.get('min_wall_distance', 2.5)),
                    float(cfg.get('revisit', {}).get('min_distance', 2.5))),
                'duplicate_radius': float(cfg.get('anomaly_tracking', {}).get('duplicate_radius', .75)),
                'max_confirmation_attempts': int(cfg.get('revisit', {}).get('max_attempts', 3)),
                'revisit_target_distance': float(cfg.get('revisit', {}).get('target_distance', 2.5)),
                'revisit_max_distance': float(cfg.get('revisit',{}).get('max_distance',3.0)),
                'confidence_threshold': float(cfg.get('yolo',{}).get('confidence_threshold',.5)),
            }
        return [Node(
            package='uas_earthen_inspection', executable='revisit_waypoint_generator.py',
            name='revisit_waypoint_generator', output='screen',
            parameters=[config_file, {'flight_strategy': flight_strategy, 'use_sim_time': True,
                'explicit_capture_control': managed, 'navigation_config': LaunchConfiguration('navigation_config'),
                'anomaly_output_dir': PathJoinSubstitution([run_dir, 'anomalies'])}, extras]
        )]

    return LaunchDescription([
        DeclareLaunchArgument('explicit_capture_control', default_value='true'),
        DeclareLaunchArgument('detector_output_topic', default_value='/inspection/detections'),
        DeclareLaunchArgument('run_dir', default_value='/home/uas/rosbags/inspection_'+datetime.now().strftime('%Y%m%d_%H%M%S')),
        detector_backend_arg,
        flight_strategy_arg,
        config_file_arg,
        waypoint_reached_node,
        navigation_config_arg,
        OpaqueFunction(function=make_perception),
        OpaqueFunction(function=make_revisit)
    ])
