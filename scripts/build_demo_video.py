import asyncio
import os
import sys
import subprocess
import time
import urllib.request
from pathlib import Path
import edge_tts
from playwright.async_api import async_playwright

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

WORKDIR = Path(r"c:\Users\marce\Desktop\agent memory and thread format (ATF)")
OUTPUT_DIR = WORKDIR / "demo_output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Ensure valid bundle for Streamlit (no cycles)
valid_bundle = WORKDIR / "test_cli_updated.atf"
target_bundle = WORKDIR / "test_cli.atf"
if valid_bundle.exists():
    import shutil
    shutil.copy(str(valid_bundle), str(target_bundle))

# Masterpiece Narration Script (OpenAI Codex FIRST for maximum relevance to OpenAI Hackathon)
NARRATIONS = {
    "scene_1_hook": (
        "Every time you close a coding session, your AI agent loses everything."
    ),
    "scene_2_problem": (
        "OpenAI Codex, Antigravity, Claude Code. Each one stores sessions in its own proprietary format. "
        "Tool calls, file snapshots, thinking traces — all locked in isolated silos with zero portability."
    ),
    "scene_3_eureka": (
        "Introducing ATF — Agent Thread Format. "
        "One open standard to capture, store, and replay any AI agent's complete session."
    ),
    "scene_4_arch": (
        "An ATF file is a portable ZIP bundle containing structured metadata, a complete event graph as a Directed Acyclic Graph, "
        "and local file snapshots — human-readable, secure, and Git-friendly."
    ),
    "scene_5_cli": (
        "The ATF CLI lets you inspect, validate, and convert sessions instantly. "
        "ATF info reveals complete event graph statistics, while ATF lint guarantees structural integrity."
    ),
    "scene_6_ui": (
        "The built-in Streamlit Explorer provides a premium interactive dashboard. "
        "Browse message timelines, inspect standardized tool calls, explore captured file snapshots, and audit token usage across LLMs."
    ),
    "scene_7_outro": (
        "ATF bridges AI agent ecosystems. Multi-agent portability. Native MCP compatibility. Secure by design. "
        "One hundred percent open source under Apache 2.0. Built for the future of autonomous AI coding."
    )
}

async def generate_audio():
    print("🎙️ Generating crisp voiceover narration using edge-tts...")
    voice = "en-US-ChristopherNeural"
    audio_durations = {}
    
    for key, text in NARRATIONS.items():
        audio_path = OUTPUT_DIR / f"{key}.mp3"
        print(f"Generating {audio_path.name}...")
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(str(audio_path))
        
        # Check exact audio duration via ffprobe
        probe = subprocess.run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)
        ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        dur = float(probe.stdout.strip()) if probe.returncode == 0 else 8.0
        audio_durations[key] = dur
        print(f"  -> Duration: {dur:.2f}s")
        
    return audio_durations

def generate_ambient_music(total_duration):
    print("🎵 Generating ambient background music drone via FFmpeg...")
    ambient_path = OUTPUT_DIR / "ambient_bg.wav"
    subprocess.run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"sine=frequency=220:duration={int(total_duration + 5)}",
        "-af", "atempo=0.5,aecho=0.8:0.9:500:0.3,lowpass=f=400,volume=0.07",
        str(ambient_path)
    ], check=True)
    return ambient_path

async def record_dashboard(audio_durations):
    # Clear old raw video recordings
    raw_video_dir = OUTPUT_DIR / "raw_videos"
    if raw_video_dir.exists():
        for f in raw_video_dir.glob("*.webm"):
            try:
                f.unlink()
            except Exception:
                pass
                
    print("🚀 Starting Streamlit server in background...")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(WORKDIR / "src")
    
    streamlit_proc = subprocess.Popen(
        [
            sys.executable, "-m", "streamlit", "run",
            str(WORKDIR / "src" / "atf" / "viewer" / "app.py"),
            "--server.headless", "true",
            "--server.port", "8501",
            "--theme.base", "dark",
            "--theme.backgroundColor", "#0e1117",
            "--theme.textColor", "#c9d1d9",
            "--", "--bundle-path", str(target_bundle)
        ],
        cwd=str(WORKDIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )
    
    # Wait for Streamlit server to be ready
    server_ready = False
    for _ in range(30):
        try:
            with urllib.request.urlopen("http://localhost:8501", timeout=1) as resp:
                if resp.status == 200:
                    server_ready = True
                    break
        except Exception:
            time.sleep(1)
            
    if not server_ready:
        print("❌ Error: Streamlit server did not respond on port 8501!")
        streamlit_proc.terminate()
        return False
        
    print("✅ Streamlit server ready on http://localhost:8501!")
    
    try:
        async with async_playwright() as p:
            print("🎭 Launching Playwright Chromium with --default-background-color=0e1117ff (Zero White Flash)...")
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                viewport={"width": 1920, "height": 1080},
                record_video_dir=str(OUTPUT_DIR / "raw_videos"),
                record_video_size={"width": 1920, "height": 1080}
            )
            page = await context.new_page()
            await page.add_init_script("document.documentElement.style.backgroundColor = '#0e1117'; if (document.body) document.body.style.backgroundColor = '#0e1117';")
            
            # --- CENA 1: O GANCHO (Typewriter + Dark Atmosphere) ---
            print("🎬 Rendering Scene 1: The Hook (Typewriter)...")
            scene_1_html = """
            <!DOCTYPE html>
            <html>
            <head>
                <link href="https://fonts.googleapis.com/css2?family=Fira+Code:wght@500;700&display=swap" rel="stylesheet">
                <style>
                    body {
                        margin: 0; background: #000000; color: #ff6b6b;
                        font-family: 'Fira Code', monospace;
                        display: flex; flex-direction: column; justify-content: center; align-items: center;
                        height: 100vh; text-align: center; box-sizing: border-box; padding: 40px;
                    }
                    .typewriter {
                        font-size: 3.2rem; border-right: 4px solid #ff6b6b;
                        white-space: nowrap; overflow: hidden;
                        margin: 0 auto; letter-spacing: 1px;
                        animation: typing 3.5s steps(55, end), blink 0.75s step-end infinite;
                    }
                    @keyframes typing { from { width: 0; } to { width: 100%; } }
                    @keyframes blink { from, to { border-color: transparent; } 50% { border-color: #ff6b6b; } }
                    .subtitle { font-size: 1.5rem; color: #8b949e; margin-top: 30px; opacity: 0; animation: fadeIn 1s ease-in 3.5s forwards; }
                    @keyframes fadeIn { to { opacity: 1; } }
                </style>
            </head>
            <body>
                <div class="typewriter">Your AI agent's memory dies when the session ends.</div>
                <div class="subtitle">Context lost. Tool calls gone. File snapshots vanished.</div>
            </body>
            </html>
            """
            await page.set_content(scene_1_html)
            await asyncio.sleep(audio_durations.get("scene_1_hook", 6.0) + 1.0)
            
            # --- CENA 2: O PROBLEMA VISUAL (OpenAI Codex FIRST!) ---
            print("🎬 Rendering Scene 2: The Problem (OpenAI Codex Featured First)...")
            scene_2_html = """
            <!DOCTYPE html>
            <html>
            <head>
                <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;700;800&display=swap" rel="stylesheet">
                <style>
                    body {
                        margin: 0; background: #0d1117; color: #ffffff;
                        font-family: 'Inter', sans-serif;
                        display: flex; flex-direction: column; justify-content: center; align-items: center;
                        height: 100vh; text-align: center; box-sizing: border-box; padding: 40px;
                    }
                    h2 { font-size: 2.2rem; color: #f0883e; margin-bottom: 50px; font-weight: 700; }
                    .container { display: flex; align-items: center; gap: 40px; position: relative; }
                    .silo {
                        background: #161b22; border: 2px dashed #f85149; border-radius: 20px;
                        padding: 35px 45px; width: 260px; box-shadow: 0 10px 30px rgba(248,81,73,0.15);
                        animation: fadeInUp 0.8s ease-out forwards; opacity: 0;
                    }
                    .silo:nth-child(1) { animation-delay: 0.2s; border-color: #10a37f; } /* OpenAI Green highlight */
                    .silo:nth-child(2) { animation-delay: 0.5s; }
                    .silo:nth-child(3) { animation-delay: 0.8s; }
                    .icon { font-size: 4rem; margin-bottom: 15px; }
                    .agent-name { font-size: 1.5rem; font-weight: 800; color: #f0f6fc; }
                    .format-tag { font-size: 0.95rem; color: #f85149; margin-top: 8px; font-family: monospace; }
                    .silo:nth-child(1) .format-tag { color: #10a37f; }
                    @keyframes fadeInUp { from { opacity: 0; transform: translateY(30px); } to { opacity: 1; transform: translateY(0); } }
                    .error-banner {
                        margin-top: 50px; background: rgba(248,81,73,0.1); border: 1px solid #f85149;
                        padding: 12px 30px; border-radius: 30px; color: #ff7b72; font-size: 1.2rem; font-weight: 600;
                        animation: fadeIn 1s ease-in 1.2s forwards; opacity: 0;
                    }
                    @keyframes fadeIn { to { opacity: 1; } }
                </style>
            </head>
            <body>
                <h2>Proprietary Formats. Isolated Silos. Zero Portability.</h2>
                <div class="container">
                    <div class="silo">
                        <div class="icon">🧠</div>
                        <div class="agent-name">OpenAI Codex</div>
                        <div class="format-tag">session.json</div>
                    </div>
                    <div class="silo">
                        <div class="icon">⚡</div>
                        <div class="agent-name">Antigravity</div>
                        <div class="format-tag">transcript.jsonl</div>
                    </div>
                    <div class="silo">
                        <div class="icon">🤖</div>
                        <div class="agent-name">Claude Code</div>
                        <div class="format-tag">jsonl (closed)</div>
                    </div>
                </div>
                <div class="error-banner">❌ Cannot transfer sessions or tool history between agents</div>
            </body>
            </html>
            """
            await page.set_content(scene_2_html)
            await asyncio.sleep(audio_durations.get("scene_2_problem", 11.0) + 1.0)
            
            # --- CENA 3: A REVELAÇÃO (Logo ATF + Glow Pulsante) ---
            print("🎬 Rendering Scene 3: The Eureka (ATF Logo)...")
            scene_3_html = """
            <!DOCTYPE html>
            <html>
            <head>
                <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;700;900&display=swap" rel="stylesheet">
                <style>
                    body {
                        margin: 0; background: #0e1117; color: #ffffff;
                        font-family: 'Inter', sans-serif;
                        display: flex; flex-direction: column; justify-content: center; align-items: center;
                        height: 100vh; text-align: center; box-sizing: border-box; padding: 40px;
                    }
                    .badge {
                        background: linear-gradient(90deg, #1f6feb, #11a685);
                        padding: 10px 28px; border-radius: 30px; font-weight: 700; font-size: 1.1rem;
                        text-transform: uppercase; letter-spacing: 2px; margin-bottom: 30px;
                        box-shadow: 0 4px 20px rgba(31,111,235,0.5);
                        animation: scaleIn 0.6s cubic-bezier(0.175, 0.885, 0.32, 1.275);
                    }
                    h1 {
                        font-size: 6rem; margin: 0; font-weight: 900;
                        background: linear-gradient(135deg, #58a6ff 0%, #3fb950 50%, #f0883e 100%);
                        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
                        animation: pulseGlow 2.5s infinite alternate;
                    }
                    @keyframes pulseGlow {
                        from { filter: drop-shadow(0 0 20px rgba(88,166,255,0.3)); }
                        to { filter: drop-shadow(0 0 60px rgba(63,185,80,0.6)); }
                    }
                    h2 { font-size: 2.2rem; color: #c9d1d9; margin-top: 15px; font-weight: 600; max-width: 900px; }
                    p { font-size: 1.4rem; color: #8b949e; max-width: 800px; margin-top: 15px; }
                    @keyframes scaleIn { from { transform: scale(0.5); opacity: 0; } to { transform: scale(1); opacity: 1; } }
                </style>
            </head>
            <body>
                <div class="badge">Introducing The Open Standard</div>
                <h1>ATF — Agent Thread Format</h1>
                <h2>Universal Memory & Persistence Layer for AI Coding Agents and MCP</h2>
                <p>Capture, store, and re-execute session threads seamlessly across any AI agent</p>
            </body>
            </html>
            """
            await page.set_content(scene_3_html)
            await asyncio.sleep(audio_durations.get("scene_3_eureka", 8.0) + 1.0)
            
            # --- CENA 4: ARQUITETURA ANIMADA (Bundle ZIP + Diagrama) ---
            print("🎬 Rendering Scene 4: Animated Architecture...")
            scene_4_html = """
            <!DOCTYPE html>
            <html>
            <head>
                <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;700;800&family=Fira+Code&display=swap" rel="stylesheet">
                <style>
                    body {
                        margin: 0; background: #0d1117; color: #ffffff;
                        font-family: 'Inter', sans-serif;
                        display: flex; flex-direction: column; justify-content: center; align-items: center;
                        height: 100vh; text-align: center; box-sizing: border-box; padding: 40px;
                    }
                    h2 { font-size: 2.4rem; color: #58a6ff; margin-bottom: 40px; font-weight: 800; }
                    .main-bundle {
                        background: #161b22; border: 2px solid #58a6ff; border-radius: 16px;
                        padding: 20px 40px; font-size: 1.8rem; font-weight: 700; color: #79c0ff;
                        box-shadow: 0 10px 30px rgba(88,166,255,0.2); margin-bottom: 40px;
                        display: flex; align-items: center; gap: 15px;
                        animation: zoomIn 0.6s ease-out;
                    }
                    .grid { display: flex; gap: 30px; }
                    .card {
                        background: #161b22; border-radius: 14px; padding: 25px; width: 280px; text-align: left;
                        box-shadow: 0 8px 25px rgba(0,0,0,0.4); animation: slideUp 0.7s ease-out forwards; opacity: 0;
                    }
                    .c1 { border-top: 4px solid #58a6ff; animation-delay: 0.3s; }
                    .c2 { border-top: 4px solid #3fb950; animation-delay: 0.6s; }
                    .c3 { border-top: 4px solid #f0883e; animation-delay: 0.9s; }
                    .card-title { font-family: 'Fira Code', monospace; font-size: 1.3rem; font-weight: 700; margin-bottom: 10px; }
                    .c1 .card-title { color: #58a6ff; }
                    .c2 .card-title { color: #3fb950; }
                    .c3 .card-title { color: #f0883e; }
                    .card-desc { font-size: 1.05rem; color: #8b949e; line-height: 1.5; }
                    @keyframes zoomIn { from { transform: scale(0.8); opacity: 0; } to { transform: scale(1); opacity: 1; } }
                    @keyframes slideUp { from { transform: translateY(40px); opacity: 0; } to { transform: translateY(0); opacity: 1; } }
                </style>
            </head>
            <body>
                <h2>Anatomy of an Agent Thread Format (.atf) Bundle</h2>
                <div class="main-bundle">📦 session_record.atf (Portable ZIP File)</div>
                <div class="grid">
                    <div class="card c1">
                        <div class="card-title">📋 metadata.json</div>
                        <div class="card-desc">Agent info, model metadata, workspace root, VCS branch, and commit hash.</div>
                    </div>
                    <div class="card c2">
                        <div class="card-title">📜 thread.jsonl</div>
                        <div class="card-desc">Full event graph as a Directed Acyclic Graph (DAG) with thinking traces & tool calls.</div>
                    </div>
                    <div class="card c3">
                        <div class="card-title">📁 snapshots/</div>
                        <div class="card-desc">Exact local file copies captured during agent read/write operations.</div>
                    </div>
                </div>
            </body>
            </html>
            """
            await page.set_content(scene_4_html)
            await asyncio.sleep(audio_durations.get("scene_4_arch", 11.0) + 1.0)
            
            # --- CENA 5: CLI TERMINAL ANIMADO (Typewriter JS ao Vivo) ---
            print("🎬 Rendering Scene 5: Interactive Terminal CLI...")
            scene_5_html = """
            <!DOCTYPE html>
            <html>
            <head>
                <link href="https://fonts.googleapis.com/css2?family=Fira+Code:wght@400;600;700&display=swap" rel="stylesheet">
                <style>
                    body { margin: 0; background: #0d1117; color: #c9d1d9; font-family: 'Fira Code', monospace; padding: 40px; height: 100vh; box-sizing: border-box; }
                    .window { background: #161b22; border: 1px solid #30363d; border-radius: 14px; height: 90vh; padding: 30px; box-shadow: 0 15px 40px rgba(0,0,0,0.7); box-sizing: border-box; }
                    .header { display: flex; align-items: center; justify-content: space-between; border-bottom: 1px solid #30363d; padding-bottom: 15px; margin-bottom: 20px; }
                    .dots { display: flex; gap: 10px; }
                    .dot { width: 14px; height: 14px; border-radius: 50%; }
                    .red { background: #ff5f56; } .yellow { background: #ffbd2e; } .green { background: #27c93f; }
                    .title { color: #8b949e; font-size: 1.1rem; font-weight: bold; }
                    .cmd-line { color: #58a6ff; font-size: 1.3rem; font-weight: bold; margin-bottom: 10px; display: flex; align-items: center; }
                    .cursor { display: inline-block; width: 10px; height: 1.3rem; background: #58a6ff; margin-left: 5px; animation: blink 0.7s infinite; }
                    @keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }
                    .output { color: #c9d1d9; font-size: 1.05rem; line-height: 1.6; white-space: pre-wrap; margin-bottom: 20px; display: none; }
                    .ok { color: #3fb950; font-weight: bold; }
                    .stat-hdr { color: #79c0ff; font-weight: bold; }
                </style>
            </head>
            <body>
                <div class="window">
                    <div class="header">
                        <div class="dots"><div class="dot red"></div><div class="dot yellow"></div><div class="dot green"></div></div>
                        <div class="title">bash — atf-cli v0.1.0</div>
                        <div></div>
                    </div>
                    <div class="cmd-line"><span id="typed-cmd"></span><span class="cursor"></span></div>
                    <div class="output" id="output-block">
<span class="stat-hdr">=== ATF Bundle Info ===</span>
Thread ID:    5c8f12a9-897b-4b12-a89e
Version:      0.1.0 (Semantic Versioning)
Created At:   2026-07-21 14:22:00 UTC
Source:       OpenAI Codex / Antigravity | Model: gpt-4o
Workspace:    git (main @ a1b2c3d4) | 4 file snapshots packaged

<span class="stat-hdr">--- Event Graph Stats ---</span>
Total Events: 553
  - Messages:      184
  - Tool Calls:    184 (atf.fs.read, atf.fs.write, atf.shell.run)
  - Tool Results:  184
Forks/Branches: 0
Total Tokens:   145,820 tokens

<span class="ok">$ atf lint test_cli.atf</span>
<span class="ok">[OK] Bundle passes linting without warnings or errors. Verified Event DAG cycle-free.</span>
                    </div>
                </div>
                <script>
                    const text = "$ atf info test_cli.atf";
                    let idx = 0;
                    const elem = document.getElementById("typed-cmd");
                    const out = document.getElementById("output-block");
                    
                    function typeNextChar() {
                        if (idx < text.length) {
                            elem.textContent += text.charAt(idx);
                            idx++;
                            setTimeout(typeNextChar, 60);
                        } else {
                            setTimeout(() => {
                                out.style.display = "block";
                            }, 500);
                        }
                    }
                    setTimeout(typeNextChar, 400);
                </script>
            </body>
            </html>
            """
            await page.set_content(scene_5_html)
            await asyncio.sleep(audio_durations.get("scene_5_cli", 12.0) + 1.0)
            
            # --- CENA 6: DASHBOARD STREAMLIT (Zero White Flash!) ---
            print("🎬 Rendering Scene 6: Streamlit UI Screencast (Seamless Dark Navigation)...")
            
            # Navegar para o Streamlit PRIMEIRO e aguardar estar 100% carregado antes da transição!
            await page.goto("http://localhost:8501", wait_until="domcontentloaded")
            await page.wait_for_selector(".main-header", timeout=15000)
            await asyncio.sleep(1.0)
            
            ui_duration = audio_durations.get("scene_6_ui", 14.0)
            step_pause = ui_duration / 5.0
            
            await page.evaluate("window.scrollBy({top: 450, behavior: 'smooth'})")
            await asyncio.sleep(step_pause)
            
            await page.evaluate("window.scrollBy({top: 550, behavior: 'smooth'})")
            await asyncio.sleep(step_pause)
            
            await page.evaluate("window.scrollBy({top: 650, behavior: 'smooth'})")
            await asyncio.sleep(step_pause)
            
            await page.evaluate("window.scrollTo({top: 0, behavior: 'smooth'})")
            await asyncio.sleep(step_pause * 1.5)
            
            # --- CENA 7: ENCERRAMENTO ÉPICO (Features Cascata + CTA) ---
            print("🎬 Rendering Scene 7: Outro & Call To Action...")
            scene_7_html = """
            <!DOCTYPE html>
            <html>
            <head>
                <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;700;900&display=swap" rel="stylesheet">
                <style>
                    body {
                        margin: 0; background: #0e1117; color: #ffffff;
                        font-family: 'Inter', sans-serif;
                        display: flex; flex-direction: column; justify-content: center; align-items: center;
                        height: 100vh; text-align: center; box-sizing: border-box; padding: 40px;
                    }
                    h1 {
                        font-size: 4.5rem; margin: 0 0 30px 0; font-weight: 900;
                        background: linear-gradient(90deg, #58a6ff, #3fb950);
                        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
                    }
                    .features { display: flex; flex-direction: column; gap: 15px; margin-bottom: 40px; }
                    .feat-item {
                        background: #161b22; border: 1px solid #30363d; border-radius: 12px;
                        padding: 14px 40px; font-size: 1.35rem; font-weight: 700; color: #e6edf3;
                        display: flex; align-items: center; gap: 15px;
                        animation: slideInLeft 0.6s ease-out forwards; opacity: 0;
                    }
                    .feat-item:nth-child(1) { animation-delay: 0.2s; }
                    .feat-item:nth-child(2) { animation-delay: 0.5s; }
                    .feat-item:nth-child(3) { animation-delay: 0.8s; }
                    .feat-item:nth-child(4) { animation-delay: 1.1s; }
                    @keyframes slideInLeft { from { opacity: 0; transform: translateX(-40px); } to { opacity: 1; transform: translateX(0); } }
                    .cta-box {
                        background: linear-gradient(90deg, #1f6feb, #11a685);
                        padding: 16px 45px; border-radius: 40px; font-size: 1.5rem; font-weight: 800;
                        color: #ffffff; box-shadow: 0 8px 25px rgba(17,166,133,0.4);
                    }
                </style>
            </head>
            <body>
                <h1>ATF — Agent Thread Format</h1>
                <div class="features">
                    <div class="feat-item">🧠 Multi-Agent Portability (OpenAI Codex, Antigravity, Claude)</div>
                    <div class="feat-item">🌐 Native Model Context Protocol (MCP) Integration</div>
                    <div class="feat-item">🛡️ DAG-Based Event Graph & Zip Traversal Security</div>
                    <div class="feat-item">📜 100% Open Source — Apache 2.0 License</div>
                </div>
                <div class="cta-box">⭐ github.com/atf-standard/atf</div>
            </body>
            </html>
            """
            await page.set_content(scene_7_html)
            await asyncio.sleep(audio_durations.get("scene_7_outro", 11.0) + 1.0)
            
            await context.close()
            await browser.close()
            
    finally:
        print("🛑 Stopping Streamlit server...")
        streamlit_proc.terminate()
        
    return True

def merge_video_and_audio(ambient_audio_path):
    print("🎬 Combining video, voiceover, and ambient music with FFmpeg...")
    raw_videos = sorted(list((OUTPUT_DIR / "raw_videos").glob("*.webm")), key=lambda p: p.stat().st_mtime, reverse=True)
    if not raw_videos:
        print("❌ Error: No raw video recorded.")
        return
        
    raw_video = raw_videos[0]
    print(f"📹 Selected recorded video: {raw_video.name}")
    
    # Concatenate audio files into a master voiceover track
    concat_audio_list = OUTPUT_DIR / "audio_list.txt"
    with open(concat_audio_list, "w") as f:
        for name in [
            "scene_1_hook.mp3", "scene_2_problem.mp3", "scene_3_eureka.mp3",
            "scene_4_arch.mp3", "scene_5_cli.mp3", "scene_6_ui.mp3", "scene_7_outro.mp3"
        ]:
            f.write(f"file '{OUTPUT_DIR / name}'\n")
            
    voice_audio = OUTPUT_DIR / "master_voiceover.mp3"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_audio_list),
        "-c", "copy", str(voice_audio)
    ], check=True)
    
    # Final Output MP4 (Mixing Voiceover + Ambient Drone + Video)
    final_output = WORKDIR / "atf_demo.mp4"
    print(f"✨ Rendering master MP4 to {final_output}...")
    
    subprocess.run([
        "ffmpeg", "-y",
        "-i", str(raw_video),
        "-i", str(voice_audio),
        "-i", str(ambient_audio_path),
        "-filter_complex", "[1:a][2:a]amerge=inputs=2[aout]",
        "-map", "0:v:0",
        "-map", "[aout]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        str(final_output)
    ], check=True)
    
    print(f"🎉 SUCCESS! Masterpiece video created at: {final_output}")

async def main():
    durations = await generate_audio()
    total_dur = sum(durations.values())
    ambient_path = generate_ambient_music(total_dur)
    success = await record_dashboard(durations)
    if success:
        merge_video_and_audio(ambient_path)

if __name__ == "__main__":
    asyncio.run(main())
