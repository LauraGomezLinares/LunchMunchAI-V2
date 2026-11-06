import pytest


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        marker = (
            pytest.mark.integration
            if "client" in getattr(item, "fixturenames", ())
            else pytest.mark.unit
        )
        item.add_marker(marker)
