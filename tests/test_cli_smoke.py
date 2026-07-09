from typer.testing import CliRunner

from cli import app

runner = CliRunner()


def test_app_shows_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "auth" in result.output


def test_auth_shows_help():
    result = runner.invoke(app, ["auth", "--help"])
    assert result.exit_code == 0
