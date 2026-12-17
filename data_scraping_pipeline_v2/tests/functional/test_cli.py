import sys
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

from capterra_pipeline import cli
from capterra_pipeline.config import Settings


def test_start_queues_database_work_without_importing_categories(monkeypatch, tmp_path):
    repo = Mock()
    importer = Mock()
    queued = Mock()
    tasks = ModuleType("capterra_pipeline.tasks")
    tasks.recover = SimpleNamespace(delay=queued)
    monkeypatch.setitem(sys.modules, "capterra_pipeline.tasks", tasks)
    monkeypatch.setattr(cli, "cmd_init", importer)
    monkeypatch.setattr(cli, "build_repository", lambda settings: repo)
    settings = Settings(db_path=str(tmp_path / "state.db"))

    cli.cmd_start(SimpleNamespace(), settings)

    importer.assert_not_called()
    repo.set_meta.assert_called_once_with("scraping_enabled", "on")
    queued.assert_called_once_with()


def test_start_disables_scraping_if_background_queue_fails(monkeypatch, tmp_path):
    repo = Mock()
    tasks = ModuleType("capterra_pipeline.tasks")
    tasks.recover = SimpleNamespace(delay=Mock(side_effect=ConnectionError("Redis down")))
    monkeypatch.setitem(sys.modules, "capterra_pipeline.tasks", tasks)
    monkeypatch.setattr(cli, "cmd_init", Mock())
    monkeypatch.setattr(cli, "build_repository", lambda settings: repo)

    try:
        cli.cmd_start(SimpleNamespace(), Settings(db_path=str(tmp_path / "state.db")))
    except SystemExit as exc:
        assert "Could not queue scraping" in str(exc)
    else:
        raise AssertionError("start must fail clearly when the queue is unavailable")

    assert repo.set_meta.call_args_list[-1].args == ("scraping_enabled", "off")


def test_stop_disables_new_page_claims(monkeypatch):
    repo = Mock()
    monkeypatch.setattr(cli, "build_repository", lambda settings: repo)

    cli.cmd_stop(SimpleNamespace(), Settings())

    repo.set_meta.assert_called_once_with("scraping_enabled", "off")


def test_refresh_command_is_an_inert_placeholder(capsys):
    cli.cmd_refresh(SimpleNamespace(), Settings())

    assert capsys.readouterr().out.strip() == "Refresh is a placeholder and does not run yet."
