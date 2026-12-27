import pytest

import carry_suggest as cs


@pytest.fixture
def far(tmp_path):
    (tmp_path / "far/app/data").mkdir(parents=True)
    return tmp_path / "far"


def test_the_round_lands_as_it_is_and_alone(tmp_path, far):
    f = tmp_path / "suggest.json"
    f.write_text('{"round": 1, "who": "Zo\u00eb"}', encoding="utf-8")
    assert cs.carry(f, "", str(far))
    assert (far / "app/data/suggest.js").read_text(encoding="utf-8") == 'FP.suggest({"round": 1, "who": "Zo\u00eb"});\n'
    assert [p.name for p in far.rglob("*") if p.is_file()] == ["suggest.js"]


def test_a_new_round_of_the_same_size_replaces_the_old(tmp_path, far):
    f = tmp_path / "suggest.json"
    for n in (1, 2):
        f.write_text(f'{{"round": {n}}}')
        assert cs.carry(f, "", str(far))
    assert '"round": 2' in (far / "app/data/suggest.js").read_text()


def test_half_a_round_changes_nothing(tmp_path, far):
    f = tmp_path / "suggest.json"
    f.write_text('{"round": 1}')
    cs.carry(f, "", str(far))
    f.write_text('{"round": ')
    assert not cs.carry(f, "", str(far)) and not cs.carry(tmp_path / "none.json", "", str(far))
    assert (far / "app/data/suggest.js").read_text() == 'FP.suggest({"round": 1});\n'
