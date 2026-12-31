from glob import glob

from setuptools import find_packages, setup

package_name = 'personal_robot_control'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Youngkwon',
    maintainer_email='youngkwoncho@users.noreply.github.com',
    description='Safety rules between velocity commands and the motors',
    license='MIT',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'safety_node = personal_robot_control.safety_node:main',
        ],
    },
)
