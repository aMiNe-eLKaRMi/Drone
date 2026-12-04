from setuptools import find_packages, setup
import os
from glob import glob

package_name = 'uas_earthen_inspection'

setup(
    name=package_name,
    version='1.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Autonomous UAV Inspection Team',
    maintainer_email='team@earthen-uav.org',
    description='UAV facade inspection: capture, capture validation and revisit pipeline (analysis after the flight in AppDrone)',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'per_waypoint_capture_node = uas_earthen_inspection.per_waypoint_capture_node:main',
            'capture_validation_node = uas_earthen_inspection.capture_validation_node:main',
            'revisit_waypoint_generator = uas_earthen_inspection.revisit_waypoint_generator:main',
            'waypoint_reached_node = uas_earthen_inspection.waypoint_reached_node:main',
        ],
    },
)
