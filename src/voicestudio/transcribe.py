"""Print what is said in part of a recording, for a new speaker's voice transcript. src/run.py calls this.

    <python with faster-whisper> src/voicestudio/transcribe.py clip/new/new.mp4 --start 0 --end 12

Uses faster-whisper "small" on the CPU (VoiceStudio's Python has it). Check the text: OmniVoice clones best
when the transcript matches the audio exactly.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

from faster_whisper import WhisperModel


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('audio', type=Path)
    parser.add_argument('--start', type=float, default=0)
    parser.add_argument('--end', type=float)
    parser.add_argument('--model', default='small')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        part = Path(work) / 'part.wav'
        span = ['-t', str(args.end - args.start)] if args.end else []
        subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-ss', str(args.start), '-i', str(args.audio),
                        *span, '-vn', '-ac', '1', '-ar', '16000', str(part)], check=True)
        model = WhisperModel(args.model, device='cpu', compute_type='int8')
        segments, _ = model.transcribe(str(part), vad_filter=True)
        print(' '.join(segment.text.strip() for segment in segments).strip())


if __name__ == '__main__':
    main()
