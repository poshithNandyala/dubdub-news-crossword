"""Release tests work in a fresh public checkout without services or private data."""
from copy import deepcopy
from datetime import date, timedelta
import pytest


from crossword.learning import initial, update
from crossword.referee import Referee, replay
from crossword.settings import LIMIT
from crossword.storage import lines, read, key
from crossword.verify import verify_sources
from edition.editorial import scope_risk, final_veto
from edition.protocol import OUT, SEAL, STUDY, FINAL, RULES, validate_dates, reference
from edition.run import plan
from edition.verify import journal, games
from tools.reproduce import reproduce


def test_split_previous_day_and_exports():
    dates = validate_dates(read(OUT / 'dates.json')['days'])
    assert date.fromisoformat(dates[-1]) + timedelta(days=1) == date.fromisoformat(RULES['submission_ist'])
    for i, day in enumerate(dates, 1):
        item = read(FINAL / f'final-{i}.json')
        assert (item['news_date'], item['puzzle_id']) == (day, f'final-{i}')


@pytest.mark.parametrize('bad', [
    ['2026-12-12', '2026-12-18', '2026-12-31'],
    ['2026-12-17', '2026-12-17', '2026-12-31'],
    ['2026-12-17', '2026-12-18', '2026-12-30']])
def test_contamination_duplicate_or_wrong_previous_day(bad):
    with pytest.raises(ValueError):
        validate_dates(bad)


def test_source_swap_or_modification_time_is_insufficient():
    article = next(iter(read(OUT / '2026-12-17' / 'sources.json').values()))
    for change in (dict(published_utc='2026-12-16T03:00:00Z'), dict(url='https://example.com/wrong')):
        with pytest.raises(ValueError):
            verify_sources({article['id']: dict(article, **change)}, '2026-12-17')


def test_name_qualification_and_exact_completion():
    entry = dict(clue='Country hosting the summit', answer='KOREA',
                 review=dict(method='independent', kind='ENTITY', full_name='South Korea'))
    assert scope_risk(entry)
    assert not scope_risk(dict(entry, clue='Host of the summit, South ___'))
    assert scope_risk(dict(entry, clue='Given name of the minister', answer='RAJA',
                           review=dict(method='independent', kind='PERSON', full_name='Raja')))


def test_locked_proposal_has_no_game():
    day = '2026-12-31'
    proposal = OUT / day / 'proposal'
    prior = read(proposal / 'rankings.json')[0]['id']
    assert prior != read(OUT / day / 'rankings.json')[0]['id']
    assert not any(e.get('board') == prior for e in read(OUT / 'receipts.json')['events']
                   if e['event'] == 'submission')
    with pytest.raises(ValueError, match='post-play'):
        final_veto(day, {0: 'A change after play must fail'})


def test_duplicate_submission_and_late_edit_rejected():
    lock = read(SEAL)
    data = read(OUT / 'receipts.json')
    submits, failures = journal(data, lock)
    assert len(submits) == 72 and failures == 0
    for fraudulent in (next(iter(submits.values())), {'event': 'ranked'}):
        edited = deepcopy(data)
        edited['events'].insert(-1, fraudulent)
        with pytest.raises(ValueError):
            journal(edited, lock)


@pytest.mark.parametrize('persona', LIMIT)
def test_blank_streak_and_closed_game(persona):
    ref = Referee(read(FINAL / 'final-1.json')['words'], persona)
    for _ in range(LIMIT[persona]):
        turn = ref.turn()
        assert set(turn['pattern']) == {'_'}
        assert not ref.accept(turn['id'], '')
    assert ref.result()['gave_up'] and ref.turn() is None
    assert len(ref.result()['attempts']) == LIMIT[persona]
    with pytest.raises(ValueError):
        ref.accept('1A', '')


def test_crossings_use_previously_solved_cells_only():
    for path in FINAL.glob('*.json'):
        game = read(path)
        for play in game['plays']:
            rows = replay(game['words'], play)
            assert not rows[0]['crossings'] and all(r['fits_pattern'] for r in rows)
            assert sum(r['hit'] for r in rows) == play['words_solved']
            assert len({r['word'] for r in rows}) == len(rows)
            for turn in rows:
                expected = 0 if turn['hit'] else turn['streak_before'] + 1
                assert turn['streak_after'] == expected


def test_round_updates_exclude_unseen_words_and_release():
    state = initial()
    count = 0
    for row in lines(STUDY / 'improvement.jsonl'):
        assert row['before'] == state
        state = update(state, row['attempts'])
        count += len(row['attempts'])
        assert state == row['after']
        assert sum(g['attempts'] for g in state['groups'].values()) == count
    assert count == 115 and state == reference()
    assert key(state) == read(SEAL)['r5']


def test_public_review_and_game_verifier():
    assert plan() == read(SEAL)
    assert len(games()) == 3


def test_output_directory_cannot_overwrite_submission():
    with pytest.raises(FileExistsError):
        reproduce(FINAL)
