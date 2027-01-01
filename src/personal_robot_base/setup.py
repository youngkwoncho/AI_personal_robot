from glob import glob

from setuptools import find_packages, setup

package_name = 'personal_robot_base'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Youngkwon',
    maintainer_email='youngkwoncho@users.noreply.github.com',
    description='Programs that run on the real robot',
    license='MIT',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'base_node = personal_robot_base.base_node:main',
        ],
    },
)
