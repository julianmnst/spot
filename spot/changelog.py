"""What changed in every version, newest first. Shown with w; a test checks the newest is __version__."""

CHANGES = [
    ("0.11.0", "2026-12-22", [
        "Visuals: the 16 stages of band follow real shows now, one from each album's time: the zigzag towers and neon of "
        "The Strokes in 2026, the giant A and M of Glastonbury 2013, the hexagon of Tranquility Base... The lights change "
        "with the song, and walls of lamps move with its sound",
    ]),
    ("0.10.0", "2026-12-22", [
        "Visuals: every album of Arctic Monkeys, The Strokes and The Last Shadow Puppets has a stage of its own, 16 in all. "
        "The scene is called band now (it was lounge): once chosen, it shows with all of them",
    ]),
    ("0.9.0", "2026-12-22", [
        "Visuals: songs from Arctic Monkeys' Tranquility Base Hotel & Casino get one more scene, lounge: "
        "a pixel-art band that plays them live on the moon. Choose it with the arrows; random mode can pick it too",
    ]),
    ("0.8.2", "2026-12-17", [
        "spot shares the colors on screen (colors.json in its state folder), so a status bar can take the album's colors too",
    ]),
    ("0.8.1", "2026-12-09", [
        "Z: the cover's file name says its style, so covers in different styles are kept side by side",
    ]),
    ("0.8.0", "2026-12-09", [
        "Z on an album: its cover in spot's style and its Spotify Code, two images for a zine (A4 in 8 pages, 300 dpi)",
    ]),
    ("0.7.3", "2026-12-04", [
        "u sees a new version about a minute after it is out, not five",
        "X: the visuals go full screen, the terminal too (like F11); X again or Esc gives the window back",
    ]),
    ("0.7.2", "2026-12-02", [
        "w: what changed in every version (this list); after an update spot says what is new once",
        "Fixed: spot crashed when the window changed size with a list of covers scrolled down",
        "X (Shift+x): the visuals on the whole window again, without a border; X again goes back to the pane",
    ]),
    ("0.7.1", "2026-12-02", [
        "Windows: spot's window gets a taskbar button of its own, with spot's icon, while it runs",
        "Holding , or . stops at the start or the end of the song",
    ]),
    ("0.7.0", "2026-12-02", [
        "y opens a menu: image or video of the player, with or without the lyrics, or of the whole window",
        "Videos last 20 s, 15 s, or until y is pressed again (at most 60 s); y always stops one early",
        "Videos record even with the visuals hidden, and always have them behind the player",
    ]),
    ("0.6.1", "2026-12-02", [
        "Story videos have the sound, and their time, bar and lyrics move on with the song",
    ]),
    ("0.6.0", "2026-12-02", [
        "The visuals are a pane: tracks and queue on the left, then the player, the visuals and the lyrics",
        "y with the visuals showing: they go behind the image, and a story video (MP4) is saved too",
    ]),
    ("0.5.1", "2026-11-30", [
        "Visuals: fixed mode (your knobs for every song) and random mode (d)",
        "Help (? or F1) explains every key; visuals start brighter, drawn with blocks",
        "Hearing the music tested on Linux (PulseAudio and PipeWire)",
    ]),
    ("0.5.0", "2026-11-30", [
        "Visuals (x): pictures made live from the sound, the cover and the lyrics; scenes words, cover, currents, page",
        "Knobs (e), shuffle (z), reset (Backspace)",
    ]),
    ("0.4.2", "2026-11-29", [
        "Clearer big lyrics (6x12 font)",
    ]),
    ("0.4.1", "2026-11-29", [
        "Readable big lyrics",
    ]),
    ("0.4.0", "2026-11-29", [
        "From upstream: hide panes with Shift+1..4, Esc goes back from any pane, queue and spacing fixes",
    ]),
    ("0.3.0", "2026-11-29", [
        "Update from inside spot: u, or spot update",
        "Colors from the cover (t), big lyrics (b), miniature covers (m)",
        "Share images (y), lyrics mode (v), smooth lyrics",
    ]),
    ("0.2.0", "2026-11-29", [
        "Windows and WSL, a one-line install and a guided setup",
        "Album, artist and playlist pages",
    ]),
    ("0.1.0", "2026-11-27", [
        "spot: Spotify in the terminal, with library, tracks, search, queue, lyrics and covers",
    ]),
]
