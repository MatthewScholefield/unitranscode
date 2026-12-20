import wave

from array import array
from os.path import isfile
from pathlib import Path
from subprocess import run

import pytest

from unitranscode.transcoder import Transcoder


def test_edit(example_20s_wav_file: Path, temp_folder: Path):
    in_file = example_20s_wav_file
    transcoder = Transcoder()

    cuts = [(0.0, 1.0), (3.0, 4.5), (7.0, 10.0)]

    out_file = transcoder.edit(
        in_file, cuts, temp_folder.joinpath('output.wav')
    )

    assert isfile(out_file)

    out_file_duration = transcoder.info(out_file).duration_s
    expected_duration = sum([end - start for start, end in cuts])
    assert out_file_duration == pytest.approx(expected_duration, 0.1)


def test_extract_cuts(example_20s_wav_file: Path, temp_folder: Path):
    in_file = example_20s_wav_file
    transcoder = Transcoder()

    cuts = [(0.0, 1.0), (3.0, 4.5), (7.0, 10.0)]
    out_files = transcoder.extract_cuts(
        in_file, cuts, str(temp_folder.joinpath('out-%d.wav'))
    )

    assert transcoder.info(out_files[0]).duration_s == pytest.approx(1.0)
    assert transcoder.info(out_files[1]).duration_s == pytest.approx(1.5)
    assert transcoder.info(out_files[2]).duration_s == pytest.approx(3.0)


def test_transcode_wav(example_20s_wav_file: Path, temp_folder: Path):
    transcoder = Transcoder()
    out_file = transcoder.transcode(
        str(example_20s_wav_file),
        str(temp_folder.joinpath('output.wav')),
        audio_codec='pcm_s16le',
    )
    assert (
        transcoder.info(example_20s_wav_file).duration_s
        == transcoder.info(out_file).duration_s
    )


def make_two_track_file(path: Path, video=False):
    """A 4 second file whose first track sounds only in the first half and
    whose second, in another layout and rate, sounds only in the second"""
    run(
        [
            'ffmpeg', '-v', 'error', '-y',
            *['-f', 'lavfi', '-i', 'sine=f=440:r=44100:d=2,apad=whole_dur=4'],
            *['-f', 'lavfi', '-i', 'anullsrc=cl=stereo:r=48000:d=2'],
            *['-f', 'lavfi', '-i', 'sine=f=880:r=48000:d=2'],
            *(
                ['-f', 'lavfi', '-i', 'testsrc=s=64x64:r=10:d=4']
                if video
                else []
            ),
            '-filter_complex', '[2]aformat=channel_layouts=stereo[s];'
            '[1][s]concat=n=2:v=0:a=1[second]',
            *['-map', '0', '-map', '[second]'],
            *(['-map', '3', '-c:v', 'libx264'] if video else []),
            *['-c:a', 'aac'],
            str(path),
        ],
        check=True,
    )
    return path


def loudness_by_half(wav_path: Path):
    with wave.open(str(wav_path)) as wf:
        assert wf.getsampwidth() == 2
        samples = array('h', wf.readframes(wf.getnframes()))
    half = len(samples) // 2
    return [
        max(map(abs, samples[: half - 2000])),
        max(map(abs, samples[half + 2000 :])),
    ]


def test_transcode_mixes_every_track(temp_folder: Path):
    transcoder = Transcoder()
    in_file = make_two_track_file(temp_folder / 'two-tracks.mkv')
    assert len(transcoder.info(str(in_file)).audio_streams) == 2

    out_file = transcoder.transcode(
        str(in_file),
        str(temp_folder / 'out.wav'),
        audio_codec='pcm_s16le',
        channels=1,
    )

    info = transcoder.info(out_file)
    assert len(info.audio_streams) == 1
    assert info.duration_s == pytest.approx(4.0, abs=0.1)
    first_half, second_half = loudness_by_half(Path(out_file))
    assert first_half > 1000 and second_half > 1000


def test_transcode_video_keeps_picture_and_mixes_tracks(temp_folder: Path):
    transcoder = Transcoder()
    in_file = make_two_track_file(temp_folder / 'two-tracks.mp4', video=True)

    out_file = transcoder.transcode(
        str(in_file), str(temp_folder / 'out.mp4')
    )

    info = transcoder.info(out_file)
    assert len(info.video_streams) == 1
    assert len(info.audio_streams) == 1
