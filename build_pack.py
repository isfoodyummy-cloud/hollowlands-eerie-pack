#!/usr/bin/env python3
"""Builds hollowlands-eerie.zip: an ORIGINAL resource pack (nothing from Mojang).

* textures: procedurally drawn 16x16 blocks (dark stone, bone, basalt...) and a blood moon / pale sun
* sounds: synthesized cave drones and slow ambient music (Python stdlib; ffmpeg's native vorbis encoder for .ogg)

Pack format 97.1 is what Minecraft 26.3 reports (server version.json).
Run: python3 build_pack.py   ->  hollowlands-eerie.zip + hollowlands-eerie.sha1
"""
import hashlib, json, math, os, random, shutil, struct, subprocess, sys, tempfile, wave, zipfile, zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import music as score, relics
OUT = os.path.join(HERE, "hollowlands-eerie.zip")
rng = random.Random(0xEE71E)

# ---------- png ----------
def png(w, h, px):
    raw = b"".join(b"\x00" + bytes(c for p in px[y * w:(y + 1) * w] for c in p) for y in range(h))
    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")

def noise_tex(base, var, bricks=None, speck=0.0, seed=0, size=16):
    r = random.Random(seed)
    px = []
    for y in range(size):
        for x in range(size):
            v = r.uniform(-var, var)
            col = [max(0, min(255, int(c + v))) for c in base]
            if bricks:
                bw, bh = bricks
                row = y // bh
                off = (bw // 2) if row % 2 else 0
                if y % bh == bh - 1 or (x + off) % bw == bw - 1:
                    col = [int(c * 0.55) for c in col]
            if speck and r.random() < speck:
                col = [min(255, c + 40) for c in col]
            px.append((*col, 255))
    return png(size, size, px)

def moon_phases():
    # 4x2 grid of 32x32 phases (blood moon in shades of dark red), sheet 128x64
    W, H = 128, 64
    px = [(0, 0, 0, 0)] * (W * H)
    px = list(px)
    for i in range(8):
        ox, oy = (i % 4) * 32, (i // 4) * 32
        k = i / 8.0
        for y in range(32):
            for x in range(32):
                dx, dy = x - 15.5, y - 15.5
                d = math.hypot(dx, dy)
                if d <= 11:
                    lit = (dx / 11.0) * (1 if k < 0.5 else -1) + (k * 2 if k < 0.5 else (k - 0.5) * -2 + 1) * 0
                    shade = 0.45 + 0.5 * (1 - abs(dx) / 12.0)
                    crater = 0.85 if ((x * 7 + y * 13) % 11 == 0) else 1.0
                    px[(oy + y) * W + ox + x] = (int(150 * shade * crater), int(18 * shade), int(20 * shade), 255)
                elif d <= 13.5:
                    a = int(110 * (1 - (d - 11) / 2.5))
                    px[(oy + y) * W + ox + x] = (120, 10, 10, a)
    return png(W, H, px)

def sun():
    # a dim, grey disc instead of the bright sun
    s = 32
    px = []
    for y in range(s):
        for x in range(s):
            d = math.hypot(x - 15.5, y - 15.5)
            if d <= 9:
                px.append((150, 140, 130, 255))
            elif d <= 13:
                px.append((110, 100, 95, int(160 * (1 - (d - 9) / 4))))
            else:
                px.append((0, 0, 0, 0))
    return png(s, s, px)

BLOCKS = {  # name: (base rgb, variation, bricks (w,h) or None, speckle)
    "stone_bricks": ((74, 74, 80), 10, (8, 4), 0.02),
    "mossy_stone_bricks": ((62, 78, 66), 12, (8, 4), 0.03),
    "cracked_stone_bricks": ((66, 66, 72), 14, (8, 4), 0.06),
    "chiseled_stone_bricks": ((70, 70, 78), 9, (16, 8), 0.02),
    "deepslate_bricks": ((44, 44, 52), 8, (8, 4), 0.02),
    "deepslate_tiles": ((38, 38, 46), 8, (4, 4), 0.02),
    "polished_blackstone_bricks": ((30, 28, 36), 7, (8, 4), 0.02),
    "blackstone": ((24, 22, 28), 8, None, 0.03),
    "basalt_side": ((52, 52, 58), 8, None, 0.02),
    "basalt_top": ((46, 46, 52), 8, None, 0.02),
    "smooth_basalt": ((40, 40, 46), 4, None, 0.0),
    "soul_soil": ((54, 42, 34), 9, None, 0.04),
    "coarse_dirt": ((60, 46, 36), 11, None, 0.05),
    "podzol_top": ((52, 40, 28), 10, None, 0.06),
    "mud": ((44, 36, 32), 6, None, 0.02),
    "bone_block_side": ((190, 184, 160), 10, (16, 4), 0.02),
    "bone_block_top": ((176, 170, 148), 10, None, 0.04),
    "obsidian": ((14, 10, 24), 6, None, 0.05),
}

def write_textures(root):
    d = os.path.join(root, "assets/minecraft/textures/block")
    os.makedirs(d, exist_ok=True)
    for i, (n, (b, v, br, sp)) in enumerate(BLOCKS.items()):
        open(os.path.join(d, n + ".png"), "wb").write(noise_tex(b, v, br, sp, seed=i + 1))
    e = os.path.join(root, "assets/minecraft/textures/environment")
    os.makedirs(e, exist_ok=True)
    open(os.path.join(e, "moon_phases.png"), "wb").write(moon_phases())
    open(os.path.join(e, "sun.png"), "wb").write(sun())
    open(os.path.join(root, "pack.png"), "wb").write(noise_tex((20, 14, 30), 16, None, 0.05, seed=99, size=64))

# ---------- audio ----------
SR = 22050

def mix_to_wav(samples, path):
    peak = max(1e-9, max(abs(s) for s in samples))
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, s / peak * 0.8)) * 32767)) for s in samples))

def drone(seconds, freqs, wob, seed):
    r = random.Random(seed)
    n = int(seconds * SR)
    out = [0.0] * n
    for f in freqs:
        ph = r.uniform(0, 6.28)
        det = 1 + r.uniform(-0.004, 0.004)
        lfo_f, lfo_p = r.uniform(0.05, 0.2), r.uniform(0, 6.28)
        for i in range(n):
            t = i / SR
            env = min(1.0, t / 2.0, (seconds - t) / 2.0)
            amp = 0.5 + 0.5 * math.sin(6.28 * lfo_f * t + lfo_p)
            out[i] += math.sin(6.28 * f * det * t + ph + wob * math.sin(6.28 * 0.11 * t)) * amp * env
    # a little filtered noise breath
    prev = 0.0
    for i in range(n):
        prev = prev * 0.995 + r.uniform(-1, 1) * 0.005
        out[i] += prev * 6
    return out

def music(seconds, root_hz, seed):
    r = random.Random(seed)
    n = int(seconds * SR)
    out = drone(seconds, [root_hz / 2, root_hz, root_hz * 1.5, root_hz * 1.19], 0.6, seed)
    scale = [1, 1.125, 1.2, 1.5, 1.6, 1.8, 2.0]  # minor-ish
    t = 3.0
    while t < seconds - 6:
        f = root_hz * 2 * r.choice(scale)
        length = r.uniform(3, 6)
        start = int(t * SR)
        for i in range(int(length * SR)):
            if start + i >= n:
                break
            tt = i / SR
            env = math.exp(-tt * 1.1) * min(1, tt * 40)
            out[start + i] += (math.sin(6.28 * f * tt) + 0.4 * math.sin(6.28 * f * 2.01 * tt)) * env * 0.35
        t += r.uniform(4, 9)
    # cheap echo
    d = int(0.37 * SR)
    for i in range(d, n):
        out[i] += out[i - d] * 0.35
    return out

def write_sounds(root, tmp):
    snd = os.path.join(root, "assets/hollow/sounds")
    os.makedirs(snd, exist_ok=True)
    jobs = {
        "cave1": drone(11, [55, 82.4, 116.5], 0.8, 1),
        "cave2": drone(9, [49, 73.4, 98.0, 103.8], 1.2, 2),
        "cave3": drone(13, [41.2, 61.7, 87.3], 0.5, 3),
        "music1": music(70, 55, 11),
        "music2": music(80, 49, 12),
    }
    for name, samples in jobs.items():
        mix_to_wav(samples, os.path.join(tmp, name + ".wav"))
    score.render_all(tmp)  # one track per region, started by the plugin
    names = [*jobs, *score.TRACKS]
    for name in names:
        wav = os.path.join(tmp, name + ".wav")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "vorbis", "-strict", "-2", "-ac", "2", "-b:a", "48k",
                        os.path.join(snd, name + ".ogg")], check=True)
    ev = {
        "ambient.cave": {"replace": True, "sounds": [{"name": f"hollow:cave{i}", "volume": 0.9} for i in (1, 2, 3)]},
        "music.game": {"replace": True, "sounds": [{"name": "hollow:music1", "stream": True}, {"name": "hollow:music2", "stream": True}]},
        "music.creative": {"replace": True, "sounds": [{"name": "hollow:music2", "stream": True}]},
    }
    os.makedirs(os.path.join(root, "assets/minecraft"), exist_ok=True)
    json.dump(ev, open(os.path.join(root, "assets/minecraft/sounds.json"), "w"), indent=1)
    # the hollow namespace needs its own sounds.json too, so hollow:cave1 resolves
    json.dump({n: {"sounds": [{"name": f"hollow:{n}", "stream": not n.startswith("cave")}]} for n in names},
              open(os.path.join(root, "assets/hollow/sounds.json"), "w"), indent=1)

# ---------- post effect (experimental) ----------
POST = {
    "targets": {"swap": {}},
    "passes": [
        {"vertex_shader": "minecraft:core/screenquad", "fragment_shader": "hollow:post/eerie",
         "inputs": [{"sampler_name": "In", "target": "minecraft:main"}], "output": "swap"},
        {"vertex_shader": "minecraft:core/screenquad", "fragment_shader": "minecraft:post/blit",
         "inputs": [{"sampler_name": "In", "target": "swap"}], "output": "minecraft:main"},
    ],
}
FSH = """#version 330
uniform sampler2D InSampler;
in vec2 texCoord;
out vec4 fragColor;
void main() {
    vec4 c = texture(InSampler, texCoord);
    float g = dot(c.rgb, vec3(0.299, 0.587, 0.114));
    vec3 col = mix(c.rgb, vec3(g) * vec3(0.8, 0.85, 1.0), 0.55);
    float v = smoothstep(0.95, 0.25, distance(texCoord, vec2(0.5)));
    fragColor = vec4(col * mix(0.35, 1.0, v), c.a);
}
"""

def write_post(root):
    p = os.path.join(root, "assets/hollow/post_effect")
    os.makedirs(p, exist_ok=True)
    json.dump(POST, open(os.path.join(p, "eerie.json"), "w"), indent=1)
    s = os.path.join(root, "assets/hollow/shaders/post")
    os.makedirs(s, exist_ok=True)
    open(os.path.join(s, "eerie.fsh"), "w").write(FSH)

def main():
    tmp = tempfile.mkdtemp()
    root = os.path.join(tmp, "pack")
    os.makedirs(root)
    json.dump({"pack": {"description": "§8The Hollowlands: dark stone, bone, a blood moon and a slow drone.",
                        "min_format": 97, "max_format": 99}}, open(os.path.join(root, "pack.mcmeta"), "w"), indent=1)
    write_textures(root)
    write_sounds(root, tmp)
    relics.write_relics(root, png)
    open(os.path.join(root, "LICENSE.txt"), "w").write("All textures, sounds and music in this pack were generated by build_pack.py "
                                                       "and are original (CC0). No Mojang assets are included.\n")
    for f in ("build_pack.py", "music.py", "relics.py"):
        shutil.copy(os.path.join(HERE, f), os.path.join(root, f))
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for d, _, files in os.walk(root):
            for f in sorted(files):
                full = os.path.join(d, f)
                info = zipfile.ZipInfo(os.path.relpath(full, root), (2026, 12, 21, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, open(full, "rb").read())
    sha = hashlib.sha1(open(OUT, "rb").read()).hexdigest()
    open(OUT.replace(".zip", ".sha1"), "w").write(sha + "\n")
    print(OUT, os.path.getsize(OUT), "bytes, sha1", sha)

if __name__ == "__main__":
    main()
