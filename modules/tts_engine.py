"""
TTS Engine Module
=================

Converts structured scripts into voiceover audio using ElevenLabs (primary),
Edge TTS (secondary), or pyttsx3 (offline fallback). Produces MP3 audio
files with precise segment timing information for downstream text-overlay
synchronization.

Voice Profile:
    - Primary Engine: ElevenLabs API v1 (natural neural voices)
    - Secondary Engine: Microsoft Edge TTS (cloud, neural)
    - Fallback Engine: pyttsx3 (offline)
    - Edge TTS Voice: en-GB-RyanNeural (British male, energetic)
    - Rate: +10% for punchy, fast-paced delivery

Dependencies:
    - urllib.request (ElevenLabs API, stdlib)
    - edge-tts (secondary TTS engine)
    - pyttsx3 (offline fallback)
    - ffprobe (audio duration measurement)
"""

import asyncio
import json
import logging
import os
import subprocess
import urllib.error
import urllib.request
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

# ---------------------------------------------------------------------------
# Config import – the project root houses config.py one level above /modules
# ---------------------------------------------------------------------------
_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from config import Config  # noqa: E402

logger = logging.getLogger(__name__)


class TTSEngine:
    """Text-to-Speech engine that converts structured scripts to voiceover audio.

    The engine uses Microsoft Edge TTS as the primary synthesis backend,
    falling back to the offline pyttsx3 library when Edge TTS is unavailable
    (e.g. no internet connection, rate-limited, or library missing).

    Attributes:
        voice (str):  Edge TTS voice identifier.
        rate (str):   Speech rate modifier string (e.g. ``"+10%"``).
    """

    # ── Defaults ──────────────────────────────────────────────────────────
    DEFAULT_VOICE: str = "en-GB-RyanNeural"
    DEFAULT_RATE: str = "+10%"
    WORDS_PER_SECOND: float = 2.5  # baseline for segment estimation

    def __init__(
        self,
        voice: str | None = None,
        rate: str | None = None,
    ) -> None:
        """Initialise the TTS engine.

        Args:
            voice: Edge TTS voice ID. Defaults to ``en-GB-RyanNeural``.
            rate:  Speech rate modifier. Defaults to ``"+10%"``.
        """
        self.voice: str = voice or self.DEFAULT_VOICE
        self.rate: str = rate or self.DEFAULT_RATE
        logger.info(
            "TTSEngine initialised – voice=%s, rate=%s",
            self.voice,
            self.rate,
        )

    # ── Public API ────────────────────────────────────────────────────────

    def generate_voiceover(self, script: dict, output_path: str) -> dict:
        """Generate a voiceover MP3 from a structured script dictionary.

        The method concatenates all script sections into a single block of
        text, synthesises audio via Edge TTS (or pyttsx3 fallback), measures
        the actual duration with *ffprobe*, and returns rich metadata
        including per-segment timing estimates.

        Args:
            script: Structured script dictionary with keys:
                - ``full_text`` (str): Complete narration text.
                - ``hook`` (str): Opening hook line.
                - ``body_lines`` (list[str]): Main body lines.
                - ``cliffhanger`` (str): Suspense / cliffhanger line.
                - ``cta`` (str): Call-to-action closing line.
            output_path: Filesystem path for the output MP3 file.

        Returns:
            dict with keys:
                - ``audio_path`` (str): Absolute path to the generated MP3.
                - ``duration_seconds`` (float): Actual audio duration.
                - ``segments`` (list[dict]): Per-line timing estimates,
                  each with ``text``, ``start``, and ``end`` (seconds).

        Raises:
            RuntimeError: If both Edge TTS and pyttsx3 fail.
        """
        full_text: str = script.get("full_text", "")
        if not full_text:
            # Build full text from individual sections if not provided.
            parts = [script.get("hook", "")]
            parts.extend(script.get("body_lines", []))
            parts.append(script.get("cliffhanger", ""))
            parts.append(script.get("cta", ""))
            full_text = " ".join(p for p in parts if p)

        if not full_text.strip():
            raise ValueError("Script contains no text to synthesise.")

        # Ensure output directory exists.
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

        # ── Attempt ElevenLabs (primary, if API key is set) ────────────────
        elevenlabs_success = False
        if getattr(Config, "ELEVENLABS_API_KEY", ""):
            try:
                logger.info("Attempting ElevenLabs TTS synthesis …")
                elevenlabs_success = self._generate_with_elevenlabs(full_text, output_path)
                if elevenlabs_success:
                    logger.info("ElevenLabs TTS synthesis succeeded → %s", output_path)
            except Exception as exc:
                logger.warning("ElevenLabs TTS failed (%s). Falling back to Edge TTS.", exc)

        # ── Attempt Edge TTS (secondary) ──────────────────────────────────
        if not elevenlabs_success:
            try:
                logger.info("Attempting Edge TTS synthesis …")
                self._generate_with_edge_tts(full_text, output_path)
                logger.info("Edge TTS synthesis succeeded → %s", output_path)
            except Exception as exc:
                logger.warning("Edge TTS failed (%s). Falling back to pyttsx3.", exc)
                try:
                    self._generate_with_pyttsx3(full_text, output_path)
                    logger.info("pyttsx3 synthesis succeeded → %s", output_path)
                except Exception as fallback_exc:
                    logger.error("pyttsx3 fallback also failed: %s", fallback_exc)
                    raise RuntimeError(
                        "All TTS engines failed. Ensure edge-tts or pyttsx3 is "
                        "installed and that an internet connection is available "
                        "for Edge TTS or ElevenLabs."
                    ) from fallback_exc

        # ── Measure actual duration ───────────────────────────────────────
        duration: float = self._get_audio_duration(output_path)

        # If ffprobe failed or returned 0, estimate from word count
        if duration <= 0:
            word_count = len(full_text.split())
            duration = word_count / self.WORDS_PER_SECOND
            logger.info("Using word-count duration estimate: %.1fs (%d words)", duration, word_count)

        # ── Estimate segment timings ──────────────────────────────────────
        segments: list[dict] = self._estimate_segments(script, duration)

        result: dict = {
            "audio_path": os.path.abspath(output_path),
            "duration_seconds": duration,
            "segments": segments,
        }
        logger.info(
            "Voiceover generated: %.2fs, %d segments",
            duration,
            len(segments),
        )
        return result

    # ── ElevenLabs backend ─────────────────────────────────────────────────

    def _generate_with_elevenlabs(self, text: str, output_path: str) -> bool:
        """Synthesise speech with the ElevenLabs API v1.

        Uses ``urllib.request`` (stdlib) so no extra dependencies are needed.

        Args:
            text:        Plain-text narration.
            output_path: Destination MP3 path.

        Returns:
            ``True`` on success, ``False`` on failure.
        """
        voice_id: str = getattr(Config, "ELEVENLABS_VOICE_ID", "ErXwobaYiN019PkySvjV")
        api_key: str = Config.ELEVENLABS_API_KEY

        url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {
            "xi-api-key": api_key,
            "Content-Type": "application/json",
        }
        payload = json.dumps({
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
            },
        }).encode("utf-8")

        req = urllib.request.Request(url, data=payload, headers=headers, method="POST")

        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                audio_bytes = resp.read()
                with open(output_path, "wb") as f:
                    f.write(audio_bytes)
            logger.info("ElevenLabs API returned %d bytes → %s", len(audio_bytes), output_path)
            return True
        except urllib.error.HTTPError as exc:
            logger.warning(
                "ElevenLabs HTTP error %d: %s", exc.code, exc.read().decode(errors="replace")[:300]
            )
            return False
        except Exception as exc:
            logger.warning("ElevenLabs request failed: %s", exc)
            return False

    # ── Edge TTS backend ──────────────────────────────────────────────────

    def _generate_with_edge_tts(self, text: str, output_path: str) -> None:
        """Synthesise speech with Microsoft Edge TTS (async, neural).

        Args:
            text:        Plain-text narration.
            output_path: Destination MP3 path.

        Raises:
            ImportError: If the ``edge_tts`` package is not installed.
            Exception:   Propagated from the Edge TTS communicate call.
        """
        try:
            import edge_tts  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ImportError(
                "edge-tts is not installed. Install via: pip install edge-tts"
            ) from exc

        async def _synthesise() -> None:
            communicate = edge_tts.Communicate(
                text=text,
                voice=self.voice,
                rate=self.rate,
            )
            await communicate.save(output_path)

        # Run the coroutine – handle the event-loop lifecycle safely.
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            # We're inside an existing event loop (e.g. Jupyter); create a
            # new loop in a thread to avoid "cannot run nested event loop".
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor() as pool:
                pool.submit(asyncio.run, _synthesise()).result()
        else:
            asyncio.run(_synthesise())

    # ── pyttsx3 fallback backend ──────────────────────────────────────────

    @staticmethod
    def _generate_with_pyttsx3(text: str, output_path: str) -> None:
        """Synthesise speech with the offline pyttsx3 engine.

        pyttsx3 outputs WAV by default; we save as WAV first and then
        convert to MP3 using ffmpeg if the target extension is ``.mp3``.

        Args:
            text:        Plain-text narration.
            output_path: Destination audio path.

        Raises:
            ImportError: If ``pyttsx3`` is not installed.
        """
        try:
            import pyttsx3  # type: ignore[import-untyped]
        except ImportError as exc:
            raise ImportError(
                "pyttsx3 is not installed. Install via: pip install pyttsx3"
            ) from exc

        engine = pyttsx3.init()
        engine.setProperty("rate", 170)  # slightly faster than default 150

        # If caller wants MP3, save as WAV first then transcode.
        if output_path.lower().endswith(".mp3"):
            wav_path = output_path.rsplit(".", 1)[0] + "_tmp.wav"
            engine.save_to_file(text, wav_path)
            engine.runAndWait()

            # Transcode WAV → MP3 via ffmpeg.
            try:
                subprocess.run(
                    [
                        Config.FFMPEG_BIN, "-y", "-i", wav_path,
                        "-codec:a", "libmp3lame", "-qscale:a", "2",
                        output_path,
                    ],
                    check=True,
                    capture_output=True,
                )
            finally:
                if os.path.exists(wav_path):
                    os.remove(wav_path)
        else:
            engine.save_to_file(text, output_path)
            engine.runAndWait()

    # ── Duration measurement ──────────────────────────────────────────────

    @staticmethod
    def _get_audio_duration(audio_path: str) -> float:
        """Return the duration of an audio file in seconds using *ffprobe*.

        Args:
            audio_path: Path to the audio file.

        Returns:
            Duration in seconds as a float.

        Raises:
            FileNotFoundError: If *ffprobe* is not on ``PATH``.
            RuntimeError:      If *ffprobe* returns an error or unparseable output.
        """
        if not os.path.isfile(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        cmd = [
            Config.FFPROBE_BIN,
            "-v", "quiet",
            "-print_format", "json",
            "-show_format",
            audio_path,
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True,
            )
            probe_data: dict = json.loads(result.stdout)
            duration_str: str = probe_data.get("format", {}).get("duration", "0")
            duration = float(duration_str)
            logger.debug("ffprobe duration for %s: %.3fs", audio_path, duration)
            return duration
        except FileNotFoundError:
            logger.warning(
                "ffprobe not found on PATH; falling back to word-count estimate."
            )
            return 0.0
        except (subprocess.CalledProcessError, json.JSONDecodeError, ValueError) as exc:
            logger.warning("ffprobe failed (%s); returning 0.0 duration.", exc)
            return 0.0

    # ── Segment timing estimation ─────────────────────────────────────────

    def _estimate_segments(
        self,
        script: dict,
        actual_duration: float = 0.0,
    ) -> list[dict[str, Any]]:
        """Estimate start/end times for each script section.

        Timing is based on word count at ``WORDS_PER_SECOND``.  If an
        ``actual_duration`` is provided (from ffprobe), the raw estimates
        are linearly scaled so that the total matches the real audio length.

        Args:
            script:          Structured script dict (see ``generate_voiceover``).
            actual_duration: Measured audio duration in seconds (0 to skip scaling).

        Returns:
            List of segment dicts: ``[{"text": str, "start": float, "end": float}]``
        """
        # Collect ordered lines.
        lines: list[str] = []
        if script.get("hook"):
            lines.append(script["hook"])
        for line in script.get("body_lines", []):
            if line:
                lines.append(line)
        if script.get("cliffhanger"):
            lines.append(script["cliffhanger"])
        if script.get("cta"):
            lines.append(script["cta"])

        if not lines:
            return []

        # Raw word-count-based durations.
        raw_durations: list[float] = []
        for line in lines:
            word_count = len(line.split())
            raw_durations.append(max(word_count / self.WORDS_PER_SECOND, 0.3))

        raw_total = sum(raw_durations)

        # Scale to actual audio duration if available.
        if actual_duration > 0 and raw_total > 0:
            scale_factor = actual_duration / raw_total
        else:
            scale_factor = 1.0

        segments: list[dict[str, Any]] = []
        cursor: float = 0.0
        for line, raw_dur in zip(lines, raw_durations):
            seg_dur = raw_dur * scale_factor
            segments.append({
                "text": line,
                "start": round(cursor, 3),
                "end": round(cursor + seg_dur, 3),
            })
            cursor += seg_dur

        logger.debug(
            "Estimated %d segments (total %.2fs, scale %.3f)",
            len(segments),
            cursor,
            scale_factor,
        )
        return segments
