import pytest
from helpers import DATA

from rowproof.registry import Catalog


@pytest.fixture(scope="session")
def catalog():
    return Catalog.load(DATA)


@pytest.fixture(scope="session")
def airlines(catalog):
    return catalog.datasets["airlines"]


@pytest.fixture(scope="session")
def admissions(catalog):
    return catalog.datasets["admissions"]
