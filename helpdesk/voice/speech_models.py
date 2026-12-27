"""Turn speech into text and text into speech. The only voice code that knows about a provider."""

import asyncio
import io
import wave
from dataclasses import dataclass

from google import genai
from google.genai import types

from helpdesk.model_connection import retry_connection
from helpdesk.model_providers import require_api_key

SUPPORTED_PROVIDER = "google_genai"

# The speech models aren't in v1, which the client uses by default.
API_VERSION = "v1beta"

# Some of Google's speech models return bare samples instead of a WAV file, always in this format.
# https://ai.google.dev/gemini-api/docs/speech-generation
SAMPLES_PER_SECOND = 24_000
BYTES_PER_SAMPLE = 2


@dataclass(frozen=True)
class SpeechModels:
    provider_client: genai.Client
    transcription_model: str
    speech_model: str
    speech_voice: str
    timeout_seconds: float

    async def transcribe(self, recording: bytes, media_type: str) -> str:
        """Return the words that were spoken, or empty text if there were none."""
        async with asyncio.timeout(self.timeout_seconds):
            response = await retry_connection(
                lambda: self.provider_client.aio.models.generate_content(
                    model=self.transcription_model,
                    contents=types.Part.from_bytes(data=recording, mime_type=media_type),
                )
            )
        return "".join(part.text or "" for part in response.parts or []).strip()

    async def speak(self, text: str) -> bytes:
        """Return a WAV file of the text being read aloud."""
        voice = types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self.speech_voice)
        )
        async with asyncio.timeout(self.timeout_seconds):
            response = await retry_connection(
                lambda: self.provider_client.aio.models.generate_content(
                    model=self.speech_model,
                    contents=text,
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(voice_config=voice),
                    ),
                )
            )
        audio = b"".join(
            part.inline_data.data for part in response.parts or [] if part.inline_data
        )
        if not audio:
            raise ValueError(f"{self.speech_model} returned no audio")
        return audio if audio.startswith(b"RIFF") else add_wav_header(audio)


def create_speech_models(
    transcription_model: str, speech_model: str, speech_voice: str, timeout_seconds: float
) -> SpeechModels:
    """Connect to the speech models, each written as "provider:model"."""
    return SpeechModels(
        transcription_model=read_model_name(transcription_model),
        speech_model=read_model_name(speech_model),
        speech_voice=speech_voice,
        timeout_seconds=timeout_seconds,
        provider_client=genai.Client(http_options=types.HttpOptions(api_version=API_VERSION)),
    )


def read_model_name(model: str) -> str:
    provider, _, model_name = model.partition(":")
    if provider != SUPPORTED_PROVIDER:
        raise ValueError(f'The speech model "{model}" must start with {SUPPORTED_PROVIDER}:')
    require_api_key(model)
    return model_name


def add_wav_header(samples: bytes) -> bytes:
    wav_file = io.BytesIO()
    with wave.open(wav_file, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(BYTES_PER_SAMPLE)
        writer.setframerate(SAMPLES_PER_SECOND)
        writer.writeframes(samples)
    return wav_file.getvalue()
