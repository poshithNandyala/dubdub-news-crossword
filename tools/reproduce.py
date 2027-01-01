"""Recreate all five updates and the three exports with no model or network access."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile

from crossword.evidence import require
from crossword.experiment import progress
from crossword.learning import initial, rank, calibrated
from crossword.referee import Referee
from crossword.selector import make_pool
from crossword.settings import LIMIT
from crossword.storage import frozen, read, lines, key
from crossword.verify import check_files
from edition.protocol import OUT, SEAL, FINAL, STUDY, RULES, reference
from edition.run import plan
from edition.verify import journal


def recover_learning():
    """Start with no observations. Each historical game is read only after its board wins."""
    expected = reference()
    state = initial()
    rounds = []
    with ZipFile(STUDY / 'v2-record.zip') as archive:
        for index, recorded in enumerate(lines(STUDY / 'improvement.jsonl'), 1):
            day = recorded['day']
            folder = f'Dubdub-Crossword-V2/artifacts/official/days/{day}/'
            pool = json.loads(archive.read(folder + 'pool.json'))
            ranking = rank(pool, state, 'base')
            board = ranking[0]['id']
            game = json.loads(archive.read(folder + board + '.json'))
            row = progress(day, pool, game, state, ranking)
            require(row == recorded, f'round {index} update')
            rounds.append(row)
            state = row['after']
            print(f"R{index}  {day}  {board}  {len(row['attempts'])} submissions")
    policy = calibrated(rounds)
    require(state == expected and policy == read(STUDY / 'calibration-lock.json'), 'calibration')
    print('R5', policy['choice'], key(state))
    return state


def recreate_search(day):
    """The search uses article IDs, clues and events. No article text is needed."""
    folder = OUT / day
    sources = read(folder / 'sources.json')
    accepted = []
    for row in read(folder / 'eligibility.json'):
        if row['decision'] != 'eligible':
            continue
        source = sources[row['source']]
        accepted.append(dict(
            id=row['source'], topic=source['topic'], event=row['event'],
            answer=row['answer'], clue=row['clue'],
            source={k: source[k] for k in ('title', 'url', 'published_date')},
            headline=bool(row['support']), headline_id=row['support'],
            visible_ids=row['visible_ids'],
            views={p: dict(support=bool(row['support']), visible=bool(row['visible_ids']))
                   for p in LIMIT},
            # The geometry search copies these opaque fields but never interprets them.
            aliases=None, evidence=None, review=row['proof_hash']))
    built = make_pool(day, accepted)
    search = read(folder / 'search.json')
    require(search['trace'] == built['search'] and search['discovered'] == built['discovered'],
            'bounded search trace')
    original = read(folder / 'pool.json')
    require(original.keys() == built['options'].keys(), 'same board pool')
    for bid, option in built['options'].items():
        saved = original[bid]
        require(saved['board'] == option['board'] and saved['editorial'] == option['editorial'],
                'board and editorial score')
        for slot, fields in option['info'].items():
            prior = saved['info'][slot]
            require(fields['review'] == prior['proof_hash'] and all(
                fields[k] == prior[k] for k in ('id', 'event', 'views', 'headline_id', 'visible_ids')),
                'proof and forecast inputs')
    return built['options']


def reproduce(target):
    target = Path(target)
    if target.exists():
        raise FileExistsError('Choose a new output directory to preserve existing files')
    state = recover_learning()
    lock = read(SEAL)
    require(lock == plan(), 'release manifest')
    data = read(OUT / 'receipts.json')
    pending, _ = journal(data, lock)
    exports = {}
    for item in lock['selected']:
        day = item['day']
        pool = recreate_search(day)
        ranking = rank(pool, state, RULES['selector'])
        require(ranking == read(OUT / day / 'rankings.json'), 'release ranking')
        bid = ranking[0]['id']
        require(bid == item['internal'], 'release winner')
        board = pool[bid]['board']
        plays = []
        for who in LIMIT:
            referee = Referee(board['words'], who)
            for n in range(1, 9):
                turn = pending.pop((bid, who, n), None)
                if turn is None:
                    break
                rid = turn.get('instance', turn['request'])
                require(key(turn['guess']) == data['receipts'][rid]['result'], 'guess receipt')
                referee.accept(turn['entry'], turn['guess'])
            plays.append(referee.result())
        export = dict(board, puzzle_id=item['export'], plays=plays)
        name = item['export'] + '.json'
        require(export == read(FINAL / name), 'rebuilt submission file')
        exports[name] = export
        print(day, bid, len(pool), 'boards', [p['words_solved'] for p in plays])
    require(not pending and len(exports) == 3, 'all submissions consumed once')
    target.mkdir(parents=True, exist_ok=False)
    for name, data in exports.items():
        frozen(target / name, data)
        require((target / name).read_bytes() == (FINAL / name).read_bytes(), 'identical file bytes')
    print('PASS', check_files([target / name for name in exports]), 'byte-identical checked files')
    return exports


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', type=Path, help='New directory for the three rebuilt files')
    reproduce(parser.parse_args().target)

