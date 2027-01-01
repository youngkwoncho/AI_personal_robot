from glob import glob

from setuptools import find_packages, setup

package_name = 'personal_robot_patrol'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/routes', glob('routes/*.yaml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Youngkwon',
    maintainer_email='youngkwoncho@users.noreply.github.com',
    description='Visits places in the home one by one and takes photos',
    license='MIT',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'patrol = personal_robot_patrol.patrol:main',
            'save_place = personal_robot_patrol.save_place:main',
        ],
    },
)
