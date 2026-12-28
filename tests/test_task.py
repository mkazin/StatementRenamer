"""Regression tests for duplicate statements (issue #11)."""
import logging
import os
from unittest.mock import Mock

import pytest

from statement_renamer.tasks.action import ActionType
from statement_renamer.tasks.task import Task


STATEMENT = '2018 Yearly Statement.pdf'
CONTENTS = b'Statement: Your estimated taxable earnings per year after 2018'


def run_task(monkeypatch, folder, filenames, simulate=False):
    """Control traversal order and use plain text in place of PDF extraction."""
    parser = Mock()
    parser.parse_args.return_value = Task.Config(str(folder), quiet=True, simulate=simulate)
    task = Task(parser, logging.getLogger(__name__))
    paths = [str(folder / name) for name in filenames]
    monkeypatch.setattr('statement_renamer.tasks.task.walkdir', lambda _: paths)
    task.reader.parse = Mock(return_value=CONTENTS.decode())
    task.execute()
    return task


@pytest.mark.parametrize('filenames', [
    ['download.pdf', STATEMENT],
    [STATEMENT, 'download.pdf'],
    ['first.pdf', 'second.pdf', STATEMENT],
    ['first.pdf', 'second.pdf'],
])
def test_keep_one_copy(monkeypatch, tmp_path, filenames):
    for name in filenames:
        (tmp_path / name).write_bytes(CONTENTS)

    task = run_task(monkeypatch, tmp_path, filenames)

    assert list(tmp_path.iterdir()) == [tmp_path / STATEMENT]
    assert (tmp_path / STATEMENT).read_bytes() == CONTENTS
    assert task.action_totals['delete'] == len(filenames) - 1


def test_simulate_keeps_correctly_named_copy(monkeypatch, tmp_path):
    filenames = ['download.pdf', STATEMENT]
    for name in filenames:
        (tmp_path / name).write_bytes(CONTENTS)

    task = run_task(monkeypatch, tmp_path, filenames, simulate=True)

    assert [a.action_type for a in task.actions] == [ActionType.delete, ActionType.ignore]
    assert all((tmp_path / name).read_bytes() == CONTENTS for name in filenames)


def test_different_contents_at_target(monkeypatch, tmp_path):
    (tmp_path / STATEMENT).write_bytes(b'different')
    (tmp_path / 'download.pdf').write_bytes(CONTENTS)

    run_task(monkeypatch, tmp_path, ['download.pdf', STATEMENT])

    assert (tmp_path / STATEMENT).read_bytes() == b'different'
    assert (tmp_path / 'download.pdf').read_bytes() == CONTENTS


@pytest.mark.parametrize('filenames', [
    ['download.pdf', STATEMENT],
    [STATEMENT, 'download.pdf'],
])
def test_symlink_is_not_an_independent_copy(monkeypatch, tmp_path, filenames):
    source = tmp_path / 'download.pdf'
    source.write_bytes(CONTENTS)
    try:
        (tmp_path / STATEMENT).symlink_to(source)
    except (NotImplementedError, OSError):
        pytest.skip('Creating symbolic links is unavailable')

    run_task(monkeypatch, tmp_path, filenames)

    assert source.read_bytes() == CONTENTS
    assert (tmp_path / STATEMENT).is_symlink()


def test_same_file_is_not_a_duplicate(monkeypatch, tmp_path):
    source = tmp_path / 'download.pdf'
    source.write_bytes(CONTENTS)
    os.link(str(source), str(tmp_path / STATEMENT))

    task = run_task(monkeypatch, tmp_path, [source.name, STATEMENT])

    assert task.action_totals['delete'] == 0
    assert (tmp_path / STATEMENT).read_bytes() == CONTENTS


@pytest.mark.parametrize('conflict', [False, True])
def test_prefer_correct_name_in_another_folder(monkeypatch, tmp_path, conflict):
    archive = tmp_path / 'archive'
    archive.mkdir()
    (archive / STATEMENT).write_bytes(CONTENTS)
    (tmp_path / 'download.pdf').write_bytes(CONTENTS)
    if conflict:
        (tmp_path / STATEMENT).write_bytes(b'different')

    run_task(monkeypatch, tmp_path, ['download.pdf', 'archive/' + STATEMENT])

    assert (archive / STATEMENT).read_bytes() == CONTENTS
    if conflict:
        assert (tmp_path / STATEMENT).read_bytes() == b'different'
        assert (tmp_path / 'download.pdf').read_bytes() == CONTENTS
    else:
        assert list(tmp_path.iterdir()) == [archive]


def test_execute_after_simulation_rebuilds_actions(monkeypatch, tmp_path):
    names = ['download.pdf', STATEMENT]
    for name in names:
        (tmp_path / name).write_bytes(CONTENTS)
    task = run_task(monkeypatch, tmp_path, names, simulate=True)

    task.config.simulate = False
    task.execute()

    assert (tmp_path / STATEMENT).read_bytes() == CONTENTS
    assert task.action_totals['delete'] == 1
