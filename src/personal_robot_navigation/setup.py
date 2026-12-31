from glob import glob

from setuptools import find_packages, setup

package_name = 'personal_robot_navigation'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/config', glob('config/*')),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
        ('share/' + package_name + '/maps', glob('maps/*')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Youngkwon',
    maintainer_email='youngkwoncho@users.noreply.github.com',
    description='Map making and autonomous driving for the personal robot',
    license='MIT',
    extras_require={'test': ['pytest']},
)
