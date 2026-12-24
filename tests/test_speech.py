import io
import wave

import pytest

from helpdesk.voice.speech_models import SAMPLES_PER_SECOND, add_wav_header, read_model_name
from helpdesk.voice.spoken_answer import write_spoken_answer


@pytest.mark.parametrize(
    ("written", "spoken"),
    [
        ("You get 18 days [Leave policy, 1.1].", "You get 18 days."),
        ("Apply early [Leave policy, 3.1; Leave policy, 3.2]. Then wait.", "Apply early. Then wait."),
        ("Call [PHONE] or write to [EMAIL].", "Call a hidden detail or write to a hidden detail."),
        ("**Annual:** `6.5` days <laugh>", "Annual: 6.5 days laugh"),
    ],
)
def test_spoken_answers_leave_out_what_only_makes_sense_in_writing(written, spoken):
    assert write_spoken_answer(written) == spoken


def test_bare_samples_become_a_playable_file():
    one_second_of_silence = bytes(2 * SAMPLES_PER_SECOND)

    with wave.open(io.BytesIO(add_wav_header(one_second_of_silence))) as wav_file:
        assert wav_file.getnframes() / wav_file.getframerate() == 1


def test_an_unsupported_speech_provider_is_refused():
    with pytest.raises(ValueError, match="google_genai"):
        read_model_name("openai:some-model")
