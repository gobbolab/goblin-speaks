"""The shape of a sequence, and renaming within one."""
import pytest

from sequence import timeline


@pytest.mark.parametrize("sequence, why", [
    ([{"sound": "greet"}], "not a list of steps"),
    ([], "not a list of steps"),
    (5, "not 5"),
])
def test_only_sounds_and_blocks_is_a_sequence(sequence, why):
    with pytest.raises(ValueError, match=why):
        timeline.load(sequence)


def test_renaming_a_bank_follows_every_place_it_is_named():
    sequence = {"sounds": ["old/x", "other"], "blocks": [{"sound": "old", "after": ["old", "sounds"]},
                                                        {"component": "old", "action": "a", "during": ["old"]},
                                                        {"component": "c", "action": "a", "with": "old"}]}
    timeline.rename_bank(sequence, "old", "new")
    assert sequence == {"sounds": ["new/x", "other"], "blocks": [{"sound": "new", "after": ["new", "sounds"]},
                                                                {"component": "old", "action": "a", "during": ["new"]},
                                                                {"component": "c", "action": "a", "with": "new"}]}
