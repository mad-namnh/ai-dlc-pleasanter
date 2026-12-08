"""For test modules that check what a decision record contains, not who typed it: the person at the terminal confirms
every decision (`pls_person.confirm` answers ''). Import `setUpModule, tearDownModule` from here. Whether a record
needs that typing is checked by test_decision_records_need_the_person_at_a_terminal.py, which does not use this."""
from unittest import mock

_patch = mock.patch("pls_person.confirm", lambda token, what, label: "")


def setUpModule():
    _patch.start()


def tearDownModule():
    _patch.stop()


def _types_what_is_asked(prompt: str) -> str:
    """A person at a terminal who types exactly what the prompt asks for: `type <what> to confirm (<token>): `."""
    return prompt.rsplit("(", 1)[1].split(")")[0]


# for a test of a write outside dev, where `--yes` is refused and the person types the release id (re-score N-05)
types_the_confirmation = mock.patch("pls_person.typed", _types_what_is_asked)
