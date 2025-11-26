from setuptools import setup, find_packages

setup(
    name="kql-training-data",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "PyYAML>=6.0",
        "requests>=2.31.0",
    ],
    entry_points={
        "console_scripts": [
            "kql-training-data=kql_training_data.cli:main",
        ],
    },
    python_requires=">=3.8",
)
