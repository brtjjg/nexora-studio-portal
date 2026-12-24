"""Writes SRT subtitles, one sentence at a time."""
import re
from pathlib import Path


def _stamp(seconds):
    ms = int(round(seconds * 1000))
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{ms:03}"


class SubtitleEngine:
    def write_srt(self, scenes, output_path):
        scene_start = 0.0
        blocks = []
        for scene in scenes:
            duration = float(scene["duration_seconds"])
            spoken = float(scene.get("speech_seconds", duration))
            text = scene["narration"].replace("\n", " ").strip()
            sentences = re.split(r"(?<=[.!?])\s+", text)
            total = sum(len(s) for s in sentences)
            cursor = scene_start
            for sentence in sentences:
                end = cursor + spoken * len(sentence) / total
                blocks.append(f"{len(blocks) + 1}\n{_stamp(cursor)} --> {_stamp(end)}\n{sentence}\n")
                cursor = end
            scene_start += duration
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text("\n".join(blocks), encoding="utf-8")
        return str(output_path)
