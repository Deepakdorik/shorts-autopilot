"""Turns the script into speech with the free Gemini voice."""
import base64
import io
import os
import wave

import numpy as np
import requests

from . import config, errors

TTS_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
TRY_NEXT_MODEL = {404, 429, 500, 503}


def decode_audio(data: bytes) -> np.ndarray:
    if data[:4] == b"RIFF":
        with wave.open(io.BytesIO(data), "rb") as audio:
            if audio.getsampwidth() != 2 or audio.getnchannels() != 1:
                raise ValueError("Expected 16-bit mono voice audio")
            if audio.getframerate() != config.TTS_SAMPLE_RATE:
                raise ValueError(f"Unexpected voice sample rate: {audio.getframerate()}")
            data = audio.readframes(audio.getnframes())
    return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768


def _audio_from(response: dict) -> bytes:
    for step in response.get("steps", []):
        if step.get("type") == "model_output":
            for part in step.get("content", []):
                if part.get("type") == "audio" and part.get("data"):
                    return base64.b64decode(part["data"])
    raise RuntimeError("Gemini returned no voice audio")


def _gemini(text: str) -> np.ndarray:
    headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"}
    last_status = None
    for model in config.TTS_MODELS:
        response = requests.post(TTS_URL, headers=headers, timeout=240, json={
            "model": model,
            "input": [{
                "type": "user_input",
                "content": [{
                    "type": "text",
                    "text": text,
                    "annotations": [{"type": "speech_metadata", "style": config.TTS_STYLE}],
                }],
            }],
            "response_format": {"type": "audio", "sample_rate": config.TTS_SAMPLE_RATE},
            "generation_config": {"speech_config": [{"voice": config.TTS_VOICE}]},
        })
        if response.status_code in TRY_NEXT_MODEL:
            last_status = response.status_code
            print(f"{model} unavailable ({last_status}), trying the next free voice")
            continue
        if response.status_code >= 400:
            raise RuntimeError(f"Voice request failed: {errors.describe(response)}")
        return decode_audio(_audio_from(response.json()))
    raise RuntimeError(f"All free voice models are unavailable (last status {last_status})")


def split_scenes(audio: np.ndarray, weights: list[int], rate: int = config.TTS_SAMPLE_RATE) -> list[np.ndarray]:
    """Cut one narration into scenes at the quietest moment near each expected boundary."""
    window = max(1, int(.03 * rate))
    energy = np.convolve(np.abs(audio), np.ones(window) / window, mode="same")
    search, minimum = int(.8 * rate), int(.5 * rate)
    total = sum(weights)
    cuts, used = [0], 0
    for weight in weights[:-1]:
        used += weight
        target = int(len(audio) * used / total)
        low = max(cuts[-1] + minimum, target - search)
        high = min(len(audio) - minimum, target + search)
        cuts.append(low + int(np.argmin(energy[low:high])) if high > low else max(cuts[-1] + 1, target))
    cuts.append(len(audio))
    return [audio[start:end] for start, end in zip(cuts, cuts[1:])]


def _dry(text: str) -> np.ndarray:
    """Silent speech of a realistic length, for test renders without an API key."""
    return np.zeros(int(max(1.6, len(text) * 0.068) * config.TTS_SAMPLE_RATE), dtype=np.float32)


def synthesize(short: dict) -> list[np.ndarray]:
    scenes = short["scenes"]
    if config.TTS_PROVIDER == "dry":
        return [_dry(scene["caption"]) for scene in scenes]
    if config.TTS_PROVIDER != "gemini":
        raise ValueError(f"Unknown TTS_PROVIDER: {config.TTS_PROVIDER}")
    # One request per video keeps daily use far inside the free limit
    narration = _gemini("\n".join(scene["voice_text"].strip() for scene in scenes))
    return split_scenes(narration, [len(scene["voice_text"]) for scene in scenes])
