from io import BytesIO
import unittest

from lxml import etree

from partitura import load_musicxml, save_musicxml
from partitura.score import GraceNote


def _note(
    note_id,
    step,
    octave,
    *,
    voice=1,
    staff=1,
    duration=None,
    grace=None,
    chord=False,
    alter=None,
):
    note = etree.Element("note", id=note_id)
    if chord:
        etree.SubElement(note, "chord")
    if grace is not None:
        grace_attributes = {
            "acciaccatura": {"slash": "yes"},
            "appoggiatura": {"steal-time-following": "25"},
            "no-slash": {"slash": "no"},
            "plain": {},
        }[grace]
        etree.SubElement(note, "grace", **grace_attributes)
    pitch = etree.SubElement(note, "pitch")
    etree.SubElement(pitch, "step").text = step
    if alter is not None:
        etree.SubElement(pitch, "alter").text = str(alter)
    etree.SubElement(pitch, "octave").text = str(octave)
    if duration is not None:
        etree.SubElement(note, "duration").text = str(duration)
    etree.SubElement(note, "type").text = (
        "quarter" if duration is not None else "eighth"
    )
    etree.SubElement(note, "voice").text = str(voice)
    etree.SubElement(note, "staff").text = str(staff)
    return note


def _movement(tag, duration):
    movement = etree.Element(tag)
    etree.SubElement(movement, "duration").text = str(duration)
    return movement


def _load_score(measures):
    root = etree.Element("score-partwise", version="3.1")
    part_list = etree.SubElement(root, "part-list")
    score_part = etree.SubElement(part_list, "score-part", id="P1")
    etree.SubElement(score_part, "part-name").text = "Test"
    part = etree.SubElement(root, "part", id="P1")

    for number, elements in enumerate(measures, start=1):
        measure = etree.SubElement(part, "measure", number=str(number))
        if number == 1:
            attributes = etree.SubElement(measure, "attributes")
            etree.SubElement(attributes, "divisions").text = "1"
            time = etree.SubElement(attributes, "time")
            etree.SubElement(time, "beats").text = "4"
            etree.SubElement(time, "beat-type").text = "4"
            etree.SubElement(attributes, "staves").text = "2"
            for staff, sign, line in ((1, "G", 2), (2, "F", 4)):
                clef = etree.SubElement(attributes, "clef", number=str(staff))
                etree.SubElement(clef, "sign").text = sign
                etree.SubElement(clef, "line").text = str(line)
        measure.extend(elements)

    return load_musicxml(BytesIO(etree.tostring(root)))


def _grace_groups(part):
    notes = {note.id: note for note in part.notes}
    return notes, {
        "single": (["g-single"], "m-single"),
        "sequence": (["g-sequence-1", "g-sequence-2"], "m-sequence"),
        "chord": (["g-chord-1", "g-chord-2"], "m-chord"),
        "successive-chords": (
            ["g-chords-1a", "g-chords-1b", "g-chords-2a", "g-chords-2b"],
            "m-successive-chords",
        ),
        "before-main-chord": (["g-main-chord-1", "g-main-chord-2"], "m-main-chord-1"),
        "no-slash": (["g-no-slash"], "m-no-slash"),
    }


def _basic_score():
    elements = [
        _note("g-single", "B", 4, grace="acciaccatura"),
        _note("m-single", "C", 5, duration=1),
        _note("g-sequence-1", "A", 4, grace="plain"),
        _note("g-sequence-2", "G", 4, grace="plain"),
        _note("m-sequence", "D", 5, duration=1),
        _note("g-chord-1", "B", 4, grace="plain"),
        _note("g-chord-2", "D", 5, grace="plain", chord=True),
        _note("m-chord", "E", 5, duration=1),
        _note("g-chords-1a", "A", 4, grace="plain"),
        _note("g-chords-1b", "C", 5, grace="plain", chord=True),
        _note("g-chords-2a", "D", 5, grace="plain"),
        _note("g-chords-2b", "F", 5, grace="plain", chord=True),
        _note("m-successive-chords", "G", 5, duration=1),
        _note("g-main-chord-1", "A", 4, grace="plain"),
        _note("g-main-chord-2", "C", 5, grace="plain", chord=True),
        _note("m-main-chord-1", "G", 4, duration=1),
        _note("m-main-chord-2", "E", 4, duration=1, chord=True),
        _note("g-no-slash", "F", 4, grace="no-slash"),
        _note("m-no-slash", "A", 4, duration=1),
    ]
    return _load_score([elements]).parts[0]


def _round_trip_score():
    return _load_score(
        [
            [
                _note("g-round-trip-1", "B", 4, grace="acciaccatura"),
                _note("g-round-trip-2", "A", 4, grace="plain"),
                _note("m-round-trip-1", "C", 5, duration=1),
                _note("g-round-trip-3", "G", 4, grace="plain"),
                _note("g-round-trip-4", "F", 4, grace="no-slash"),
                _note("m-round-trip-2", "D", 5, duration=1),
            ]
        ]
    ).parts[0]


def _note_array_signature(part):
    note_array = part.note_array(include_grace_notes=True, include_staff=True)
    return sorted(
        (
            str(row["id"]),
            int(row["pitch"]),
            bool(row["is_grace"]),
            str(row["grace_type"]),
            int(row["local_grace_order"]),
            float(row["onset_beat"]),
            int(row["voice"]),
            int(row["staff"]),
        )
        for row in note_array
    )


def _grace_note_array_signature(part):
    return sorted(row[:4] + row[5:] for row in _note_array_signature(part) if row[2])


def _grace_main_note_ids(part):
    return {
        note.id: note.main_note.id for note in part.notes if isinstance(note, GraceNote)
    }


class TestGraceChordImport(unittest.TestCase):
    def assert_grace_groups(self, part, notes, groups):
        for grace_ids, main_id in groups.values():
            expected_sequence = [notes[note_id] for note_id in grace_ids]
            first = expected_sequence[0]
            main_note = notes[main_id]
            self.assertIsNone(first.grace_prev)
            self.assertEqual(list(first.iter_grace_seq()), expected_sequence)
            self.assertEqual(first.grace_seq_len, len(expected_sequence))
            self.assertIs(expected_sequence[-1].grace_next, main_note)
            for grace_note in expected_sequence:
                self.assertIs(grace_note.main_note, main_note)

        self.assertEqual(notes["g-single"].grace_type, "acciaccatura")
        self.assertEqual(notes["g-no-slash"].grace_type, "grace")

        note_array = {
            str(row["id"]): row
            for row in part.note_array(include_grace_notes=True, include_staff=True)
        }
        self.assertEqual(note_array["g-sequence-1"]["local_grace_order"], 0)
        self.assertEqual(note_array["g-sequence-2"]["local_grace_order"], 1)
        self.assertEqual(
            note_array["g-chord-1"]["local_grace_order"],
            note_array["g-chord-2"]["local_grace_order"],
        )
        self.assertEqual(
            note_array["g-chords-1a"]["local_grace_order"],
            note_array["g-chords-1b"]["local_grace_order"],
        )
        self.assertEqual(
            note_array["g-chords-2a"]["local_grace_order"],
            note_array["g-chords-2b"]["local_grace_order"],
        )

    def test_chords_sequences_and_note_array_order(self):
        part = _basic_score()
        notes, groups = _grace_groups(part)
        self.assert_grace_groups(part, notes, groups)

    def test_musicxml_round_trip_preserves_graces_and_note_arrays(self):
        part = _round_trip_score()
        notes = {note.id: note for note in part.notes}
        self.assertIsNone(notes["g-round-trip-1"].grace_prev)
        self.assertEqual(
            [note.id for note in notes["g-round-trip-1"].iter_grace_seq()],
            ["g-round-trip-1", "g-round-trip-2"],
        )
        self.assertEqual(notes["g-round-trip-1"].main_note.id, "m-round-trip-1")
        self.assertEqual(notes["g-round-trip-3"].main_note.id, "m-round-trip-2")

        reloaded = load_musicxml(BytesIO(save_musicxml(part)))
        reloaded_part = reloaded.parts[0]
        reloaded_notes = {note.id: note for note in reloaded_part.notes}
        self.assertIsNone(reloaded_notes["g-round-trip-1"].grace_prev)
        self.assertEqual(
            [note.id for note in reloaded_notes["g-round-trip-1"].iter_grace_seq()],
            ["g-round-trip-1", "g-round-trip-2"],
        )
        self.assertEqual(
            reloaded_notes["g-round-trip-1"].main_note.id, "m-round-trip-1"
        )
        self.assertEqual(
            reloaded_notes["g-round-trip-3"].main_note.id, "m-round-trip-2"
        )
        self.assertEqual(
            _note_array_signature(part), _note_array_signature(reloaded_part)
        )

    def test_musicxml_round_trip_preserves_grace_chord_targets(self):
        part = _basic_score()
        reloaded_part = load_musicxml(BytesIO(save_musicxml(part))).parts[0]
        self.assertEqual(
            _grace_main_note_ids(part), _grace_main_note_ids(reloaded_part)
        )
        self.assertEqual(
            _grace_note_array_signature(part),
            _grace_note_array_signature(reloaded_part),
        )

    def test_appoggiatura_attributes(self):
        part = _load_score(
            [
                [
                    _note("g-appoggiatura", "A", 4, grace="appoggiatura"),
                    _note("m-appoggiatura", "B", 4, duration=1),
                ]
            ]
        ).parts[0]
        note = {note.id: note for note in part.notes}["g-appoggiatura"]
        self.assertEqual(note.grace_type, "appoggiatura")
        self.assertEqual(note.main_note.id, "m-appoggiatura")

    def test_interleaved_voices_and_measure_end_grace_notes(self):
        first_measure = [
            _note("g-voice-1a", "A", 4, grace="plain", voice=1, staff=1),
            _note("g-voice-1b", "D", 5, grace="plain", chord=True, voice=1, staff=1),
            _note("g-voice-2a", "G", 4, grace="plain", voice=2, staff=2),
            _note("g-voice-2b", "B", 4, grace="plain", chord=True, voice=2, staff=2),
            _note("m-voice-2", "C", 4, duration=1, voice=2, staff=2),
            _movement("backup", 1),
            _movement("forward", 1),
            _note("m-voice-1", "F", 5, alter=1, duration=1, voice=1, staff=1),
            _movement("forward", 2),
            _note("g-measure-end", "A", 4, grace="plain", voice=1, staff=1),
        ]
        second_measure = [
            _note("m-after-measure-end", "E", 5, duration=1, voice=1, staff=1)
        ]
        part = _load_score([first_measure, second_measure]).parts[0]
        notes = {note.id: note for note in part.notes}

        self.assertEqual(notes["g-voice-1a"].main_note.id, "m-voice-1")
        self.assertEqual(notes["g-voice-1b"].main_note.id, "m-voice-1")
        self.assertEqual(notes["g-voice-2a"].main_note.id, "m-voice-2")
        self.assertEqual(notes["g-voice-2b"].main_note.id, "m-voice-2")
        self.assertEqual(notes["g-measure-end"].main_note.id, "m-after-measure-end")

        self.assertIs(notes["g-voice-1a"].grace_next, notes["g-voice-1b"])
        self.assertIs(notes["g-voice-1b"].grace_prev, notes["g-voice-1a"])
        self.assertIs(notes["g-voice-2a"].grace_next, notes["g-voice-2b"])
        self.assertIs(notes["g-voice-2b"].grace_prev, notes["g-voice-2a"])


if __name__ == "__main__":
    unittest.main()
