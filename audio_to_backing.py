import librosa
import numpy as np

CHORD_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

# (akhiran nama, interval dari root, bobot nada, penalti kompleksitas)
# Penalti kecil membuat triad menang kalau bukti nada ke-4 lemah.
CHORD_TYPES = [
    ("",     [0, 4, 7],      [1.0, 0.8, 0.8],       0.00),
    ("m",    [0, 3, 7],      [1.0, 0.8, 0.8],       0.00),
    ("7",    [0, 4, 7, 10],  [1.0, 0.8, 0.8, 0.7],  0.03),
    ("maj7", [0, 4, 7, 11],  [1.0, 0.8, 0.8, 0.7],  0.03),
    ("m7",   [0, 3, 7, 10],  [1.0, 0.8, 0.8, 0.7],  0.03),
    ("sus4", [0, 5, 7],      [1.0, 0.8, 0.8],       0.04),
    ("sus2", [0, 2, 7],      [1.0, 0.8, 0.8],       0.04),
    ("dim",  [0, 3, 6],      [1.0, 0.8, 0.8],       0.06),
    ("aug",  [0, 4, 8],      [1.0, 0.8, 0.8],       0.06),
]

CHORD_TEMPLATES = {}
CHORD_PENALTY = {}

for i, root in enumerate(CHORD_NAMES):
    for suffix, intervals, weights, penalty in CHORD_TYPES:
        vec = np.zeros(12)
        for iv, w in zip(intervals, weights):
            vec[(i + iv) % 12] = w
        name = f"{root}{suffix}"
        CHORD_TEMPLATES[name] = vec / np.linalg.norm(vec)
        CHORD_PENALTY[name] = penalty

_LABELS = list(CHORD_TEMPLATES.keys())
_MATRIX = np.stack([CHORD_TEMPLATES[n] for n in _LABELS])          # (K, 12)
_PEN = np.array([CHORD_PENALTY[n] for n in _LABELS])               # (K,)


def _viterbi(scores, switch_cost):
    """Pilih urutan chord dengan skor total tertinggi; pindah chord kena biaya `switch_cost`."""
    n_bars, k = scores.shape
    dp = np.zeros((n_bars, k))
    back = np.zeros((n_bars, k), dtype=int)
    dp[0] = scores[0]
    for t in range(1, n_bars):
        best_prev = int(np.argmax(dp[t - 1]))
        stay = dp[t - 1]
        move = dp[t - 1, best_prev] - switch_cost
        use_move = move > stay
        dp[t] = np.where(use_move, move, stay) + scores[t]
        back[t] = np.where(use_move, best_prev, np.arange(k))
    path = [int(np.argmax(dp[-1]))]
    for t in range(n_bars - 1, 0, -1):
        path.append(int(back[t, path[-1]]))
    return path[::-1]


def detect_chords_from_audio(audio_path, beats_per_bar=4, default_bpm=120.0, switch_cost=0.06):
    y, sr = librosa.load(audio_path, sr=22050)
    y_harmonic, _ = librosa.effects.hpss(y)
    tempo, beat_frames = librosa.beat.beat_track(y=y_harmonic, sr=sr)
    bpm = float(np.atleast_1d(tempo)[0])

    if bpm <= 0 or len(beat_frames) < beats_per_bar:
        bpm = default_bpm
        duration = librosa.get_duration(y=y_harmonic, sr=sr)
        beat_times = np.arange(0, duration, 60.0 / bpm)
        beat_frames = librosa.time_to_frames(beat_times, sr=sr)

    chroma = librosa.feature.chroma_cqt(y=y_harmonic, sr=sr)
    # pad=False: jangan buat segmen tambahan (detik 0 -> ketukan pertama)
    # supaya pengelompokan 4 ketuk per bar tidak bergeser.
    beat_chroma = librosa.util.sync(chroma, beat_frames, aggregate=np.median, pad=False)

    num_beats = beat_chroma.shape[1]
    bar_scores = []
    silent = []
    for b in range(0, num_beats, beats_per_bar):
        bar_vec = np.mean(beat_chroma[:, b:b + beats_per_bar], axis=1)
        norm = np.linalg.norm(bar_vec)
        if norm == 0:
            silent.append(len(bar_scores))
            bar_scores.append(np.zeros(len(_LABELS)))
            continue
        bar_vec = bar_vec / norm
        bar_scores.append(_MATRIX @ bar_vec - _PEN)

    if not bar_scores:
        return [], round(bpm, 1)

    path = _viterbi(np.array(bar_scores), switch_cost)
    detected_chords = [_LABELS[i] for i in path]
    return detected_chords, round(bpm, 1)