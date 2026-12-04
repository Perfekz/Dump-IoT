from app.main import app


def test_post_hoc_classification_corrections_are_not_exposed() -> None:
    paths = app.openapi()["paths"]
    assert not any(path.endswith("/corrections") for path in paths)
