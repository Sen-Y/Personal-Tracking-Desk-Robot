import pytest

from rocky_voice.net import net


@pytest.fixture(autouse=True)
def fresh_net():
    """The internet counts as there, and nothing in the tests ever really uses it."""
    net.reset()
    yield
    net.reset()
