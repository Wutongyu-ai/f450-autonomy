from setuptools import setup
from glob import glob
setup(name='f450_mission', version='0.2.0', packages=['f450_mission'],
      data_files=[('share/ament_index/resource_index/packages',['resource/f450_mission']),
                  ('share/f450_mission',['package.xml']),
                  ('share/f450_mission/launch',glob('launch/*.py')),
                  ('share/f450_mission/config',glob('config/*.yaml'))],
      install_requires=['setuptools'], zip_safe=True,
      maintainer='F450 project', maintainer_email='maintainer@example.invalid',
      description='Simulation-first autonomous square mission', license='MIT',
      entry_points={'console_scripts':['mission = f450_mission.node:main',
                                      'experiment = f450_mission.experiment_node:main',
                                      'visual_gateway = f450_mission.vision_node:main',
                                      'flight_observer = f450_mission.observer:main',
                                      'mock_target = f450_mission.mock_target:main']})
