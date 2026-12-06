import html
import inspect
import os
import random
import tempfile

import gradio as gr
import yaml

from audio_to_backing import detect_chords_from_audio
from generate_ustx import get_smooth_voicing

# ----------------------------------------------------------------------------
# Logika pembuatan proyek OpenUtau
# ----------------------------------------------------------------------------

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def note_name(midi_note):
    return f"{NOTE_NAMES[midi_note % 12]}{midi_note // 12 - 1}"


def compute_voicings(chords):
    """Hitung voicing [Low, Mid, High] tiap bar (sama persis dengan yang ditulis ke .ustx)."""
    result, prev = [], None
    for chord_str in chords:
        try:
            pitches = get_smooth_voicing(chord_str, prev)
        except Exception:
            pitches = prev if prev else [48, 55, 60]
        prev = pitches
        result.append(pitches)
    return result


def build_humanized_ustx(
    chords,
    lyric="a",
    tempo=110.0,
    humanize=True,
    singer_name="Namine Ritsu DiffSinger",
    output_file="studio_backing.ustx"
):
    ticks_per_bar = 1920
    track_names = ["Vocal Low", "Vocal Mid", "Vocal High"]
    pans = [0.0, -35.0, 35.0]
    volumes = [-1.5, -2.5, -3.0]
    vibrato_depths = [20, 28, 35]

    tracks = []
    voice_parts = []
    notes_per_track = [[], [], []]

    for bar_idx, pitches in enumerate(compute_voicings(chords)):
        base_pos = bar_idx * ticks_per_bar

        for t_idx in range(3):
            offset = random.randint(-15, 15) if (humanize and bar_idx > 0) else 0
            breath_gap = random.randint(25, 45) if humanize else 0

            pos = max(0, base_pos + offset)
            dur = max(240, ticks_per_bar - breath_gap - offset)

            notes_per_track[t_idx].append({
                "position": int(pos),
                "duration": int(dur),
                "tone": int(pitches[t_idx]),
                "lyric": lyric,
                "pitch": {"data": [{"x": -40, "y": 0}, {"x": 40, "y": 0}], "snap_first": True},
                "vibrato": {
                    "length": 65,
                    "period": 170 + (t_idx * 8),
                    "depth": vibrato_depths[t_idx],
                    "in": 20,
                    "out": 20,
                    "shift": 0,
                    "drift": 0
                }
            })

    for t_idx in range(3):
        tracks.append({
            "singer": singer_name,
            "phonemizer": "OpenUtau.Core.DiffSinger.DiffSingerPhonemizer",
            "renderer_settings": {"renderer": "DIFFS"},
            "track_name": track_names[t_idx],
            "track_color": ["Blue", "Green", "Pink"][t_idx],
            "mute": False,
            "solo": False,
            "volume": volumes[t_idx],
            "pan": pans[t_idx]
        })

        voice_parts.append({
            "name": f"{track_names[t_idx]} Part",
            "comment": "",
            "track_no": t_idx,
            "position": 0,
            "notes": notes_per_track[t_idx],
            "curves": []
        })

    ustx_data = {
        "name": "AI Backing Vocal Studio",
        "comment": "Generated with Smart Voice Leading & Humanization",
        "output_dir": "Vocal",
        "cache_dir": "UCache",
        "ustx_version": "0.6",
        "resolution": 480,
        "bpm": float(tempo),
        "beat_per_bar": 4,
        "beat_unit": 4,
        "expressions": {},
        "exp_selectors": ["dyn", "pitd", "clr", "eng", "vel"],
        "exp_primary": 0,
        "exp_secondary": 1,
        "key": 0,
        "time_signatures": [{"bar_position": 0, "beat_per_bar": 4, "beat_unit": 4}],
        "tempos": [{"position": 0, "bpm": float(tempo)}],
        "tracks": tracks,
        "voice_parts": voice_parts,
        "wave_parts": []
    }

    with open(output_file, "w", encoding="utf-8") as f:
        yaml.dump(ustx_data, f, sort_keys=False, allow_unicode=True)

    return output_file


# ----------------------------------------------------------------------------
# Tampilan hasil (HTML)
# ----------------------------------------------------------------------------

def render_result_html(chords, tempo, source_label):
    voicings = compute_voicings(chords)
    cards = []
    for i, (chord, v) in enumerate(zip(chords, voicings), start=1):
        cards.append(
            f'<div class="bar-card">'
            f'<div class="bar-num">BAR {i}</div>'
            f'<div class="bar-chord">{html.escape(chord)}</div>'
            f'<div class="voice v-high"><span>High</span><b>{note_name(v[2])}</b></div>'
            f'<div class="voice v-mid"><span>Mid</span><b>{note_name(v[1])}</b></div>'
            f'<div class="voice v-low"><span>Low</span><b>{note_name(v[0])}</b></div>'
            f'</div>'
        )
    return (
        '<div class="result-wrap">'
        '<div class="result-head">'
        '<span class="ok-dot"></span>'
        f'<div><div class="result-title">Harmoni siap · {len(chords)} bar · {float(tempo):g} BPM</div>'
        f'<div class="result-sub">{html.escape(source_label)}</div></div>'
        '</div>'
        f'<div class="bar-grid">{"".join(cards)}</div>'
        '<div class="next-steps">Unduh file di bawah, lalu buka di OpenUtau '
        '(<b>File → Open</b>) &rarr; tekan <b>Play</b> &rarr; <b>File → Export Audio</b>.</div>'
        '</div>'
    )


def render_error_html(message):
    return f'<div class="error-box">⚠️ {html.escape(message)}</div>'


def generate_from_text(chord_text, lyric, tempo, humanize, singer_name):
    chords = [c.strip() for c in chord_text.replace(",", " ").split() if c.strip()]
    if not chords:
        return None, render_error_html("Masukkan minimal satu chord (contoh: C Am F G).")

    out_path = os.path.join(tempfile.gettempdir(), "backing_dari_teks.ustx")
    build_humanized_ustx(chords, lyric=lyric, tempo=tempo, humanize=humanize, singer_name=singer_name, output_file=out_path)
    return out_path, render_result_html(chords, tempo, "Dibuat dari progresi chord yang Anda ketik")


def generate_from_audio(audio_file, lyric, humanize, singer_name):
    if audio_file is None:
        return None, render_error_html("Unggah file audio (.wav atau .mp3) terlebih dahulu.")

    try:
        chords, detected_bpm = detect_chords_from_audio(audio_file)
    except Exception as e:
        return None, render_error_html(f"Gagal menganalisis audio: {e}")

    if not chords:
        return None, render_error_html("Tidak ada chord yang terdeteksi. Audio mungkin terlalu pendek atau kosong.")

    out_path = os.path.join(tempfile.gettempdir(), "backing_dari_audio.ustx")
    build_humanized_ustx(chords, lyric=lyric, tempo=detected_bpm, humanize=humanize, singer_name=singer_name, output_file=out_path)
    return out_path, render_result_html(chords, detected_bpm, "Chord & tempo terdeteksi otomatis dari audio")


# ----------------------------------------------------------------------------
# Tema & CSS
# ----------------------------------------------------------------------------

THEME = gr.themes.Base(
    primary_hue="violet",
    secondary_hue="pink",
    neutral_hue="slate",
    radius_size=gr.themes.sizes.radius_lg,
    font=[gr.themes.GoogleFont("Inter"), "ui-sans-serif", "system-ui", "sans-serif"],
)

CSS = """
:root, .gradio-container, .dark {
  --c-low: #4f9dff;
  --c-mid: #34d399;
  --c-high: #f472b6;
  --bg: #0a0a12;
  --card: rgba(255,255,255,0.045);
  --card-border: rgba(255,255,255,0.09);
  --muted: #9aa0b4;

  --body-background-fill: var(--bg);
  --body-text-color: #eef0f8;
  --body-text-color-subdued: var(--muted);
  --block-background-fill: transparent;
  --block-border-color: var(--card-border);
  --block-label-background-fill: transparent;
  --block-label-text-color: #c9cde0;
  --block-title-text-color: #c9cde0;
  --input-background-fill: rgba(255,255,255,0.05);
  --input-background-fill-focus: rgba(255,255,255,0.08);
  --input-border-color: rgba(255,255,255,0.12);
  --input-border-color-focus: #8b5cf6;
  --border-color-primary: var(--card-border);
  --background-fill-primary: transparent;
  --background-fill-secondary: rgba(255,255,255,0.04);
  --panel-background-fill: transparent;
  --checkbox-background-color: rgba(255,255,255,0.06);
  --checkbox-border-color: rgba(255,255,255,0.25);
  --checkbox-label-background-fill: transparent;
  --checkbox-label-background-fill-hover: transparent;
  --checkbox-label-background-fill-selected: transparent;
  --checkbox-label-text-color: #e5e7f2;
}

html, body, gradio-app, .gradio-container, .app, .main, .wrap {
  background:
    radial-gradient(900px 520px at 12% -8%, rgba(139,92,246,0.28), transparent 60%),
    radial-gradient(800px 500px at 95% 0%, rgba(244,114,182,0.20), transparent 60%),
    radial-gradient(700px 520px at 50% 110%, rgba(79,157,255,0.14), transparent 60%),
    var(--bg) !important;
  background-attachment: fixed !important;
  color: #eef0f8;
}
html, body { margin: 0 !important; min-height: 100vh; width: 100%; }
.gradio-container {
  width: 100% !important; max-width: none !important; min-height: 100vh;
  margin: 0 !important; padding: 8px clamp(14px, 4vw, 72px) 28px !important;
  box-sizing: border-box;
}
.gradio-container > .main, .gradio-container .main, .gradio-container .contain { max-width: none !important; }
footer { opacity: .55; }

/* ---------- Hero ---------- */
.hero { padding: 38px 8px 10px; text-align: center; }
.hero .badge {
  display: inline-block; padding: 5px 14px; border-radius: 999px; font-size: 12px; letter-spacing: .08em;
  text-transform: uppercase; color: #d9ccff; border: 1px solid rgba(167,139,250,.4);
  background: rgba(139,92,246,.14);
}
.hero h1 {
  margin: 16px 0 8px; font-size: clamp(30px, 5vw, 50px); line-height: 1.08; font-weight: 800; letter-spacing: -.02em;
  background: linear-gradient(92deg, #a78bfa 0%, #f472b6 55%, #fbbf77 100%);
  -webkit-background-clip: text; background-clip: text; color: transparent;
}
.hero p { margin: 0 auto; max-width: 640px; color: var(--muted); font-size: 16px; line-height: 1.6; }
.chips { display: flex; gap: 10px; justify-content: center; margin: 20px 0 6px; flex-wrap: wrap; }
.chip { display: inline-flex; align-items: center; gap: 8px; padding: 7px 14px; border-radius: 999px;
  font-size: 13px; font-weight: 600; border: 1px solid var(--card-border); background: var(--card); }
.chip i { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
.chip.low i { background: var(--c-low); box-shadow: 0 0 10px var(--c-low); }
.chip.mid i { background: var(--c-mid); box-shadow: 0 0 10px var(--c-mid); }
.chip.high i { background: var(--c-high); box-shadow: 0 0 10px var(--c-high); }

.steps { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin: 22px 0 6px; }
.step { padding: 14px 16px; border-radius: 16px; border: 1px solid var(--card-border); background: var(--card); text-align: left; }
.step b.n { display: inline-grid; place-items: center; width: 24px; height: 24px; border-radius: 8px; margin-right: 8px;
  font-size: 13px; background: linear-gradient(135deg, #8b5cf6, #ec4899); color: #fff; }
.step b.t { font-size: 14px; }
.step span { display: block; margin-top: 6px; font-size: 13px; color: var(--muted); line-height: 1.5; }
@media (max-width: 760px) {
  .stack-row { flex-wrap: wrap !important; }
  .stack-row > *, .stack-row .form > * { min-width: 100% !important; flex: 1 1 100% !important; }
  .stack-row .form { flex-wrap: wrap !important; }
  .preset-row { flex-wrap: wrap !important; }
  .preset-row > * { min-width: calc(50% - 8px) !important; flex: 1 1 calc(50% - 8px) !important; }
  .card { padding: 12px 12px !important; border-radius: 16px !important; }
  .hero h1 { font-size: 28px; }
  .steps { grid-template-columns: 1fr; }
  .hero { padding-top: 22px; }
  .bar-grid { grid-template-columns: repeat(auto-fill, minmax(104px, 1fr)); }
  .info-grid { grid-template-columns: 1fr !important; }
}

/* ---------- Kartu ---------- */
.card { border: 1px solid var(--card-border) !important; background: var(--card) !important;
  border-radius: 20px !important; padding: 16px 18px !important; }
.section-title { font-size: 12px; letter-spacing: .1em; text-transform: uppercase; color: #b8a8ff; font-weight: 700; margin: 0 0 4px; }

.card, .card > *, .card .block, .card .form, .card .styler, .card .gap, .card .row, .card .column, .card .wrap {
  background: transparent !important; box-shadow: none !important;
}
.card .block, .card .form, .card .styler { border: none !important; }
.card input:not([type="checkbox"]):not([type="range"]), .card textarea, .card select {
  background: rgba(255,255,255,0.06) !important;
}
.card input[type="checkbox"]:checked { background-color: #8b5cf6 !important; border-color: #8b5cf6 !important; }
.card .preset, .card button.preset { background: rgba(255,255,255,0.06) !important; }
.card > .block { padding: 4px 2px !important; }
.card .card { border: none !important; padding: 0 !important; }

/* ---------- Dropdown ---------- */
.card .wrap-inner {
  background: rgba(255,255,255,0.06) !important; border: 1px solid rgba(255,255,255,0.10) !important;
  border-radius: 12px !important; min-height: 42px; padding: 0 12px !important; align-items: center;
}
.card .wrap-inner:focus-within { border-color: #8b5cf6 !important; box-shadow: 0 0 0 3px rgba(139,92,246,.25) !important; }
.card .secondary-wrap { height: auto !important; }
.card .wrap-inner .secondary-wrap input:not([type="x"]):not([type="y"]) { background: transparent !important; height: 32px !important; font-size: 15px !important; padding: 0 !important; }
ul.options, ul[role="listbox"] {
  background: #15151f !important; border: 1px solid rgba(255,255,255,0.14) !important; border-radius: 12px !important;
  box-shadow: 0 18px 40px -8px rgba(0,0,0,.7) !important; z-index: 9999 !important; padding: 6px !important;
  max-height: 260px !important; overflow-y: auto !important;
}
ul.options li, ul[role="listbox"] li { border-radius: 8px !important; color: #e8eaf6 !important; padding: 8px 10px !important; }
ul.options li:hover, ul.options li.active, ul[role="listbox"] li:hover, ul[role="listbox"] li.active {
  background: rgba(139,92,246,.28) !important;
}
ul.options li.selected, ul[role="listbox"] li.selected { color: #c4b5fd !important; font-weight: 700; }

/* ---------- Tab ---------- */
.tab-nav, .tabs > div:first-child { border-bottom: 1px solid var(--card-border) !important; }
button[role="tab"] { font-weight: 600 !important; color: var(--muted) !important; border: none !important; }
button[role="tab"][aria-selected="true"] { color: #fff !important; border-bottom: 2px solid #a78bfa !important; }

/* ---------- Tombol ---------- */
button.primary, .gr-button-primary, button.lg.primary {
  background: linear-gradient(92deg, #7c3aed 0%, #db2777 100%) !important; border: none !important; color: #fff !important;
  font-weight: 700 !important; letter-spacing: .01em; border-radius: 14px !important; padding: 14px 18px !important;
  box-shadow: 0 10px 30px -10px rgba(168,85,247,.7); transition: transform .15s ease, box-shadow .15s ease, filter .15s ease;
}
button.primary:hover { transform: translateY(-1px); filter: brightness(1.08); box-shadow: 0 14px 34px -10px rgba(236,72,153,.75); }
.preset button, button.preset {
  background: rgba(255,255,255,0.06) !important; border: 1px solid var(--card-border) !important; color: #dcdff0 !important;
  border-radius: 999px !important; font-size: 13px !important; padding: 6px 14px !important; min-width: 0 !important;
}
.preset button:hover { border-color: #a78bfa !important; background: rgba(139,92,246,.18) !important; }

/* ---------- Hasil ---------- */
.result-wrap { border: 1px solid var(--card-border); background: var(--card); border-radius: 20px; padding: 18px; }
.result-head { display: flex; gap: 12px; align-items: center; margin-bottom: 14px; }
.ok-dot { width: 12px; height: 12px; border-radius: 50%; background: #34d399; box-shadow: 0 0 0 5px rgba(52,211,153,.18), 0 0 18px #34d399; }
.result-title { font-weight: 700; font-size: 16px; }
.result-sub { font-size: 13px; color: var(--muted); margin-top: 2px; }
.bar-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 10px; }
.bar-card { padding: 12px; border-radius: 14px; border: 1px solid var(--card-border); background: rgba(255,255,255,.035); }
.bar-num { font-size: 10px; letter-spacing: .12em; color: var(--muted); }
.bar-chord { font-size: 22px; font-weight: 800; margin: 2px 0 10px; }
.voice { display: flex; justify-content: space-between; align-items: center; padding: 5px 9px; margin-top: 5px;
  border-radius: 9px; font-size: 12px; border-left: 3px solid; background: rgba(255,255,255,.04); }
.voice span { color: var(--muted); }
.voice b { font-variant-numeric: tabular-nums; }
.v-high { border-color: var(--c-high); } .v-high b { color: var(--c-high); }
.v-mid  { border-color: var(--c-mid);  } .v-mid b  { color: var(--c-mid); }
.v-low  { border-color: var(--c-low);  } .v-low b  { color: var(--c-low); }
.next-steps { margin-top: 14px; font-size: 13px; color: var(--muted); line-height: 1.6; }
.next-steps b { color: #e6e8f5; }
.error-box { padding: 14px 16px; border-radius: 14px; border: 1px solid rgba(248,113,113,.45);
  background: rgba(248,113,113,.10); color: #fecaca; font-size: 14px; }
.hint { font-size: 12.5px; color: var(--muted); line-height: 1.6; }
.hint code { background: rgba(255,255,255,.08); padding: 1px 6px; border-radius: 6px; color: #e6e8f5; }

/* ---------- Tab Informasi & Panduan ---------- */
.info-section { margin-bottom: 18px; border: 1px solid var(--card-border); background: var(--card); border-radius: 20px; padding: 20px 22px; }
.info-section h2 { margin: 0 0 10px; font-size: 18px; font-weight: 700; color: #f3f4fc; display: flex; align-items: center; gap: 8px; }
.info-section h3 { margin: 14px 0 6px; font-size: 14px; font-weight: 700; color: #c4b5fd; }
.info-section p, .info-section li { font-size: 13.5px; color: #cbd0e4; line-height: 1.65; }
.info-section ul, .info-section ol { margin: 6px 0 10px; padding-left: 20px; }
.info-section li { margin-bottom: 6px; }
.info-section code { background: rgba(255,255,255,.09); padding: 2px 7px; border-radius: 6px; color: #f472b6; font-size: 12.5px; }
.info-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin-top: 10px; }
.info-box { padding: 14px 16px; border-radius: 14px; border: 1px solid var(--card-border); background: rgba(255,255,255,.025); }
.info-box b.tag { display: inline-block; font-size: 11px; text-transform: uppercase; letter-spacing: .08em;
  padding: 2px 8px; border-radius: 6px; background: rgba(139,92,246,.22); color: #d8b4fe; margin-bottom: 6px; }
.info-table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 13px; }
.info-table th, .info-table td { text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--card-border); }
.info-table th { color: #b8a8ff; font-size: 11.5px; text-transform: uppercase; letter-spacing: .07em; background: rgba(255,255,255,.03); }
.info-table td { color: #d5d9eb; }
"""

FORCE_DARK_JS = "() => { document.body.classList.add('dark'); }"

HERO_HTML = """
<div class="hero">
  <span class="badge">DiffSinger &times; OpenUtau</span>
  <h1>AI Backing Vocal Generator</h1>
  <p>Ubah progresi chord atau rekaman lagu menjadi tiga lapis harmoni vokal
     yang siap dirender di OpenUtau.</p>
  <div class="chips">
    <span class="chip high"><i></i>Vocal High</span>
    <span class="chip mid"><i></i>Vocal Mid</span>
    <span class="chip low"><i></i>Vocal Low</span>
  </div>
  <div class="steps">
    <div class="step"><b class="n">1</b><b class="t">Pilih sumber</b>
      <span>Ketik chord, atau unggah lagu .wav / .mp3.</span></div>
    <div class="step"><b class="n">2</b><b class="t">Generate .ustx</b>
      <span>Nada tiga suara disusun dengan voice leading yang halus.</span></div>
    <div class="step"><b class="n">3</b><b class="t">Render di OpenUtau</b>
      <span>Buka file, tekan Play, lalu Export Audio.</span></div>
  </div>
</div>
"""

CHORD_HINT = (
    '<div class="hint">Dukungan chord: mayor <code>C</code>, minor <code>Am</code>, <code>G7</code>, '
    '<code>Cmaj7</code>, <code>Am7</code>, <code>sus2</code>, <code>sus4</code>, <code>dim</code>, <code>aug</code>. '
    'Bemol ditulis <code>Bb</code>, kres <code>F#</code>.</div>'
)

INFO_HTML = """
<div class="info-container">

  <div class="info-section">
    <h2>✨ Apa yang Membuat Alat Ini Berbeda dari yang Lain?</h2>
    <div class="info-grid">
      <div class="info-box">
        <b class="tag">Teori Musik & Voice Leading</b>
        <p>Harmonizer biasa hanya menggeser nada secara paralel (+3/+5 semitone) sehingga terdengar kaku. Sistem ini menghitung inversi terdekat antar-bar, mempertahankan nada <i>terts</i> & <i>septim</i> pada chord kompleks, dan mencegah benturan 1 semitone.</p>
      </div>
      <div class="info-box">
        <b class="tag">Viterbi Audio Chord Tracker</b>
        <p>Menggunakan pemisahan harmonik-perkusi (<code>HPSS</code>) dan algoritma <b>Viterbi Decoding</b> dengan penalti perpindahan chord agar deteksi harmoni dari rekaman audio tetap stabil dan tidak melompat-lompat karena noise.</p>
      </div>
      <div class="info-box">
        <b class="tag">Editable Native .USTX Project</b>
        <p>Output berupa proyek asli OpenUtau dengan 3 trek terpisah (<i>Low, Mid, High</i>), panning otomatis, dan vibrato. Kamu bisa mengedit not satu per satu sebelum merender ke audio akhir.</p>
      </div>
      <div class="info-box">
        <b class="tag">100% Lokal & Tanpa Batas</b>
        <p>Seluruh proses analisis sinyal dan sintesis vokal AI berjalan offline di laptopmu. Tanpa langganan cloud, tanpa watermark, dan aman untuk lagu demo yang belum dirilis.</p>
      </div>
    </div>
  </div>

  <div class="info-section">
    <h2>🎛️ Penjelasan Lengkap Parameter & Pengaturan</h2>
    <table class="info-table">
      <thead>
        <tr>
          <th>Parameter</th>
          <th>Fungsi & Cara Kerja</th>
          <th>Rekomendasi Pengaturan</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><b>Nama Voicebank</b></td>
          <td>Menentukan penyanyi AI yang otomatis dimuat pada ke-3 trek di OpenUtau. Harus persis sama dengan nama di menu <i>Tools → Singers...</i> OpenUtau.</td>
          <td><code>Namine Ritsu DiffSinger</code></td>
        </tr>
        <tr>
          <td><b>Vokal Harmoni</b></td>
          <td>Suku kata/fonem yang dinyanyikan sepanjang bar. Huruf Latin (<code>a, u, o, e, i</code>) maupun Hiragana (<code>あ, い, う, え, お</code>) didukung oleh phonemizer DiffSinger.</td>
          <td><code>a</code> atau <code>u</code> (untuk pad lembut), gunakan Hiragana jika voicebank Jepang tidak berbunyi.</td>
        </tr>
        <tr>
          <td><b>Humanization</b></td>
          <td>Memberi variasi awal masuk nada (<i>micro-timing</i> acak <code>-15</code> s.d. <code>+15</code> ticks) dan celah napas tipis (<code>25–45</code> ticks) di akhir setiap bar agar suara 3 lapis tidak terdengar robotik.</td>
          <td><b>Aktif (Centang)</b> untuk hasil vokal alami; matikan jika ingin ketukan kuantisasi ketat.</td>
        </tr>
        <tr>
          <td><b>Tempo (BPM)</b></td>
          <td>Kecepatan ketukan lagu dalam <i>Beats Per Minute</i>. Standar proyek menggunakan birama <b>4/4</b> (1 bar = 4 ketuk = 1920 ticks pada resolusi 480 PPQ).</td>
          <td>Balada: <code>65–85 BPM</code><br>Pop Standar: <code>95–125 BPM</code><br>Upbeat/Rock: <code>130–170 BPM</code></td>
        </tr>
        <tr>
          <td><b>Arsitektur 3 Trek</b></td>
          <td>Otomatis membagi frekuensi & ruang stereo: <b>Vocal Low</b> (Pan <code>0</code> Center, Vol <code>-1.5 dB</code>), <b>Vocal Mid</b> (Pan <code>-35</code> Kiri, Vol <code>-2.5 dB</code>), <b>Vocal High</b> (Pan <code>+35</code> Kanan, Vol <code>-3.0 dB</code>).</td>
          <td>Sudah seimbang untuk langsung diekspor ke DAW (Cakewalk, FL Studio, Ableton, dll).</td>
        </tr>
      </tbody>
    </table>
  </div>

  <div class="info-section">
    <h2>🎧 Panduan Menambahkan Lagu / File Audio (Mode Audio)</h2>
    <p>Agar deteksi tempo dan progresi chord dari file audio (<code>.wav</code> atau <code>.mp3</code>) bekerja dengan akurasi maksimal, ikuti panduan berikut:</p>
    <ol>
      <li><b>Gunakan Trek Instrumen Harmonik yang Jelas:</b> Unggah rekaman gitar akustik/elektrik, piano, keyboard, atau <i>backing track</i> tanpa distorsi berat. Jika kamu memiliki proyek di DAW (seperti Cakewalk), <i>solo</i>-kan trek gitar/piano lalu ekspor ke <code>.wav</code> sebelum diunggah ke sini.</li>
      <li><b>Perhatikan Aturan 1 Bar = 1 Chord:</b> Sistem membagi audio per 4 ketukan (1 bar) dan memilih 1 chord dominan di setiap bar. Jika lagu aslimu berganti chord setiap setengah bar (2 ketuk), salin daftar chord hasil deteksi ke tab <b>🎹 Teks Chord</b> untuk disesuaikan.</li>
      <li><b>Penanganan Audio Tanpa Ketukan Drum (Ambient / Petikan Pelan):</b> Jika audio tidak memiliki hentakan perkusi yang terbaca oleh beat tracker, sistem otomatis menggunakan tempo cadangan <code>120.0 BPM</code>. Kamu bisa menyesuaikan BPM sebenarnya langsung di OpenUtau setelah file dibuka.</li>
      <li><b>Pemotongan Bagian Awal (Trim Silence):</b> Pastikan file audio dimulai tepat pada ketukan pertama (Bar 1 Beat 1) tanpa jeda hening panjang di awal file agar pengelompokan 4 ketuk per bar tidak bergeser.</li>
    </ol>
  </div>

  <div class="info-section">
    <h2>🎹 Panduan Input Teks Chord & Daftar Simbol yang Didukung</h2>
    <p>Pada tab <b>🎹 Teks Chord</b>, setiap chord yang dipisahkan spasi atau koma mewakili <b>1 bar penuh (4 ketuk)</b>. Contoh: <code>C G Am F</code> akan menghasilkan 4 bar harmoni.</p>
    <table class="info-table">
      <thead>
        <tr>
          <th>Jenis Chord</th>
          <th>Format Penulisan</th>
          <th>Contoh Penggunaan</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><b>Mayor & Minor Dasar</b></td>
          <td>Huruf kapital root + <code>m</code> untuk minor</td>
          <td><code>C</code>, <code>G</code>, <code>Am</code>, <code>Em</code>, <code>Dm</code></td>
        </tr>
        <tr>
          <td><b>Kres (#) & Bemol (b)</b></td>
          <td>Gunakan <code>#</code> atau <code>b</code> setelah huruf root</td>
          <td><code>F#m</code>, <code>C#m</code>, <code>Bb</code>, <code>Eb</code>, <code>Abmaj7</code></td>
        </tr>
        <tr>
          <td><b>Chord Septim (7th)</b></td>
          <td><code>7</code> (Dominant), <code>maj7</code> (Major 7), <code>m7</code> (Minor 7)</td>
          <td><code>G7</code>, <code>Cmaj7</code>, <code>Dm7</code>, <code>Am7</code></td>
        </tr>
        <tr>
          <td><b>Suspended & Simetris</b></td>
          <td><code>sus2</code>, <code>sus4</code>, <code>dim</code>, <code>aug</code></td>
          <td><code>Dsus4</code>, <code>Csus2</code>, <code>Bdim</code>, <code>Caug</code></td>
        </tr>
      </tbody>
    </table>
    <p style="margin-top:10px;"><i>Catatan teori musik:</i> Untuk chord 4 nada (<code>7</code>, <code>maj7</code>, <code>m7</code>), algoritma otomatis memprioritaskan nada <b>Root, Terts (ke-3), dan Septim (ke-7)</b> agar karakter jazz/pop tetap terasa dalam 3 suara vokal.</p>
  </div>

  <div class="info-section">
    <h2>🚀 Alur Kerja Lengkap: Dari Aplikasi Ini ke DAW (Cakewalk / FL Studio)</h2>
    <ol>
      <li><b>Generate Proyek:</b> Pilih tab <b>🎹 Teks Chord</b> atau <b>🎧 File Audio</b>, atur vokal & BPM, lalu klik tombol <b>Generate</b>. Periksa kartu nada per bar (High, Mid, Low) yang muncul di layar.</li>
      <li><b>Unduh File <code>.ustx</code>:</b> Klik tautan unduhan di bagian bawah untuk menyimpan file proyek OpenUtau.</li>
      <li><b>Buka di OpenUtau:</b> Jalankan OpenUtau → klik <b>File → Open...</b> → pilih file <code>.ustx</code> tadi. Ketiga trek vokal, penyanyi, dan lirik sudah terpasang otomatis.</li>
      <li><b>Render & Preview:</b> Tekan <b>Spasi</b> di OpenUtau dan tunggu beberapa detik hingga status <i>"Waiting rendering..."</i> selesai menghitung suara AI DiffSinger.</li>
      <li><b>Ekspor ke Audio Studio:</b> Klik <b>File → Export Audio → Mixdown</b> (untuk gabungan stereo langsung) atau <b>Export Tracks</b> (jika ingin me-mixing trek Low, Mid, High secara terpisah di DAW dengan tambahan reverb/EQ).</li>
    </ol>
  </div>

  <div class="info-section">
    <h2>🛠️ Pemecahan Masalah (Troubleshooting)</h2>
    <ul>
      <li><b>Suara tidak keluar saat diputar di OpenUtau:</b> Pastikan nama di kolom <i>Nama voicebank di OpenUtau</i> sama persis dengan nama yang tercantum di menu <b>Tools → Singers...</b> OpenUtau. Jika huruf Latin <code>a</code> tidak berbunyi pada voicebank tertentu, ubah <i>Vokal harmoni</i> ke Hiragana <code>あ</code>.</li>
      <li><b>Deteksi chord dari audio meleset:</b> Rekaman dengan vokal utama yang terlalu keras atau efek distorsi berat dapat mengaburkan frekuensi harmonik. Gunakan trek instrumen bersih atau salin hasil deteksi chord ke tab <b>🎹 Teks Chord</b> lalu koreksi manual bar yang meleset.</li>
      <li><b>Ingin mengulang chord yang sama selama 2 bar:</b> Tulis ulang nama chord-nya dua kali, misalnya <code>C C Am Am F G C C</code> (total 8 bar).</li>
    </ul>
  </div>

</div>
"""

PRESETS = [
    ("Pop", "C G Am F"),
    ("Balada", "C Am F G"),
    ("Jazzy", "Dm7 G7 Cmaj7 Fmaj7"),
    ("Sendu", "Am F C G"),
    ("Dreamy", "Fmaj7 Em7 Dm7 Cmaj7"),
]


# ----------------------------------------------------------------------------
# Antarmuka
# ----------------------------------------------------------------------------

_LAUNCH_TAKES_STYLE = "css" in inspect.signature(gr.Blocks.launch).parameters
_STYLE = dict(theme=THEME, css=CSS, js=FORCE_DARK_JS)
BLOCKS_KWARGS = {} if _LAUNCH_TAKES_STYLE else _STYLE
LAUNCH_KWARGS = _STYLE if _LAUNCH_TAKES_STYLE else {}

with gr.Blocks(title="AI Backing Vocal Generator", **BLOCKS_KWARGS) as demo:
    gr.HTML(HERO_HTML)

    with gr.Group(elem_classes="card"):
        gr.HTML('<div class="section-title">Pengaturan suara</div>')
        with gr.Row(elem_classes="stack-row"):
            singer_input = gr.Textbox(value="Namine Ritsu DiffSinger", label="Nama voicebank di OpenUtau", scale=3)
            lyric_input = gr.Dropdown(
                choices=["a", "u", "o", "e", "i", "あ", "い", "う", "え", "お"],
                value="a",
                label="Vokal harmoni",
                info="Coba hiragana jika 'a' tidak berbunyi",
                scale=2,
            )
            humanize_check = gr.Checkbox(value=True, label="Humanization", info="Micro-timing & celah napas", scale=2)

    with gr.Tabs():
        with gr.Tab("🎹 Teks Chord"):
            with gr.Group(elem_classes="card"):
                chord_box = gr.Textbox(
                    value="C G Am F",
                    label="Progresi chord (satu chord per bar, pisahkan dengan spasi)",
                    placeholder="Contoh: C Em Am7 Fmaj7 G7 Bbsus4 Ddim",
                )
                with gr.Row(elem_classes="preset-row"):
                    preset_buttons = [gr.Button(f"{name} · {chords}", elem_classes="preset", size="sm") for name, chords in PRESETS]
                gr.HTML(CHORD_HINT)
                bpm_slider = gr.Slider(minimum=60, maximum=200, value=110, step=1, label="Tempo (BPM)")
            btn_text = gr.Button("✨  Generate File .USTX", variant="primary", size="lg")
            out_html_text = gr.HTML()
            out_file_text = gr.File(label="Unduh proyek OpenUtau (.ustx)")

            for (name, chords), btn in zip(PRESETS, preset_buttons):
                btn.click(fn=lambda c=chords: c, outputs=chord_box)

            btn_text.click(
                fn=generate_from_text,
                inputs=[chord_box, lyric_input, bpm_slider, humanize_check, singer_input],
                outputs=[out_file_text, out_html_text],
            )

        with gr.Tab("🎧 File Audio"):
            with gr.Group(elem_classes="card"):
                audio_box = gr.Audio(type="filepath", label="Unggah rekaman gitar / piano / lagu (.wav, .mp3)")
                gr.HTML('<div class="hint">Tempo dan chord dideteksi otomatis. Hasil terbaik dari instrumen harmonik yang jelas '
                        '(gitar, piano). Jika ada chord yang meleset, salin hasilnya ke tab teks lalu perbaiki.</div>')
            btn_audio = gr.Button("🔍  Analisis Audio & Generate .USTX", variant="primary", size="lg")
            out_html_audio = gr.HTML()
            out_file_audio = gr.File(label="Unduh proyek OpenUtau (.ustx)")

            btn_audio.click(
                fn=generate_from_audio,
                inputs=[audio_box, lyric_input, humanize_check, singer_input],
                outputs=[out_file_audio, out_html_audio],
            )

        with gr.Tab("📖 Panduan & Informasi"):
            gr.HTML(INFO_HTML)

if __name__ == "__main__":
    demo.launch(
        server_name="0.0.0.0",
        server_port=int(os.environ.get("PORT", 7860)),
        **LAUNCH_KWARGS,
    )
