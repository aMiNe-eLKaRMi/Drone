import os
import tempfile
from launch import LaunchDescription
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch.actions import DeclareLaunchArgument, OpaqueFunction
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    nav_dir = "/home/uas/scripts/navigation"
    params_path = os.path.join(nav_dir, "rtabmap_params.yaml")

    # ------------------------------------------------------------------
    # Launch arguments
    # ------------------------------------------------------------------
    launch_args = [
        DeclareLaunchArgument(
            'enable_coverage_planner',
            default_value='true',
            description='Launch the boustrophedon coverage path planner node'
        ),
        DeclareLaunchArgument(
            'enable_slam',
            default_value='true',
            description='Launch RTAB-Map SLAM and OctoMap nodes'
        ),
        # has_depth: false = gz_x500_mono_cam (RGB only, no /camera/depth topic)
        #            true  = gz_x500_depth   (RGB+Depth, /points projected from depth image)
        # Default is false to match the validated default model.
        DeclareLaunchArgument(
            'has_depth',
            default_value='false',
            description='Whether the drone model has a depth camera (gz_x500_depth=true, mono_cam=false)'
        ),
        DeclareLaunchArgument(
            'require_preflight',
            default_value='true',
            description='Do not arm until communication_preflight publishes readiness'
        ),
        DeclareLaunchArgument(
            'diagnostic_no_arm', default_value='false',
            description='Ground diagnostic only: require preflight, then report ready without arming'
        ),
        DeclareLaunchArgument(
            'visual_odometry', default_value='false',
            description='Phase 3 experimental profile: RTAB-Map rgbd_odometry fused by PX4 EKF2 as external vision'
        ),
        DeclareLaunchArgument('vo_stats_path', default_value=''),
        DeclareLaunchArgument('explicit_capture_control', default_value='false'),
        DeclareLaunchArgument('environment_config', default_value=''),
        DeclareLaunchArgument('environment_glb', default_value=''),
        DeclareLaunchArgument('land_on_completion', default_value='false'),
        DeclareLaunchArgument('max_flight_z_m', default_value='2.5'),
        DeclareLaunchArgument('takeoff_x', default_value='0.0'),
        DeclareLaunchArgument('takeoff_y', default_value='2.25'),
        DeclareLaunchArgument('takeoff_z', default_value='2.0'),
        DeclareLaunchArgument('facade_x_min', default_value='-4.5'),
        DeclareLaunchArgument('facade_x_max', default_value='4.5'),
        DeclareLaunchArgument('alt_min', default_value='1.0'),
        DeclareLaunchArgument('alt_max', default_value='3.5'),
        DeclareLaunchArgument('standoff_d', default_value='2.5'),
        DeclareLaunchArgument('wall_y', default_value='5.0'),
        DeclareLaunchArgument(
            'queue_planned_paths', default_value='true',
            description='Queue A* paths during coverage; false replaces paths for dynamic maze replanning'
        ),
    ]

    # ------------------------------------------------------------------
    # Static nodes (always launched)
    # ------------------------------------------------------------------
    static_nodes = [
        Node(
            executable='python3', arguments=[os.path.join(nav_dir, 'tf_bridge_node.py')],
            name='tf_bridge', output='screen',
            parameters=[{
                'use_sim_time': True,
                'environment_config': LaunchConfiguration('environment_config'),
                'camera_frame': 'depth_camera',
                'sensor_frame': 'x500_depth_0/rgbd_camera_link/rgbd_camera',
            }]
        ),
        Node(
            executable='python3', arguments=[os.path.join(nav_dir, 'planner_3d.py')],
            name='planner_3d', output='screen',
            parameters=[{'environment_config': LaunchConfiguration('environment_config'), 'environment_glb': LaunchConfiguration('environment_glb'), 'explicit_capture_control': ParameterValue(LaunchConfiguration('explicit_capture_control'), value_type=bool), 'use_sim_time': True, 'max_flight_z_m': ParameterValue(LaunchConfiguration('max_flight_z_m'), value_type=float)}]
        ),
        Node(
            executable='python3', arguments=[os.path.join(nav_dir, 'path_follower.py')],
            name='path_follower', output='screen',
            parameters=[{
                'use_sim_time': True,
                'environment_config': LaunchConfiguration('environment_config'),
                'environment_glb': LaunchConfiguration('environment_glb'),
                'require_preflight': LaunchConfiguration('require_preflight'),
                'diagnostic_no_arm': ParameterValue(LaunchConfiguration('diagnostic_no_arm'), value_type=bool),
                'explicit_capture_control': ParameterValue(LaunchConfiguration('explicit_capture_control'), value_type=bool),
                **{name: ParameterValue(LaunchConfiguration(name), value_type=float)
                   for name in ('takeoff_x', 'takeoff_y', 'takeoff_z')},
                'queue_planned_paths': LaunchConfiguration('queue_planned_paths'),
                'land_on_completion': ParameterValue(LaunchConfiguration('land_on_completion'), value_type=bool),
            }]
        ),
    ]

    # ------------------------------------------------------------------
    # Coverage planner node (Phase 1 - boustrophedon lawnmower)
    # ------------------------------------------------------------------
    coverage_planner_node = Node(
        executable='python3',
        arguments=[os.path.join(nav_dir, 'coverage_planner.py')],
        name='coverage_planner',
        output='screen',
        parameters=[{
            'use_sim_time': True,
            'environment_config': LaunchConfiguration('environment_config'),
            # Facade geometry matches earthen_heritage_wall.sdf:
            #   wall pose (0, 5, 2), size 10 x 0.5 x 4
            **{name: ParameterValue(LaunchConfiguration(name), value_type=float)
               for name in ('facade_x_min', 'facade_x_max', 'alt_min',
                            'alt_max', 'standoff_d', 'wall_y')},
            'overlap_ratio':   0.3,
        }]
    )

    def compose_launch(context, *args, **kwargs):
        nodes = list(static_nodes)

        if LaunchConfiguration('enable_coverage_planner').perform(context) == 'true':
            nodes.append(coverage_planner_node)

        depth_available = LaunchConfiguration('has_depth').perform(context) == 'true'

        if depth_available:
            # ---- Obstacle mapping (independent of SLAM) ----------------
            # Convert the existing camera depth image to a sparse PointCloud2
            # before sanitization; bridging the 22 MiB packed cloud drops data
            # under the full ROS graph. Acquisition freshness remains checked.
            nodes.append(Node(
                executable='python3',
                arguments=[os.path.join(nav_dir, 'depth_image_to_points.py')],
                name='depth_image_to_points', output='screen',
                parameters=[{'use_sim_time': True}]
            ))
            nodes.append(Node(
                executable='python3',
                arguments=[os.path.join(nav_dir, 'depth_cloud_sanitizer.py')],
                name='depth_cloud_sanitizer', output='screen',
                parameters=[{'use_sim_time': True, 'output_frame_id': ''}]
            ))
            nodes.append(Node(
                package='octomap_server',
                executable='octomap_server_node',
                name='octomap_server',
                output='screen',
                parameters=[{'use_sim_time': True, 'resolution': 0.2, 'frame_id': 'odom'}],
                remappings=[('cloud_in', '/points_clean')]
            ))

        if depth_available and LaunchConfiguration('visual_odometry').perform(context) == 'true':
            # ---- Visual odometry -> EKF2 (experimental profile 3) ----------
            # Camera images only (no ground truth, no MAVROS pose as input);
            # vo_bridge sends the gated body velocity to PX4 (MAVLink ODOMETRY).
            nodes.append(Node(
                package='rtabmap_odom', executable='rgbd_odometry', name='rgbd_odometry', output='screen',
                parameters=[{'use_sim_time': True, 'frame_id': 'base_link', 'odom_frame_id': 'vo_odom',
                             'publish_tf': False, 'approx_sync': True, 'approx_sync_max_interval': 0.05,
                             # The camera bridge writes reliably: a best-effort reader lost
                             # most large images (1.5 Hz instead of 4 Hz).
                             'qos': 1, 'qos_camera_info': 1,
                             'topic_queue_size': 10, 'sync_queue_size': 10, 'wait_for_transform': 0.2,
                             'Odom/Strategy': '0', 'Odom/ResetCountdown': '1', 'Vis/MinInliers': '15',
                             'Reg/Force3DoF': 'false'}],
                remappings=[('rgb/image', '/camera/color/image_raw'), ('depth/image', '/camera/depth/image_raw'),
                            ('rgb/camera_info', '/camera/color/camera_info'), ('odom', '/vo/odom')],
            ))
            nodes.append(Node(
                executable='python3', arguments=[os.path.join(nav_dir, 'vo_bridge.py')],
                name='vo_bridge', output='screen',
                parameters=[{'use_sim_time': True,
                             'stats_path': LaunchConfiguration('vo_stats_path').perform(context)}],
            ))

        nodes.append(Node(
            executable='python3',
            arguments=[os.path.join(nav_dir, 'communication_preflight.py')],
            name='communication_preflight', output='screen',
            parameters=[{
                'use_sim_time': True,
                'require_depth': depth_available,
            }]
        ))

        if LaunchConfiguration('enable_slam').perform(context) == 'true':
            if depth_available:
                # ---- RGBD mode (gz_x500_depth) ----------------------------
                rtabmap_params = [params_path]
                rtabmap_remaps = [
                    ('rgb/image',       '/camera/color/image_raw'),
                    ('depth/image',     '/camera/depth/image_raw'),
                    ('rgb/camera_info', '/camera/color/camera_info'),
                    ('odom',            '/uas1/local_position/odom'),
                ]
            else:
                # ---- RGB-only mode (gz_x500_mono_cam) ---------------------
                rtabmap_params = [
                    params_path,
                    {'subscribe_depth': False,
                     'subscribe_rgb': True,
                     'approx_sync': True,
                     'queue_size': 10}
                ]
                rtabmap_remaps = [
                    ('rgb/image',       '/camera/color/image_raw'),
                    ('rgb/camera_info', '/camera/color/camera_info'),
                    ('odom',            '/uas1/local_position/odom'),
                ]

            nodes.append(Node(
                package='rtabmap_slam', executable='rtabmap', name='rtabmap',
                output='screen',
                parameters=rtabmap_params + ([{'publish_tf': False,
                    'database_path': (os.path.join(os.path.dirname(LaunchConfiguration('environment_config').perform(context)), 'rtabmap.db')
                        if os.path.exists(os.path.join(os.path.dirname(LaunchConfiguration('environment_config').perform(context)),'environment.glb'))
                        else os.path.join(tempfile.mkdtemp(prefix='uas_rtabmap_'), 'rtabmap.db'))}]
                    if LaunchConfiguration('environment_config').perform(context) else []),
                remappings=rtabmap_remaps,
            ))

        return nodes

    return LaunchDescription(launch_args + [OpaqueFunction(function=compose_launch)])
