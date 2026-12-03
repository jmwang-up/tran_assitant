"""Build regional MP3 libraries from the exam decks using eSpeak NG and LAME."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from translation_assistant.exam_vocabulary import get_word_card, vocabulary_words
from translation_assistant.exam_wordlists import EXAM_WORDS


def build_region(args, region, voice, words):
    synth = [args.espeak, "-v", voice, "-b", "1", "-s", "165", "-z", "--stdout"]
    if args.espeak_data_root:
        synth.append(f"--path={args.espeak_data_root}")
    encoder = [args.lame, "--silent", "--noreplaygain", "-m", "m", "-b", "24",
               "--resample", "22.05", "-t", "-", "-"]

    def render(word):
        text = get_word_card(word).lemma
        wave = subprocess.run([*synth, "--", text], capture_output=True, check=True).stdout
        if len(wave) < 1024 or not any(wave[45::2]):
            raise ValueError(f"No audible synthesis for {word!r} ({voice})")
        clip = subprocess.run(encoder, input=wave, capture_output=True, check=True).stdout
        if not clip.startswith(b"\xff\xf3") or len(clip) < 150:
            raise ValueError(f"Invalid MP3 for {word!r} ({voice})")
        return clip

    name = f"exam-audio-{region}.zip"
    # Write complete bundles before replacing a previous edition. Stable order and
    # fixed member timestamps make the output reproducible across worker counts.
    with TemporaryDirectory(dir=args.output_dir) as tmp:
        target = Path(tmp) / name
        with ZipFile(target, "w") as archive, ThreadPoolExecutor(args.jobs) as workers:
            for word, clip in zip(words, workers.map(render, words), strict=True):
                entry = ZipInfo(f"{word}.mp3")
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, clip)
        target.replace(args.output_dir / name)
    print(f"{name}: {len(words)} clips", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--espeak", default="espeak-ng")
    parser.add_argument("--espeak-data-root", type=Path)
    parser.add_argument("--lame", default="lame")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    words = sorted({word for exam in EXAM_WORDS for word in vocabulary_words(exam)})
    for region, voice in (("en_GB", "en-gb"), ("en_US", "en-us")):
        build_region(args, region, voice, words)


if __name__ == "__main__":
    main()
